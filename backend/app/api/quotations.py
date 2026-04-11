"""Quotations API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, UTC
import math
from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission, normalize_role
from ..models import User, Project, ProjectStatusEnum, Quotation, QuotationLineItem, QuotationStatusEnum, PricingItem, CostTypeEnum, MarginRuleApplication, MarginRule
from ..schemas import QuotationCreate, QuotationUpdate, QuotationResponse, QuotationLineItemCreate, QuotationLineItemResponse

router = APIRouter()


from ..services.margin_calculator import calculate_quotation_totals
from ..services.baseline_pricing import estimate_baseline_for_project
from ..services.resource_sizing import get_resource_sizing_assumptions


def _line_items_total(quotation: Quotation) -> Decimal:
    """Calculate total line items value.

    Cloud items store their full contract recurring amount (MRC × 12 × years).
    OTC items (hardware, software, man_day) store the one-time total.
    All line_total values can be summed directly.
    """
    total = Decimal("0")
    for item in (quotation.line_items or []):
        item_total = Decimal(str(item.line_total or 0))
        total += item_total
    return total


def _expected_contract_total(quotation: Quotation) -> Decimal:
    otc_amount = Decimal(str(quotation.otc_amount or 0))
    mrc_amount = Decimal(str(quotation.mrc_amount or 0))
    duration_years = max(int(quotation.contract_duration_years or 0), 1)
    return otc_amount + (mrc_amount * Decimal("12") * Decimal(duration_years))


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _qty(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _normalize_level0_name(raw: str) -> str:
    return str(raw or "").strip().lower().replace("-", " ").replace("_", " ")


def _cost_type_from_level0_name(name: str) -> CostTypeEnum | None:
    normalized = _normalize_level0_name(name)
    if normalized == "hardware":
        return CostTypeEnum.HARDWARE
    if normalized == "software":
        return CostTypeEnum.SOFTWARE
    if normalized == "cloud":
        return CostTypeEnum.CLOUD
    if normalized in {"man day", "manday", "man days"}:
        return CostTypeEnum.MAN_DAY
    return None


def _resolve_line_item_cost_type(pricing_item: PricingItem) -> CostTypeEnum:
    explicit_cost_type = pricing_item.cost_type
    if isinstance(explicit_cost_type, CostTypeEnum):
        return explicit_cost_type
    if explicit_cost_type is not None:
        normalized = _normalize_level0_name(str(explicit_cost_type))
        mapped_explicit = _cost_type_from_level0_name(normalized)
        if mapped_explicit is not None:
            return mapped_explicit

    category = pricing_item.category
    while category is not None:
        mapped = _cost_type_from_level0_name(category.name)
        if mapped:
            return mapped
        category = category.parent

    return CostTypeEnum.SOFTWARE


def _level0_category_label(cost_type: CostTypeEnum) -> str:
    key = cost_type.value if hasattr(cost_type, "value") else str(cost_type)
    return "man day" if key == "man_day" else str(key)


def _resource_bucket_for_item(item: QuotationLineItem) -> str:
    cost_type = str(item.cost_type.value if hasattr(item.cost_type, "value") else item.cost_type).lower()
    if cost_type == "hardware":
        return "hardware"
    if cost_type == "cloud":
        return "cloud"
    if cost_type == "man_day":
        return "man_day"
    return "software"


def _history_weighted_profile(
    quotation: Quotation,
    db: Session,
    *,
    contract_duration_years: int,
) -> dict | None:
    target_cards, target_transactions = _project_forecast_values(quotation.project, contract_duration_years)
    target_cards_f = float(target_cards or 0)
    target_transactions_f = float(target_transactions or 0)

    historical = (
        db.query(Quotation)
        .join(Project, Quotation.project_id == Project.id)
        .filter(
            Quotation.id != quotation.id,
            Quotation.status.in_([QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]),
            Project.rfp_pricing_model == quotation.project.rfp_pricing_model,
        )
        .all()
    )

    weighted_shares = {
        "hardware": Decimal("0"),
        "software": Decimal("0"),
        "cloud": Decimal("0"),
        "man_day": Decimal("0"),
    }
    weighted_share_sum = Decimal("0")
    weighted_intensity = {
        "hardware": Decimal("0"),
        "software": Decimal("0"),
        "cloud": Decimal("0"),
        "man_day": Decimal("0"),
    }
    weighted_intensity_weight = {
        "hardware": Decimal("0"),
        "software": Decimal("0"),
        "cloud": Decimal("0"),
        "man_day": Decimal("0"),
    }

    sample_count = 0
    score_sum = 0.0

    for candidate in historical:
        if not candidate.project or not candidate.line_items:
            continue

        candidate_total = _line_items_total(candidate)
        if candidate_total <= 0:
            continue

        cand_cards, cand_transactions = _project_forecast_values(candidate.project, contract_duration_years)
        cand_cards_f = float(cand_cards or 0)
        cand_transactions_f = float(cand_transactions or 0)

        card_distance = abs(math.log((cand_cards_f + 1.0) / (target_cards_f + 1.0)))
        tx_distance = abs(math.log((cand_transactions_f + 1.0) / (target_transactions_f + 1.0)))
        distance = card_distance + tx_distance

        if quotation.project.region and candidate.project.region and quotation.project.region != candidate.project.region:
            distance += 0.2
        if quotation.project.opportunity_type and candidate.project.opportunity_type and quotation.project.opportunity_type != candidate.project.opportunity_type:
            distance += 0.15

        score = 1.0 / (1.0 + distance)
        if score <= 0:
            continue

        score_decimal = Decimal(str(score))
        sample_count += 1
        score_sum += score

        for item in candidate.line_items:
            bucket = _resource_bucket_for_item(item)
            line_total = Decimal(str(item.line_total or 0))
            if line_total <= 0:
                continue

            share = line_total / candidate_total
            weighted_shares[bucket] += score_decimal * share
            weighted_share_sum += score_decimal * share

            quantity = Decimal(str(item.quantity or 0))
            if quantity <= 0:
                continue

            if bucket == "cloud":
                demand_scale = Decimal(str(cand_transactions_f / 1_000_000)) if cand_transactions_f > 0 else Decimal("0")
            else:
                demand_scale = Decimal(str(cand_cards_f / 100_000)) if cand_cards_f > 0 else Decimal("0")

            if demand_scale > 0:
                intensity = quantity / demand_scale
                weighted_intensity[bucket] += score_decimal * intensity
                weighted_intensity_weight[bucket] += score_decimal

    if sample_count == 0:
        return None

    normalized_shares: dict[str, Decimal] = {}
    if weighted_share_sum > 0:
        for key, value in weighted_shares.items():
            normalized_shares[key] = value / weighted_share_sum
    else:
        normalized_shares = {
            "hardware": Decimal("0.50"),
            "software": Decimal("0.30"),
            "man_day": Decimal("0.20"),
            "cloud": Decimal("1.00"),
        }

    average_intensity: dict[str, Decimal] = {}
    for key, value in weighted_intensity.items():
        weight = weighted_intensity_weight[key]
        if weight > 0:
            average_intensity[key] = value / weight

    confidence = min(1.0, sample_count / 5.0) * min(1.0, score_sum / 3.0)

    return {
        "sample_count": sample_count,
        "confidence": confidence,
        "shares": normalized_shares,
        "intensity": average_intensity,
    }


def _project_forecast_values(project: Project, contract_duration_years: int) -> tuple[Decimal, Decimal]:
    horizon_years = 10 if int(contract_duration_years or 0) >= 10 else 5
    if horizon_years >= 10:
        cards = Decimal(str(project.card_volume_forecast_10y or 0))
        transactions = Decimal(str(project.transaction_volume_forecast_10y or 0))
    else:
        cards = Decimal(str(project.card_volume_forecast_5y or 0))
        transactions = Decimal(str(project.transaction_volume_forecast_5y or 0))
    return cards, transactions


def _pick_catalog_item_by_type(
    db: Session,
    cost_type: CostTypeEnum,
    *,
    preferred_prefixes: tuple[str, ...],
) -> PricingItem | None:
    items = (
        db.query(PricingItem)
        .filter(PricingItem.is_active.is_(True), PricingItem.cost_type == cost_type)
        .order_by(PricingItem.price.asc(), PricingItem.id.asc())
        .all()
    )
    if not items:
        return None

    for item in items:
        sku = str(item.sku or "").upper()
        if any(sku.startswith(prefix) for prefix in preferred_prefixes):
            return item

    return items[0]


def _allocate_amounts(total: Decimal, keys: list[str], weights: dict[str, Decimal]) -> dict[str, Decimal]:
    if total <= 0 or not keys:
        return {key: Decimal("0.00") for key in keys}

    normalized_total_weight = sum((weights.get(key, Decimal("0")) for key in keys), Decimal("0"))
    if normalized_total_weight <= 0:
        even_weight = Decimal("1") / Decimal(len(keys))
        weights = {key: even_weight for key in keys}
        normalized_total_weight = Decimal("1")

    allocated: dict[str, Decimal] = {}
    running = Decimal("0.00")
    for key in keys[:-1]:
        ratio = (weights.get(key, Decimal("0")) / normalized_total_weight)
        value = _money(total * ratio)
        allocated[key] = value
        running += value

    allocated[keys[-1]] = _money(total - running)
    return allocated


def _build_generated_line_items(
    quotation: Quotation,
    db: Session,
) -> list[QuotationLineItem]:
    contract_duration_years = max(int(quotation.contract_duration_years or 0), 1)
    otc_target = Decimal(str(quotation.otc_amount or 0))
    recurring_target = Decimal(str(quotation.mrc_amount or 0)) * Decimal("12") * Decimal(contract_duration_years)

    cards_forecast, transactions_forecast = _project_forecast_values(quotation.project, contract_duration_years)
    history_profile = _history_weighted_profile(
        quotation,
        db,
        contract_duration_years=contract_duration_years,
    )

    catalog_items = {
        "hardware": _pick_catalog_item_by_type(db, CostTypeEnum.HARDWARE, preferred_prefixes=("HW-",)),
        "software": _pick_catalog_item_by_type(db, CostTypeEnum.SOFTWARE, preferred_prefixes=("SW-",)),
        "man_day": _pick_catalog_item_by_type(db, CostTypeEnum.MAN_DAY, preferred_prefixes=("MD-", "SW-MD")),
        "cloud": _pick_catalog_item_by_type(db, CostTypeEnum.CLOUD, preferred_prefixes=("CL-",)),
    }

    otc_keys = [key for key in ("hardware", "software", "man_day") if catalog_items.get(key)]
    recurring_keys = [key for key in ("cloud",) if catalog_items.get(key)]

    if not otc_keys and not recurring_keys:
        return []

    history_shares = history_profile["shares"] if history_profile else {}

    otc_weights = {
        "hardware": Decimal(str(history_shares.get("hardware", Decimal("0.50")))),
        "software": Decimal(str(history_shares.get("software", Decimal("0.30")))),
        "man_day": Decimal(str(history_shares.get("man_day", Decimal("0.20")))),
    }
    if "man_day" in otc_keys:
        otc_weights["man_day"] = max(otc_weights["man_day"], Decimal("0.05"))

    otc_alloc = _allocate_amounts(
        _money(otc_target),
        otc_keys,
        otc_weights,
    )
    recurring_alloc = _allocate_amounts(
        _money(recurring_target),
        recurring_keys,
        {"cloud": Decimal("1")},
    )

    # Calculate reasonable quantity hints based on allocation amounts
    # Use a base quantity and scale based on the allocated amount
    quantity_hints = {
        "hardware": Decimal("5.00"),   # Base: 5 hardware units
        "software": Decimal("3.00"),   # Base: 3 software licenses  
        "man_day": Decimal("10.00"),  # Base: 10 man-days
        "cloud": Decimal("100.00"),   # Base: 100 units (GB/month or instances)
    }

    if history_profile:
        confidence = Decimal(str(history_profile.get("confidence", 0)))
        blend = min(Decimal("0.80"), max(Decimal("0.20"), confidence))
        profile_intensity = history_profile.get("intensity", {})
        for key in ("hardware", "software", "man_day", "cloud"):
            historical_hint = profile_intensity.get(key)
            if historical_hint is None:
                continue
            blended = (quantity_hints[key] * (Decimal("1") - blend)) + (Decimal(str(historical_hint)) * blend)
            quantity_hints[key] = max(Decimal("1.00"), _qty(blended))

    generated: list[QuotationLineItem] = []
    for resource_key, amount in {**otc_alloc, **recurring_alloc}.items():
        if amount <= 0:
            continue

        pricing_item = catalog_items.get(resource_key)
        if not pricing_item:
            continue

        unit_price = Decimal(str(pricing_item.price or 0))
        if unit_price <= 0:
            continue

        # For cloud items, use the full recurring contract amount for quantity calculation
        is_cloud = pricing_item.cost_type == CostTypeEnum.CLOUD
        calc_amount = amount  # For OTC items, amount = allocated OTC amount
        if is_cloud:
            # Use full recurring contract amount (MRC × 12 × years) for cloud items
            calc_amount = recurring_alloc.get("cloud", Decimal("0"))

        hinted_qty = quantity_hints[resource_key]
        hinted_total = _money(hinted_qty * unit_price)
        if hinted_total <= 0:
            hinted_total = _money(unit_price)

        scale_factor = calc_amount / hinted_total if hinted_total > 0 else Decimal("1")
        quantity = _qty(hinted_qty * scale_factor)
        if quantity <= 0:
            quantity = Decimal("0.01")

        # For cloud items, line_total is the MONTHLY recurring cost (not total)
        # The total contract value will be calculated as: OTC + (MRC × 12 × years)
        line_total = _money(quantity * unit_price)
        
        if line_total <= 0:
            line_total = _money(amount)
            quantity = _qty(line_total / unit_price)

        resolved_cost_type = _resolve_line_item_cost_type(pricing_item)

        generated.append(
            QuotationLineItem(
                quotation_id=quotation.id,
                pricing_item_id=pricing_item.id,
                name=pricing_item.name,
                description=pricing_item.description,
                quantity=quantity,
                unit_price=unit_price,
                line_total=line_total,
                category=_level0_category_label(resolved_cost_type),
                cost_type=resolved_cost_type,
            )
        )

    if not generated:
        return []

    # Cloud items store the full recurring contract amount (MRC × 12 × years)
    cloud_monthly_total = _money(sum(
        (Decimal(str(item.line_total or 0)) for item in generated 
         if (item.cost_type.value == 'cloud' if hasattr(item.cost_type, 'value') else str(item.cost_type).lower() == 'cloud')
        ), 
        Decimal("0")
    ))
    otc_total = _money(sum(
        (Decimal(str(item.line_total or 0)) for item in generated 
         if not (item.cost_type.value == 'cloud' if hasattr(item.cost_type, 'value') else str(item.cost_type).lower() == 'cloud')
        ), 
        Decimal("0")
    ))
    # Ensure line items match the quotation's otc_amount and mrc_amount
    # Calculate expected vs actual and adjust the last item if needed
    expected_otc = otc_target
    expected_cloud_total = recurring_target  # Full contract recurring amount

    # Calculate variance
    otc_variance = expected_otc - otc_total
    cloud_variance = expected_cloud_total - cloud_monthly_total
    
    # Adjust the last OTC or cloud item if there's a significant variance
    if abs(otc_variance) > Decimal("0.01") and generated:
        # Find the last OTC item
        for item in reversed(generated):
            is_cloud = item.cost_type.value == 'cloud' if hasattr(item.cost_type, 'value') else str(item.cost_type).lower() == 'cloud'
            if not is_cloud:
                item.line_total = _money(Decimal(str(item.line_total or 0)) + otc_variance)
                if Decimal(str(item.unit_price or 0)) > 0:
                    item.quantity = _qty(item.line_total / Decimal(str(item.unit_price)))
                break
    
    if abs(cloud_variance) > Decimal("0.01") and generated:
        # Find the last cloud item
        for item in reversed(generated):
            is_cloud = item.cost_type.value == 'cloud' if hasattr(item.cost_type, 'value') else str(item.cost_type).lower() == 'cloud'
            if is_cloud:
                item.line_total = _money(Decimal(str(item.line_total or 0)) + cloud_variance)
                if Decimal(str(item.unit_price or 0)) > 0:
                    item.quantity = _qty(item.line_total / Decimal(str(item.unit_price)))
                break
    
    return generated


def _sync_generated_line_items_for_forecast_baseline(quotation: Quotation, db: Session):
    baseline_source = str(quotation.baseline_source or "")
    if not baseline_source.startswith("forecast_factor_"):
        return

    generated_items = _build_generated_line_items(quotation, db)
    if not generated_items:
        return

    existing_items = db.query(QuotationLineItem).filter(QuotationLineItem.quotation_id == quotation.id).all()
    for existing in existing_items:
        db.delete(existing)
    db.flush()

    for item in generated_items:
        db.add(item)
    db.flush()


def _validate_line_item_alignment(quotation: Quotation):
    if not quotation.line_items:
        return

    line_items_total = _line_items_total(quotation)
    expected_total = _expected_contract_total(quotation)
    variance = abs(line_items_total - expected_total)

    if variance > Decimal("100"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Line-item breakdown must align with baseline OTC/MRC total. "
                f"Expected {expected_total.quantize(Decimal('0.01'))}, got {line_items_total.quantize(Decimal('0.01'))}."
            ),
        )


async def _recalculate_quotation_totals(quotation: Quotation, db: Session, validate_alignment: bool = True):
    """Recalculate quotation totals based on line items, discounts, and margins.

    The old implementation manually summed line items and applied the margin
    percentage if present.  We now delegate to the margin calculator service so
    that configured margin rules can influence the resulting percentage.
    """
    otc_amount = Decimal(str(quotation.otc_amount or 0))
    mrc_amount = Decimal(str(quotation.mrc_amount or 0))
    duration_years = int(quotation.contract_duration_years or 5)

    # build a minimal context for rule evaluation; include any project-level
    # attributes that might be used by rules (region, opportunity type, etc.)
    context = {}
    if quotation.project:
        context["region"] = quotation.project.region
        context["opportunity_type"] = quotation.project.opportunity_type
        context["customer_name"] = quotation.project.customer_name
        context["rfp_pricing_model"] = quotation.project.rfp_pricing_model
        context["card_volume_forecast_5y"] = quotation.project.card_volume_forecast_5y
        context["card_volume_forecast_10y"] = quotation.project.card_volume_forecast_10y
        context["transaction_volume_forecast_5y"] = quotation.project.transaction_volume_forecast_5y
        context["transaction_volume_forecast_10y"] = quotation.project.transaction_volume_forecast_10y

    line_items = quotation.line_items or []
    if line_items:
        cost_type_totals: dict[str, Decimal] = {}
        for item in line_items:
            cost_type_raw = item.cost_type.value if hasattr(item.cost_type, "value") else item.cost_type
            cost_type = str(cost_type_raw or "").strip().lower()
            if not cost_type:
                continue
            cost_type_totals[cost_type] = cost_type_totals.get(cost_type, Decimal("0")) + Decimal(str(item.line_total or 0))

        if cost_type_totals:
            dominant_cost_type = max(cost_type_totals.items(), key=lambda entry: entry[1])[0]
            context["cost_type"] = dominant_cost_type
            context["cost_types"] = sorted(cost_type_totals.keys())

    results = calculate_quotation_totals(
        subtotal=None,
        discount_pct=quotation.discount_percentage,
        base_margin_pct=quotation.margin_percentage,
        otc_amount=otc_amount,
        mrc_amount=mrc_amount,
        contract_duration_years=duration_years,
        context=context,
        db=db,
        project_id=int(quotation.project_id) if quotation.project_id is not None else None,
        quotation_id=int(quotation.id) if quotation.id is not None else None,
    )

    quotation.subtotal = results["subtotal"]
    quotation.price_before_discount = results["price_before_discount"]
    quotation.total_price = results["total_price"]
    # update margin percentage in case a rule overrode it
    quotation.margin_percentage = results["margin_percentage"]
    quotation.gross_margin = results["gross_margin"]

    db.query(MarginRuleApplication).filter(MarginRuleApplication.quotation_id == quotation.id).delete()
    for applied in (results.get("applied_rules") or []):
        db.add(
            MarginRuleApplication(
                rule_id=int(applied["rule_id"]),
                project_id=int(quotation.project_id),
                quotation_id=int(quotation.id),
                applied_by=int(quotation.created_by),
                previous_margin_percentage=Decimal(str(applied["previous_margin"])),
                applied_margin_percentage=Decimal(str(applied["new_margin"])),
                projected_revenue=Decimal(str(results["total_price"])),
                projected_cogs=Decimal(str(results["total_price"] - results["gross_margin"])),
                projected_profit=Decimal(str(results["gross_margin"])),
            )
        )

    if validate_alignment:
        _validate_line_item_alignment(quotation)


def _project_status_value(status_value) -> str:
    if hasattr(status_value, "value"):
        normalized = str(status_value.value)
    else:
        normalized = str(status_value)

    if "." in normalized:
        normalized = normalized.split(".")[-1]

    return normalized.lower()


def _attach_latest_margin_rule_metadata(quotation: Quotation, db: Session) -> None:
    latest_application = (
        db.query(MarginRuleApplication, MarginRule)
        .join(MarginRule, MarginRule.id == MarginRuleApplication.rule_id)
        .filter(MarginRuleApplication.quotation_id == quotation.id)
        .order_by(MarginRuleApplication.applied_at.desc(), MarginRuleApplication.id.desc())
        .first()
    )

    if not latest_application:
        quotation.applied_margin_rule_id = None
        quotation.applied_margin_rule_name = None
        quotation.applied_margin_rule_applied_at = None
        return

    application, rule = latest_application
    quotation.applied_margin_rule_id = application.rule_id
    quotation.applied_margin_rule_name = rule.rule_name
    quotation.applied_margin_rule_applied_at = application.applied_at


def _quotation_status_value(status_value) -> str:
    if hasattr(status_value, "value"):
        normalized = str(status_value.value)
    else:
        normalized = str(status_value)

    if "." in normalized:
        normalized = normalized.split(".")[-1]

    return normalized.lower()


def _ensure_quotation_is_mutable(quotation: Quotation):
    if _quotation_status_value(quotation.status) != QuotationStatusEnum.DRAFT.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft quotations can be modified or deleted",
        )


def _validate_quotation_status_transition(current_status, target_status: str):
    next_status = (target_status or "").lower()
    current = _quotation_status_value(current_status)

    allowed_transitions = {
        QuotationStatusEnum.DRAFT.value: {
            QuotationStatusEnum.DRAFT.value,
            QuotationStatusEnum.APPROVED.value,
        },
        QuotationStatusEnum.APPROVED.value: {
            QuotationStatusEnum.APPROVED.value,
            QuotationStatusEnum.SENT.value,
        },
        QuotationStatusEnum.SENT.value: {
            QuotationStatusEnum.SENT.value,
        },
    }

    if next_status not in allowed_transitions.get(current, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid quotation status transition: {current} -> {next_status}",
        )


@router.get("/", response_model=List[QuotationResponse])
async def get_quotations(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    project_id: int = Query(None),
    status: str = Query(None),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get all quotations."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    query = db.query(Quotation)

    if project_id:
        query = query.filter(Quotation.project_id == project_id)
    if status:
        query = query.filter(Quotation.status == status)

    if current_user_role != "admin":
        query = query.filter(Quotation.created_by == current_user_id)

    # Sort by version_number DESC, then by created_at DESC to get latest quotations first
    # This ensures the "latest" quotation (highest version or most recent) is returned first
    quotations = query.order_by(Quotation.version_number.desc(), Quotation.created_at.desc()).offset(skip).limit(limit).all()
    for quotation in quotations:
        _attach_latest_margin_rule_metadata(quotation, db)
    return quotations


@router.post("/", response_model=QuotationResponse, status_code=status.HTTP_201_CREATED)
async def create_quotation(
    quotation_data: QuotationCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Create a new quotation."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    existing_quotations = db.query(Quotation).filter(
        Quotation.project_id == quotation_data.project_id
    ).all()

    if any(_quotation_status_value(q.status) == QuotationStatusEnum.DRAFT.value for q in existing_quotations):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Draft quotation already exists for this project. Update or delete it before creating a new version.",
        )

    version_number = max([q.version_number for q in existing_quotations], default=0) + 1

    input_data = quotation_data.model_dump(exclude={"line_items"})
    line_items = quotation_data.line_items or []

    project = db.query(Project).filter(Project.id == quotation_data.project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if _project_status_value(project.status) in {ProjectStatusEnum.WON.value, ProjectStatusEnum.LOST.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot create quotations for projects marked as won or lost.",
        )

    # Extract factors from quotation_data (default to 1.0 if not provided)
    otc_factor = input_data.get("otc_factor", Decimal("1.0"))
    mrc_factor = input_data.get("mrc_factor", Decimal("1.0"))

    baseline = {
        "otc_amount": Decimal("0"),
        "mrc_amount": Decimal("0"),
        "sample_size": 0,
        "source": "manual",
    }
    provided_fields = quotation_data.model_fields_set
    provided_otc = "otc_amount" in provided_fields
    provided_mrc = "mrc_amount" in provided_fields

    if not provided_otc and not provided_mrc:
        # Only pass explicit factor overrides; if not provided, let estimate_baseline_for_project
        # fall back to resource_sizing_assumptions from the database.
        explicit_otc_factor = otc_factor if "otc_factor" in provided_fields else None
        explicit_mrc_factor = mrc_factor if "mrc_factor" in provided_fields else None
        baseline = estimate_baseline_for_project(
            project,
            db,
            contract_duration_years=int(input_data.get("contract_duration_years") or 5),
            otc_factor=explicit_otc_factor,
            mrc_factor=explicit_mrc_factor,
        )
        input_data["otc_amount"] = baseline["otc_amount"]
        input_data["mrc_amount"] = baseline["mrc_amount"]

    # Ensure factors are stored in input_data for the quotation
    input_data["otc_factor"] = otc_factor
    input_data["mrc_factor"] = mrc_factor

    db_quotation = Quotation(
        **input_data,
        created_by=current_user_id,
        version_number=version_number,
        baseline_source=baseline["source"],
        baseline_sample_size=baseline["sample_size"],
    )
    db.add(db_quotation)
    db.flush()
    if not db_quotation.quotation_code:
        db_quotation.quotation_code = f"Q-{db_quotation.project_id:06d}-V{db_quotation.version_number:03d}"

    for item_data in line_items:
        line_total = item_data.quantity * item_data.unit_price
        db_item = QuotationLineItem(
            quotation_id=db_quotation.id,
            **item_data.model_dump(exclude={"line_total"}),
            line_total=line_total,
        )
        db.add(db_item)

    if not line_items:
        _sync_generated_line_items_for_forecast_baseline(db_quotation, db)

    db.flush()

    await _recalculate_quotation_totals(db_quotation, db)
    db.commit()
    db.refresh(db_quotation)
    _attach_latest_margin_rule_metadata(db_quotation, db)

    return db_quotation


@router.get("/{quotation_id}", response_model=QuotationResponse)
async def get_quotation(
    quotation_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get quotation by ID."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    if current_user_role != "admin":
        if quotation.created_by != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    _attach_latest_margin_rule_metadata(quotation, db)

    return quotation


@router.put("/{quotation_id}", response_model=QuotationResponse)
async def update_quotation(
    quotation_id: int,
    quotation_data: QuotationUpdate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Update quotation."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    if current_user_role != "admin":
        if quotation.created_by != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    update_data = quotation_data.model_dump(exclude_unset=True)

    if (
        "discount_percentage" in update_data
        or "margin_percentage" in update_data
        or "otc_amount" in update_data
        or "mrc_amount" in update_data
        or "contract_duration_years" in update_data
    ) and (
        _quotation_status_value(quotation.status) != QuotationStatusEnum.DRAFT.value
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft quotations can be modified or deleted",
        )

    if "status" in update_data and update_data["status"] is not None:
        _validate_quotation_status_transition(quotation.status, update_data["status"])
        if update_data["status"].lower() == QuotationStatusEnum.SENT.value:
            quotation.sent_at = quotation.sent_at or datetime.now(UTC)

    # Check if factors are being updated - if so, recalculate amounts
    factors_updated = "otc_factor" in update_data or "mrc_factor" in update_data
    amounts_updated = "otc_amount" in update_data or "mrc_amount" in update_data
    
    if factors_updated and not amounts_updated:
        # Recalculate OTC/MRC based on new factors
        otc_factor = Decimal(str(update_data.get("otc_factor", quotation.otc_factor or 1)))
        mrc_factor = Decimal(str(update_data.get("mrc_factor", quotation.mrc_factor or 1)))
        
        baseline = estimate_baseline_for_project(
            quotation.project,
            db,
            contract_duration_years=int(quotation.contract_duration_years or 5),
            otc_factor=otc_factor,
            mrc_factor=mrc_factor,
        )
        quotation.otc_amount = baseline["otc_amount"]
        quotation.mrc_amount = baseline["mrc_amount"]
        quotation.baseline_source = baseline["source"]
        quotation.baseline_sample_size = baseline["sample_size"]
        
        # Regenerate line items for new amounts
        _sync_generated_line_items_for_forecast_baseline(quotation, db)
    
    for field, value in update_data.items():
        setattr(quotation, field, value)

    if (
        "discount_percentage" in update_data
        or "margin_percentage" in update_data
        or "otc_amount" in update_data
        or "mrc_amount" in update_data
        or "contract_duration_years" in update_data
        or factors_updated
    ):
        if "contract_duration_years" in update_data and (
            "otc_amount" not in update_data and "mrc_amount" not in update_data and not factors_updated
        ):
            baseline = estimate_baseline_for_project(
                quotation.project,
                db,
                contract_duration_years=int(update_data["contract_duration_years"] or 5),
            )
            quotation.otc_amount = baseline["otc_amount"]
            quotation.mrc_amount = baseline["mrc_amount"]
            quotation.baseline_source = baseline["source"]
            quotation.baseline_sample_size = baseline["sample_size"]

        # Only regenerate line items if factors changed OR duration changed without explicit amounts
        # Do NOT regenerate if user explicitly provided otc_amount/mrc_amount (e.g., from Pricing Calculator)
        should_regenerate = factors_updated  # Factor changes always regenerate
        if "contract_duration_years" in update_data and not should_regenerate:
            # Duration changed - only regenerate if amounts not explicitly provided
            if "otc_amount" not in update_data and "mrc_amount" not in update_data:
                should_regenerate = True
        
        if should_regenerate:
            _sync_generated_line_items_for_forecast_baseline(quotation, db)

        # Recalculate totals (margins, etc.)
        # Don't validate alignment when user provides amounts from Pricing Calculator
        validate_alignment = "otc_amount" not in update_data and "mrc_amount" not in update_data and not factors_updated
        await _recalculate_quotation_totals(quotation, db, validate_alignment=validate_alignment)

    db.commit()
    db.refresh(quotation)
    _attach_latest_margin_rule_metadata(quotation, db)
    return quotation


@router.delete("/{quotation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quotation(
    quotation_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete quotation."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.DELETE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    if current_user_role != "admin":
        if quotation.created_by != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    _ensure_quotation_is_mutable(quotation)

    db.delete(quotation)
    db.commit()


@router.get("/{quotation_id}/items", response_model=List[QuotationLineItemResponse])
async def get_quotation_items(
    quotation_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get all line items for a quotation."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    return quotation.line_items


@router.post("/{quotation_id}/items", response_model=QuotationLineItemResponse, status_code=status.HTTP_201_CREATED)
# New endpoint to recalculate quotation from factors
@router.post("/recalculate-from-factors/{project_id}", response_model=dict)
async def recalculate_quotation_from_factors(
    project_id: int,
    otc_factor: float = 1.0,
    mrc_factor: float = 1.0,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Calculate quotation OTC/MRC amounts based on project volumes and provided factors.
    
    Args:
        project_id: Project ID
        otc_factor: OTC multiplier factor (default 1.0)
        mrc_factor: MRC multiplier factor (default 1.0)
    
    Returns:
        Dict with otc_amount and mrc_amount
    """
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # Use default contract duration of 5 years
    contract_duration_years = 5
    baseline = estimate_baseline_for_project(
        project, 
        db, 
        contract_duration_years,
        otc_factor=Decimal(str(otc_factor)),
        mrc_factor=Decimal(str(mrc_factor)),
    )
    
    return {
        "otc_amount": int(baseline["otc_amount"]),
        "mrc_amount": int(baseline["mrc_amount"]),
        "source": baseline["source"],
    }
