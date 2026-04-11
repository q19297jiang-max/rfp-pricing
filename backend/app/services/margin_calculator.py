from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from ..models import MarginRule, MarginRuleBinding, MarginRuleStatusEnum, MarginRuleTargetTypeEnum


def _round_pricing(value: Decimal) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _value_matches(expected: Any, actual: Any) -> bool:
    if isinstance(actual, (list, tuple, set)):
        return any(_value_matches(expected, item) for item in actual)

    if isinstance(expected, (list, tuple, set)):
        return any(_value_matches(item, actual) for item in expected)

    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() == actual.strip().lower()

    return expected == actual


def _extract_action_type_and_value(action: Dict[str, Any]) -> tuple[str | None, Decimal | None]:
    action = action or {}

    if "action_type" in action:
        action_type = str(action.get("action_type") or "").strip().upper()
        value = action.get("value")
        if value is None:
            value = action.get("margin_percentage", action.get("markup_percentage"))
        return action_type, Decimal(str(value)) if value is not None else None

    if "markup_percentage" in action:
        return "SET_MARGIN", Decimal(str(action["markup_percentage"]))
    if "margin_percentage" in action:
        return "SET_MARGIN", Decimal(str(action["margin_percentage"]))
    if "add_margin_percentage" in action:
        return "ADD_MARGIN_PCT", Decimal(str(action["add_margin_percentage"]))
    if "subtract_margin_percentage" in action:
        return "SUB_MARGIN_PCT", Decimal(str(action["subtract_margin_percentage"]))
    if "min_margin_percentage" in action:
        return "MIN_MARGIN", Decimal(str(action["min_margin_percentage"]))
    if "max_margin_percentage" in action:
        return "MAX_MARGIN", Decimal(str(action["max_margin_percentage"]))

    return None, None


def _binding_scope_rank(target_type: MarginRuleTargetTypeEnum) -> int:
    if target_type == MarginRuleTargetTypeEnum.QUOTATION:
        return 3
    if target_type == MarginRuleTargetTypeEnum.PROJECT:
        return 2
    return 1


def _select_effective_rules(
    *,
    context: Dict[str, Any],
    db: Session,
    project_id: Optional[int],
    quotation_id: Optional[int],
) -> list[Dict[str, Any]]:
    now = datetime.now(UTC)

    bindings = (
        db.query(MarginRuleBinding, MarginRule)
        .join(MarginRule, MarginRule.id == MarginRuleBinding.rule_id)
        .filter(
            MarginRuleBinding.is_enabled == True,  # noqa: E712
            MarginRuleBinding.active_from <= now,
            (MarginRuleBinding.active_until.is_(None) | (MarginRuleBinding.active_until > now)),
            MarginRule.is_active == True,  # noqa: E712
            MarginRule.status == MarginRuleStatusEnum.RELEASED,
            MarginRule.active_from <= now,
            (MarginRule.active_until.is_(None) | (MarginRule.active_until > now)),
        )
        .all()
    )

    candidates: list[Dict[str, Any]] = []
    bound_rule_ids: set[int] = set()
    for binding, rule in bindings:
        bound_rule_ids.add(int(rule.id))
        target_type = binding.target_type
        target_id = binding.target_id

        if target_type == MarginRuleTargetTypeEnum.GLOBAL:
            pass
        elif target_type == MarginRuleTargetTypeEnum.PROJECT:
            if project_id is None or target_id != project_id:
                continue
        elif target_type == MarginRuleTargetTypeEnum.QUOTATION:
            if quotation_id is None or target_id != quotation_id:
                continue
        else:
            continue

        should_evaluate_conditions = target_type == MarginRuleTargetTypeEnum.GLOBAL
        if should_evaluate_conditions and rule.conditions:
            matches = True
            for key, expected in rule.conditions.items():
                if not _value_matches(expected, context.get(key)):
                    matches = False
                    break
            if not matches:
                continue

        action_type, action_value = _extract_action_type_and_value(rule.action or {})
        if action_type is None or action_value is None:
            continue

        candidates.append(
            {
                "rule_id": int(rule.id),
                "binding_id": int(binding.id),
                "scope": target_type.value if hasattr(target_type, "value") else str(target_type),
                "scope_rank": _binding_scope_rank(target_type),
                "priority": int(binding.priority_override if binding.priority_override is not None else (rule.priority or 0)),
                "action_type": action_type,
                "action_value": action_value,
            }
        )

    implicit_rules = (
        db.query(MarginRule)
        .filter(
            MarginRule.is_active == True,  # noqa: E712
            MarginRule.status == MarginRuleStatusEnum.RELEASED,
            MarginRule.active_from <= now,
            (MarginRule.active_until.is_(None) | (MarginRule.active_until > now)),
        )
        .all()
    )

    for rule in implicit_rules:
        rule_id = int(rule.id)
        if rule_id in bound_rule_ids:
            continue

        if rule.conditions:
            matches = True
            for key, expected in rule.conditions.items():
                if not _value_matches(expected, context.get(key)):
                    matches = False
                    break
            if not matches:
                continue

        action_type, action_value = _extract_action_type_and_value(rule.action or {})
        if action_type is None or action_value is None:
            continue

        candidates.append(
            {
                "rule_id": rule_id,
                "binding_id": None,
                "scope": MarginRuleTargetTypeEnum.GLOBAL.value,
                "scope_rank": _binding_scope_rank(MarginRuleTargetTypeEnum.GLOBAL),
                "priority": int(rule.priority or 0),
                "action_type": action_type,
                "action_value": action_value,
            }
        )

    return sorted(
        candidates,
        key=lambda item: (
            item["scope_rank"],
            item["priority"],
            item["rule_id"],
        ),
        reverse=True,
    )


