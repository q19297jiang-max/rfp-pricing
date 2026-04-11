"""Margin rules API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List
from decimal import Decimal
from datetime import UTC, datetime
from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission, normalize_role
from ..models import (
    User,
    MarginRule,
    MarginRuleBinding,
    MarginRuleTargetTypeEnum,
    MarginRuleApplication,
    MarginRuleStatusEnum,
    Project,
    Quotation,
    QuotationStatusEnum,
)
from ..schemas import (
    MarginRuleCreate,
    MarginRuleUpdate,
    MarginRuleResponse,
    MarginRuleApplicationResponse,
    MarginRuleBindingCreate,
    MarginRuleBindingResponse,
)
from ..services.margin_calculator import calculate_quotation_totals

router = APIRouter()


MARGIN_RULE_TRANSITIONS = {
    MarginRuleStatusEnum.DRAFT: {MarginRuleStatusEnum.IN_REVIEW},
    MarginRuleStatusEnum.IN_REVIEW: {MarginRuleStatusEnum.RELEASED, MarginRuleStatusEnum.DRAFT},
    MarginRuleStatusEnum.RELEASED: {MarginRuleStatusEnum.ARCHIVED},
    MarginRuleStatusEnum.ARCHIVED: set(),
}


def _normalize_rule_status(value) -> MarginRuleStatusEnum:
    if isinstance(value, MarginRuleStatusEnum):
        return value

    text = str(value).strip()
    if text.startswith("MarginRuleStatusEnum."):
        text = text.split(".")[-1]

    try:
        return MarginRuleStatusEnum(text.lower())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid margin rule status: {value}",
        ) from exc


def _extract_action_margin(action: dict | None) -> Decimal:
    action = action or {}
    margin = action.get("markup_percentage", action.get("margin_percentage", 0))
    try:
        return Decimal(str(margin))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rule action must define a numeric markup_percentage or margin_percentage",
        ) from exc


def _upsert_binding(
    *,
    rule_id: int,
    target_type: MarginRuleTargetTypeEnum,
    target_id: int | None,
    binding_data: MarginRuleBindingCreate,
    created_by: int,
    db: Session,
) -> MarginRuleBinding:
    existing = (
        db.query(MarginRuleBinding)
        .filter(
            MarginRuleBinding.rule_id == rule_id,
            MarginRuleBinding.target_type == target_type,
            MarginRuleBinding.target_id == target_id,
        )
        .first()
    )

    payload = binding_data.model_dump()
    if payload.get("active_from") is None:
        payload["active_from"] = datetime.now(UTC)

    if existing:
        for field, value in payload.items():
            setattr(existing, field, value)
        existing.is_enabled = payload.get("is_enabled", True)
        return existing

    binding = MarginRuleBinding(
        rule_id=rule_id,
        target_type=target_type,
        target_id=target_id,
        created_by=created_by,
        **payload,
    )
    db.add(binding)
    return binding


def _recalculate_quotation_with_rules(quotation: Quotation, db: Session) -> None:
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

    totals = calculate_quotation_totals(
        subtotal=None,
        discount_pct=Decimal(str(quotation.discount_percentage or 0)),
        base_margin_pct=Decimal(str(quotation.margin_percentage or 0)),
        otc_amount=Decimal(str(quotation.otc_amount or 0)),
        mrc_amount=Decimal(str(quotation.mrc_amount or 0)),
        contract_duration_years=int(quotation.contract_duration_years or 5),
        context=context,
        db=db,
        project_id=int(quotation.project_id),
        quotation_id=int(quotation.id),
    )

    quotation.price_before_discount = totals["price_before_discount"]
    quotation.subtotal = totals["subtotal"]
    quotation.total_price = totals["total_price"]
    quotation.margin_percentage = totals["margin_percentage"]
    quotation.gross_margin = totals["gross_margin"]

    db.query(MarginRuleApplication).filter(MarginRuleApplication.quotation_id == quotation.id).delete()
    for applied in totals.get("applied_rules") or []:
        db.add(
            MarginRuleApplication(
                rule_id=int(applied["rule_id"]),
                project_id=int(quotation.project_id),
                quotation_id=int(quotation.id),
                applied_by=int(quotation.created_by),
                previous_margin_percentage=Decimal(str(applied["previous_margin"])),
                applied_margin_percentage=Decimal(str(applied["new_margin"])),
                projected_revenue=Decimal(str(totals["total_price"])),
                projected_cogs=Decimal(str(totals["total_price"] - totals["gross_margin"])),
                projected_profit=Decimal(str(totals["gross_margin"])),
            )
        )


def _ensure_rule_application_for_quotation(
    *,
    rule: MarginRule,
    quotation: Quotation,
    applied_by: int,
    db: Session,
) -> MarginRuleApplication:
    existing = (
        db.query(MarginRuleApplication)
        .filter(MarginRuleApplication.quotation_id == quotation.id, MarginRuleApplication.rule_id == rule.id)
        .order_by(MarginRuleApplication.applied_at.desc(), MarginRuleApplication.id.desc())
        .first()
    )
    if existing is not None:
        return existing

    previous_margin = Decimal(str(quotation.margin_percentage or 0))
    applied_margin = _extract_action_margin(rule.action)

    quotation.margin_percentage = applied_margin
    totals = calculate_quotation_totals(
        subtotal=None,
        discount_pct=Decimal(str(quotation.discount_percentage or 0)),
        base_margin_pct=applied_margin,
        otc_amount=Decimal(str(quotation.otc_amount or 0)),
        mrc_amount=Decimal(str(quotation.mrc_amount or 0)),
        contract_duration_years=int(quotation.contract_duration_years or 5),
        context={},
        db=None,
    )
    quotation.price_before_discount = totals["price_before_discount"]
    quotation.subtotal = totals["subtotal"]
    quotation.total_price = totals["total_price"]
    quotation.gross_margin = totals["gross_margin"]

    application = MarginRuleApplication(
        rule_id=int(rule.id),
        project_id=int(quotation.project_id),
        quotation_id=int(quotation.id),
        applied_by=int(applied_by),
        previous_margin_percentage=previous_margin,
        applied_margin_percentage=applied_margin,
        projected_revenue=Decimal(str(totals["total_price"])),
        projected_cogs=Decimal(str(totals["total_price"] - totals["gross_margin"])),
        projected_profit=Decimal(str(totals["gross_margin"])),
    )
    db.add(application)
    db.flush()
    return application


@router.get("/", response_model=List[MarginRuleResponse])
async def get_margin_rules(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    active_only: bool = Query(False),
    status_filter: str = Query(None),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get all margin rules."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    query = db.query(MarginRule)

    if status_filter:
        normalized_status = _normalize_rule_status(status_filter)
        query = query.filter(MarginRule.status == normalized_status)

    if active_only:
        now = datetime.now(UTC)
        query = query.filter(
            MarginRule.is_active == True,
            MarginRule.active_from <= now,
            (MarginRule.active_until.is_(None) | (MarginRule.active_until > now)),
            MarginRule.status == MarginRuleStatusEnum.RELEASED,
        )

    query = query.order_by(MarginRule.priority.desc())
    rules = query.offset(skip).limit(limit).all()
    return rules


@router.get("/bindings", response_model=List[MarginRuleBindingResponse])
async def list_margin_rule_bindings(
    rule_id: int | None = Query(None),
    target_type: str | None = Query(None),
    target_id: int | None = Query(None),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """List margin rule bindings across global/project/quotation scopes."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    query = db.query(MarginRuleBinding)
    if rule_id is not None:
        query = query.filter(MarginRuleBinding.rule_id == rule_id)
    if target_type is not None:
        try:
            normalized_target_type = MarginRuleTargetTypeEnum(str(target_type).lower())
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid target_type: {target_type}") from exc
        query = query.filter(MarginRuleBinding.target_type == normalized_target_type)
    if target_id is not None:
        query = query.filter(MarginRuleBinding.target_id == target_id)

    return query.order_by(MarginRuleBinding.id.desc()).all()