async def add_quotation_item(
    quotation_id: int,
    item_data: QuotationLineItemCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Add a line item to a quotation."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    _ensure_quotation_is_mutable(quotation)

    line_total = item_data.quantity * item_data.unit_price

    db_item = QuotationLineItem(
        quotation_id=quotation_id,
        **item_data.model_dump(exclude={"line_total"}),
        line_total=line_total,
    )
    db.add(db_item)
    db.flush()
    db.refresh(db_item)

    await _recalculate_quotation_totals(quotation, db, validate_alignment=False)
    db.commit()

    return db_item


@router.put("/{quotation_id}/items/{item_id}", response_model=QuotationLineItemResponse)
async def update_quotation_item(
    quotation_id: int,
    item_id: int,
    item_data: QuotationLineItemCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Update a quotation line item."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    item = db.query(QuotationLineItem).filter(
        QuotationLineItem.id == item_id,
        QuotationLineItem.quotation_id == quotation_id
    ).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Line item not found",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    _ensure_quotation_is_mutable(quotation)

    line_total = item_data.quantity * item_data.unit_price

    update_data = item_data.model_dump(exclude={"line_total"})
    for field, value in update_data.items():
        setattr(item, field, value)
    item.line_total = line_total

    db.flush()
    db.refresh(item)

    await _recalculate_quotation_totals(quotation, db, validate_alignment=False)
    db.commit()

    return item


@router.delete("/{quotation_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quotation_item(
    quotation_id: int,
    item_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete a quotation line item."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    item = db.query(QuotationLineItem).filter(
        QuotationLineItem.id == item_id,
        QuotationLineItem.quotation_id == quotation_id
    ).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Line item not found",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    _ensure_quotation_is_mutable(quotation)

    db.delete(item)
    db.flush()

    await _recalculate_quotation_totals(quotation, db, validate_alignment=False)
    db.commit()


@router.get("/{quotation_id}/export/pdf")
async def export_quotation_pdf(
    quotation_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Export quotation as PDF."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.EXPORT):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quotation not found",
        )

    otc_amount = Decimal(str(quotation.otc_amount or 0))
    mrc_amount = Decimal(str(quotation.mrc_amount or 0))
    contract_duration_years = int(quotation.contract_duration_years or 5)
    subtotal = Decimal(str(quotation.subtotal or 0))
    system_generated_price = Decimal(str(quotation.price_before_discount or 0))
    discounted_final_price = Decimal(str(quotation.total_price or 0))
    discount_percentage = Decimal(str(quotation.discount_percentage or 0))
    margin_percentage = Decimal(str(quotation.margin_percentage or 0))
    sizing_assumptions = get_resource_sizing_assumptions(db)
    sizing_assumptions_payload = {
        "source": sizing_assumptions["source"],
        "values": {
            key: float(value)
            for key, value in sizing_assumptions["values"].items()
        },
    }
    pricing_summary = {
        "labels": {
            "system_generated_price": "System Generated Price",
            "subtotal": "Subtotal (After Margin)",
            "discounted_final_price": "Discounted Final Price",
        },
        "otc_amount": float(otc_amount),
        "mrc_amount": float(mrc_amount),
        "contract_duration_years": contract_duration_years,
        "subtotal": float(subtotal),
        "margin_percentage": float(margin_percentage),
        "discount_percentage": float(discount_percentage),
        "system_generated_price": float(system_generated_price),
        "discounted_final_price": float(discounted_final_price),
        "baseline_source": quotation.baseline_source,
        "baseline_sample_size": int(quotation.baseline_sample_size or 0),
        "resource_sizing_assumptions": sizing_assumptions_payload,
        "formula": (
            f"System Generated Price = {float(otc_amount):.2f} + ({float(mrc_amount):.2f} x 12 x {contract_duration_years}); "
            f"Subtotal = {float(system_generated_price):.2f} x (1 + {float(margin_percentage):.2f}%); "
            f"Final = {float(subtotal):.2f} x (1 - {float(discount_percentage):.2f}%)"
        ),
    }

    return {
        "message": "PDF export will be implemented in Phase 2",
        "quotation_id": quotation_id,
        "quotation_code": quotation.quotation_code,
        "quotation_version": quotation.version_number,
        "pricing_summary": pricing_summary,
        "pdf_template_payload": {
            "metadata": {
                "quotation_id": quotation_id,
                "quotation_code": quotation.quotation_code,
                "quotation_version": quotation.version_number,
                "project_id": quotation.project_id,
                "project_name": quotation.project.name if quotation.project else None,
                "customer_name": quotation.project.customer_name if quotation.project else None,
                "currency": quotation.currency,
                "status": _quotation_status_value(quotation.status),
                "generated_at": datetime.now(UTC).isoformat(),
            },
            "sections": {
                "pricing_overview": pricing_summary,
                "resource_sizing_assumptions": sizing_assumptions_payload,
                "line_items": [
                    {
                        "name": item.name,
                        "description": item.description,
                        "quantity": float(item.quantity),
                        "unit_price": float(item.unit_price),
                        "line_total": float(item.line_total),
                        "cost_type": item.cost_type.value if hasattr(item.cost_type, "value") else str(item.cost_type),
                    }
                    for item in quotation.line_items
                ],
            },
        },
    }
