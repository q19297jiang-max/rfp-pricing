from decimal import Decimal, ROUND_HALF_UP
from typing import TypedDict

from sqlalchemy.orm import Session

from ..models import Project
from .resource_sizing import get_resource_sizing_assumptions


class BaselineResult(TypedDict):
    otc_amount: Decimal
    mrc_amount: Decimal
    sample_size: int
    source: str


def _to_decimal(value) -> Decimal:
    return Decimal(str(value or 0))


def _resolve_horizon_years(contract_duration_years: int) -> int:
    return 10 if int(contract_duration_years or 0) >= 10 else 5


def _resolve_project_forecast(project: Project, horizon_years: int) -> tuple[Decimal, Decimal]:
    if horizon_years >= 10:
        cards = _to_decimal(project.card_volume_forecast_10y)
        transactions = _to_decimal(project.transaction_volume_forecast_10y)
    else:
        cards = _to_decimal(project.card_volume_forecast_5y)
        transactions = _to_decimal(project.transaction_volume_forecast_5y)

    return cards, transactions


def estimate_baseline_for_project(
    project: Project,
    db: Session,
    contract_duration_years: int = 5,
    otc_factor: Decimal = None,
    mrc_factor: Decimal = None,
) -> BaselineResult:
    """Calculate baseline OTC and MRC from project volumes and factors.
    
    Args:
        project: Project with card_volume_forecast_5y/10y and transaction_volume_forecast_5y/10y
        db: Database session (kept for backward compatibility, not used if factors provided)
        contract_duration_years: Contract duration in years
        otc_factor: OTC multiplier factor (defaults to 1.0 if not provided)
        mrc_factor: MRC multiplier factor (defaults to 1.0 if not provided)
    
    Returns:
        Dict with otc_amount, mrc_amount, sample_size, and source
    """
    horizon_years = _resolve_horizon_years(contract_duration_years)
    cards, transactions = _resolve_project_forecast(project, horizon_years)

    # Use provided factors, or fall back to global defaults
    if otc_factor is None:
        assumptions = get_resource_sizing_assumptions(db)["values"]
        otc_factor = _to_decimal(assumptions.get("otc_per_card_factor", Decimal("1")))
    if mrc_factor is None:
        assumptions = get_resource_sizing_assumptions(db)["values"]
        mrc_factor = _to_decimal(assumptions.get("mrc_per_transaction_factor", Decimal("1")))
    
    otc_per_card_factor = _to_decimal(otc_factor)
    mrc_per_transaction_factor = _to_decimal(mrc_factor)

    # OTC: One-time fee based on card volume
    otc_amount = (cards * otc_per_card_factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    # MRC (Monthly Recurring Cost): Annual amount / 12
    # Annual amount = (transactions / horizon_years) × factor
    # MRC = (transactions / horizon_years × factor) / 12
    annual_recurring = (transactions / Decimal(str(horizon_years))) * mrc_per_transaction_factor
    mrc_amount = (annual_recurring / Decimal("12")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    return {
        "otc_amount": otc_amount,
        "mrc_amount": mrc_amount,
        "sample_size": 2,
        "source": f"forecast_factor_{horizon_years}y",
    }