@router.post("/{rule_id}/bindings/global", response_model=MarginRuleBindingResponse, status_code=status.HTTP_201_CREATED)
async def bind_margin_rule_global(
    rule_id: int,
    binding_data: MarginRuleBindingCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Bind a released rule to global scope."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule not found")
    if _normalize_rule_status(rule.status) != MarginRuleStatusEnum.RELEASED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only released rules can be bound")

    binding = _upsert_binding(
        rule_id=rule_id,
        target_type=MarginRuleTargetTypeEnum.GLOBAL,
        target_id=None,
        binding_data=binding_data,
        created_by=current_user_id,
        db=db,
    )
    db.commit()
    db.refresh(binding)
    return binding


@router.post("/{rule_id}/bindings/projects/{project_id}", response_model=MarginRuleBindingResponse, status_code=status.HTTP_201_CREATED)
async def bind_margin_rule_project(
    rule_id: int,
    project_id: int,
    binding_data: MarginRuleBindingCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Bind a released rule to a project."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule not found")
    if _normalize_rule_status(rule.status) != MarginRuleStatusEnum.RELEASED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only released rules can be bound")

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    binding = _upsert_binding(
        rule_id=rule_id,
        target_type=MarginRuleTargetTypeEnum.PROJECT,
        target_id=project_id,
        binding_data=binding_data,
        created_by=current_user_id,
        db=db,
    )

    project_quotations = db.query(Quotation).filter(Quotation.project_id == project_id).all()
    for quotation in project_quotations:
        quotation_status = str(quotation.status.value if hasattr(quotation.status, "value") else quotation.status).lower()
        if quotation_status in {QuotationStatusEnum.DRAFT.value, QuotationStatusEnum.APPROVED.value}:
            _recalculate_quotation_with_rules(quotation, db)
            _ensure_rule_application_for_quotation(
                rule=rule,
                quotation=quotation,
                applied_by=current_user_id,
                db=db,
            )

    db.commit()
    db.refresh(binding)
    return binding