def apply_margin_rules(
    base_margin_pct: Decimal,
    context: Dict[str, Any],
    db: Optional[Session] = None,
    *,
    project_id: Optional[int] = None,
    quotation_id: Optional[int] = None,
) -> Decimal:
    """Return the margin percentage after evaluating active margin rules.

    Rules are bound to target scopes (global/project/quotation), filtered by
    context, then composed using deterministic phases:
    - additive adjustments (ADD/SUB)
    - clamps (MIN/MAX)
    - final override (SET)

    ``db`` is optional; if omitted, the base margin is returned directly.
    """
    if db is None:
        return base_margin_pct

    rules = _select_effective_rules(
        context=context,
        db=db,
        project_id=project_id,
        quotation_id=quotation_id,
    )

    if not rules:
        return base_margin_pct

    margin = Decimal(str(base_margin_pct or 0))

    for rule in rules:
        if rule["action_type"] == "ADD_MARGIN_PCT":
            margin += rule["action_value"]
        elif rule["action_type"] == "SUB_MARGIN_PCT":
            margin -= rule["action_value"]

    for rule in rules:
        if rule["action_type"] == "MIN_MARGIN":
            margin = max(margin, rule["action_value"])
        elif rule["action_type"] == "MAX_MARGIN":
            margin = min(margin, rule["action_value"])

    set_rules = [rule for rule in rules if rule["action_type"] == "SET_MARGIN"]
    if set_rules:
        margin = set_rules[0]["action_value"]

    return margin


def calculate_quotation_totals(
    subtotal: Optional[Decimal],
    discount_pct: Decimal,
    base_margin_pct: Decimal,
    otc_amount: Optional[Decimal] = None,
    mrc_amount: Optional[Decimal] = None,
    contract_duration_years: int = 5,
    context: Optional[Dict[str, Any]] = None,
    db: Optional[Session] = None,
    project_id: Optional[int] = None,
    quotation_id: Optional[int] = None,
) -> Dict[str, Decimal]:
    """Compute quotation totals and apply margin rules as necessary.

    Returns a dict containing ``system_generated_price``, ``subtotal``,
    ``discount_amount``, ``total_price``, ``margin_percentage`` (final
    percentage) and ``gross_margin``.

    When ``otc_amount`` and ``mrc_amount`` are provided,
    ``system_generated_price`` is calculated as
    ``otc_amount + (mrc_amount * 12 * contract_duration_years)``. Otherwise
    the provided ``subtotal`` is used directly as ``system_generated_price``.

    ``subtotal`` then represents the post-margin price:
    ``system_generated_price * (1 + margin_pct)``.
    ``context`` is provided to rule evaluation and ``db`` is required if rules
    should be used.
    """
    if context is None:
        context = {}

    if otc_amount is not None or mrc_amount is not None:
        otc = Decimal(str(otc_amount or 0))
        mrc = Decimal(str(mrc_amount or 0))
        duration = max(int(contract_duration_years or 0), 1)
        system_generated_price = otc + (mrc * Decimal("12") * Decimal(duration))
    else:
        system_generated_price = Decimal(str(subtotal or 0))

    system_generated_price = _round_pricing(system_generated_price)

    final_margin = base_margin_pct
    applied_rules: list[dict[str, Any]] = []
    if db is not None:
        selected_rules = _select_effective_rules(
            context=context,
            db=db,
            project_id=project_id,
            quotation_id=quotation_id,
        )

        margin = Decimal(str(base_margin_pct or 0))
        for rule in selected_rules:
            if rule["action_type"] == "ADD_MARGIN_PCT":
                previous = margin
                margin += rule["action_value"]
                applied_rules.append({**rule, "previous_margin": previous, "new_margin": margin})
            elif rule["action_type"] == "SUB_MARGIN_PCT":
                previous = margin
                margin -= rule["action_value"]
                applied_rules.append({**rule, "previous_margin": previous, "new_margin": margin})

        for rule in selected_rules:
            if rule["action_type"] == "MIN_MARGIN":
                previous = margin
                margin = max(margin, rule["action_value"])
                applied_rules.append({**rule, "previous_margin": previous, "new_margin": margin})
            elif rule["action_type"] == "MAX_MARGIN":
                previous = margin
                margin = min(margin, rule["action_value"])
                applied_rules.append({**rule, "previous_margin": previous, "new_margin": margin})

        set_rules = [rule for rule in selected_rules if rule["action_type"] == "SET_MARGIN"]
        if set_rules:
            set_rule = set_rules[0]
            previous = margin
            margin = set_rule["action_value"]
            applied_rules.append({**set_rule, "previous_margin": previous, "new_margin": margin})

        final_margin = margin

    subtotal_after_margin = _round_pricing(
        system_generated_price * (Decimal("1") + (final_margin / Decimal("100")))
    )
    discount_amount = _round_pricing(subtotal_after_margin * (discount_pct / Decimal("100")))
    total_price = _round_pricing(subtotal_after_margin - discount_amount)
    gross_margin = _round_pricing(total_price - system_generated_price)

    return {
        "system_generated_price": system_generated_price,
        "subtotal": subtotal_after_margin,
        "price_before_discount": system_generated_price,
        "discount_amount": discount_amount,
        "total_price": total_price,
        "margin_percentage": final_margin,
        "gross_margin": gross_margin,
        "applied_rules": applied_rules,
    }