@router.post("/{rule_id}/bindings/quotations/{quotation_id}", response_model=MarginRuleBindingResponse, status_code=status.HTTP_201_CREATED)
async def bind_margin_rule_quotation(
    rule_id: int,
    quotation_id: int,
    binding_data: MarginRuleBindingCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Bind a released rule to a specific quotation."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule not found")
    if _normalize_rule_status(rule.status) != MarginRuleStatusEnum.RELEASED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only released rules can be bound")

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found")

    quotation_status = str(quotation.status.value if hasattr(quotation.status, "value") else quotation.status).lower()
    if quotation_status not in {QuotationStatusEnum.DRAFT.value, QuotationStatusEnum.APPROVED.value}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rule can only be bound to draft or approved quotations")

    binding = _upsert_binding(
        rule_id=rule_id,
        target_type=MarginRuleTargetTypeEnum.QUOTATION,
        target_id=quotation_id,
        binding_data=binding_data,
        created_by=current_user_id,
        db=db,
    )

    _recalculate_quotation_with_rules(quotation, db)
    _ensure_rule_application_for_quotation(
        rule=rule,
        quotation=quotation,
        applied_by=current_user_id,
        db=db,
    )

    db.commit()
    db.refresh(binding)
    return binding


@router.delete("/bindings/{binding_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_margin_rule_binding(
    binding_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete a margin rule binding."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.DELETE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    binding = db.query(MarginRuleBinding).filter(MarginRuleBinding.id == binding_id).first()
    if not binding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule binding not found")

    db.delete(binding)
    db.commit()


@router.post("/", response_model=MarginRuleResponse, status_code=status.HTTP_201_CREATED)
async def create_margin_rule(
    rule_data: MarginRuleCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Create a new margin rule."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    payload = rule_data.model_dump()
    payload["status"] = MarginRuleStatusEnum.DRAFT
    payload["is_active"] = False
    if payload.get("active_from") is None:
        payload["active_from"] = datetime.now(UTC)

    db_rule = MarginRule(**payload)
    db.add(db_rule)
    db.flush()
    if not db_rule.rule_code:
        db_rule.rule_code = f"MR-{db_rule.id:06d}"
    db.commit()
    db.refresh(db_rule)
    return db_rule


@router.get("/pl-summary", response_model=dict)
async def get_margin_rule_pl_summary(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get finance-oriented P/L summary from applied margin rules."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    applications = db.query(MarginRuleApplication).order_by(MarginRuleApplication.applied_at.desc()).all()
    total_revenue = sum(Decimal(str(a.projected_revenue or 0)) for a in applications)
    total_cogs = sum(Decimal(str(a.projected_cogs or 0)) for a in applications)
    total_profit = sum(Decimal(str(a.projected_profit or 0)) for a in applications)

    return {
        "application_count": len(applications),
        "total_revenue": float(total_revenue),
        "total_cogs": float(total_cogs),
        "total_profit": float(total_profit),
        "profit_margin_pct": float((total_profit / total_revenue * Decimal("100")) if total_revenue > 0 else Decimal("0")),
    }


@router.post("/{rule_id}/submit-review", response_model=MarginRuleResponse)
async def submit_margin_rule_for_review(
    rule_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Submit a draft margin rule for review."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule not found")

    current_status = _normalize_rule_status(rule.status)
    if MarginRuleStatusEnum.IN_REVIEW not in MARGIN_RULE_TRANSITIONS.get(current_status, set()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only draft rules can be submitted for review")

    rule.status = MarginRuleStatusEnum.IN_REVIEW
    rule.reviewed_by = current_user_id
    rule.reviewed_at = datetime.now(UTC)
    db.commit()
    db.refresh(rule)
    return rule


@router.post("/{rule_id}/release", response_model=MarginRuleResponse)
async def release_margin_rule(
    rule_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Release a reviewed rule so it can be applied to quotations."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.APPROVE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule not found")

    current_status = _normalize_rule_status(rule.status)
    if MarginRuleStatusEnum.RELEASED not in MARGIN_RULE_TRANSITIONS.get(current_status, set()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rule must be in review before release")

    rule.status = MarginRuleStatusEnum.RELEASED
    rule.is_active = True
    rule.released_by = current_user_id
    rule.released_at = datetime.now(UTC)
    if rule.active_from is None:
        rule.active_from = datetime.now(UTC)
    db.commit()
    db.refresh(rule)
    return rule


@router.post("/{rule_id}/archive", response_model=MarginRuleResponse)
async def archive_margin_rule(
    rule_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Archive a rule to stop future usage."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.APPROVE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule not found")

    current_status = _normalize_rule_status(rule.status)
    if MarginRuleStatusEnum.ARCHIVED not in MARGIN_RULE_TRANSITIONS.get(current_status, set()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only released rules can be archived")

    rule.status = MarginRuleStatusEnum.ARCHIVED
    rule.is_active = False
    rule.active_until = datetime.now(UTC)
    db.commit()
    db.refresh(rule)
    return rule


@router.post("/{rule_id}/apply/projects/{project_id}/quotations/{quotation_id}", response_model=MarginRuleApplicationResponse)
async def apply_margin_rule_to_quotation(
    rule_id: int,
    project_id: int,
    quotation_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Apply a released margin rule to a specific quotation and produce P/L impact."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Margin rule not found")
    if _normalize_rule_status(rule.status) != MarginRuleStatusEnum.RELEASED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only released rules can be applied")

    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found")
    if int(quotation.project_id) != int(project_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quotation does not belong to the specified project",
        )

    quotation_status = str(quotation.status.value if hasattr(quotation.status, "value") else quotation.status).lower()
    if quotation_status not in {QuotationStatusEnum.DRAFT.value, QuotationStatusEnum.APPROVED.value}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rule can only be applied to draft or approved quotations")

    binding_data = MarginRuleBindingCreate(priority_override=rule.priority, is_enabled=True)
    _upsert_binding(
        rule_id=rule.id,
        target_type=MarginRuleTargetTypeEnum.QUOTATION,
        target_id=quotation.id,
        binding_data=binding_data,
        created_by=current_user_id,
        db=db,
    )

    _recalculate_quotation_with_rules(quotation, db)

    db.commit()

    application = (
        db.query(MarginRuleApplication)
        .filter(MarginRuleApplication.quotation_id == quotation.id, MarginRuleApplication.rule_id == rule.id)
        .order_by(MarginRuleApplication.applied_at.desc(), MarginRuleApplication.id.desc())
        .first()
    )
    if application is None:
        previous_margin = Decimal(str(quotation.margin_percentage or 0))
        applied_margin = _extract_action_margin(rule.action)

        quotation.margin_percentage = applied_margin
        totals = calculate_quotation_totals(
            subtotal=None,
            discount_pct=Decimal(str(quotation.discount_percentage or 0)),
            base_margin_pct=applied_margin,
            otc_amount=Decimal(str(quotation.otc_amount or 0)),
            mrc_amount=Decimal(str(quotation.mrc_amount or 0)),
            contract_duration_years=int(quotation.contract_duration_years or 5),
            context={},
            db=None,
        )
        quotation.price_before_discount = totals["price_before_discount"]
        quotation.subtotal = totals["subtotal"]
        quotation.total_price = totals["total_price"]
        quotation.gross_margin = totals["gross_margin"]

        application = MarginRuleApplication(
            rule_id=int(rule.id),
            project_id=int(project_id),
            quotation_id=int(quotation.id),
            applied_by=int(current_user_id),
            previous_margin_percentage=previous_margin,
            applied_margin_percentage=applied_margin,
            projected_revenue=Decimal(str(totals["total_price"])),
            projected_cogs=Decimal(str(totals["total_price"] - totals["gross_margin"])),
            projected_profit=Decimal(str(totals["gross_margin"])),
        )
        db.add(application)
        db.commit()
        db.refresh(application)
        return application
    db.refresh(application)
    return application


@router.get("/{rule_id}", response_model=MarginRuleResponse)
async def get_margin_rule(
    rule_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get margin rule by ID."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Margin rule not found",
        )
    return rule


@router.put("/{rule_id}", response_model=MarginRuleResponse)
async def update_margin_rule(
    rule_id: int,
    rule_data: MarginRuleUpdate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Update margin rule."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Margin rule not found",
        )

    if _normalize_rule_status(rule.status) == MarginRuleStatusEnum.RELEASED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Released rules cannot be edited. Archive and create a new version.",
        )

    update_data = rule_data.model_dump(exclude_unset=True)
    update_data.pop("status", None)
    for field, value in update_data.items():
        setattr(rule, field, value)

    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_margin_rule(
    rule_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete margin rule."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.DELETE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Margin rule not found",
        )

    db.delete(rule)
    db.commit()


@router.post("/test", response_model=dict)
async def test_margin_rule(
    rule_id: int,
    test_data: dict,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Test a margin rule against sample data."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    rule = db.query(MarginRule).filter(MarginRule.id == rule_id).first()
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Margin rule not found",
        )

    matches = True
    if rule.conditions:
        for key, expected_value in rule.conditions.items():
            actual_value = test_data.get(key)
            if actual_value != expected_value:
                matches = False
                break

    return {
        "rule_id": rule.id,
        "rule_name": rule.rule_name,
        "conditions_match": matches,
        "action": rule.action if matches else None,
    }
