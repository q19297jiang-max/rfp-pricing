import json
from decimal import Decimal
from typing import TypedDict

from sqlalchemy.orm import Session

from ..models import SystemSetting


RESOURCE_SIZING_SETTING_KEY = "resource_sizing_assumptions"


DEFAULT_RESOURCE_SIZING_ASSUMPTIONS: dict[str, Decimal] = {
    "otc_per_card_factor": Decimal("1"),
    "mrc_per_transaction_factor": Decimal("0.5"),
}


class ResourceSizingAssumptionsResult(TypedDict):
    values: dict[str, Decimal]
    source: str


def _to_decimal(value) -> Decimal:
    return Decimal(str(value or 0))


def _decimal_json(value: Decimal) -> str:
    return format(value.normalize() if value != 0 else Decimal("0"), "f")




def get_default_resource_sizing_assumptions() -> dict[str, Decimal]:
    return {key: value for key, value in DEFAULT_RESOURCE_SIZING_ASSUMPTIONS.items()}


def get_resource_sizing_assumptions(db: Session) -> ResourceSizingAssumptionsResult:
    setting = (
        db.query(SystemSetting)
        .filter(SystemSetting.key == RESOURCE_SIZING_SETTING_KEY)
        .first()
    )

    defaults = get_default_resource_sizing_assumptions()
    if not setting:
        return {
            "values": defaults,
            "source": "default",
        }

    try:
        stored_payload = json.loads(setting.value_json)
    except Exception:
        return {
            "values": defaults,
            "source": "default",
        }

    merged = {key: value for key, value in defaults.items()}
    for key in defaults.keys():
        if key in stored_payload:
            try:
                candidate = _to_decimal(stored_payload[key])
                if candidate > 0:
                    merged[key] = candidate
            except Exception:
                continue

    return {
        "values": merged,
        "source": "configured",
    }


def update_resource_sizing_assumptions(
    db: Session,
    assumptions: dict[str, Decimal],
    updated_by: int | None = None,
) -> dict[str, Decimal]:
    sanitized = {
        key: _to_decimal(value)
        for key, value in assumptions.items()
        if key in DEFAULT_RESOURCE_SIZING_ASSUMPTIONS
    }

    for key, value in sanitized.items():
        if value <= 0:
            raise ValueError(f"{key} must be > 0")

    setting = (
        db.query(SystemSetting)
        .filter(SystemSetting.key == RESOURCE_SIZING_SETTING_KEY)
        .first()
    )
    payload = {key: _decimal_json(value) for key, value in sanitized.items()}

    if setting:
        setting.value_json = json.dumps(payload)
        setting.updated_by = updated_by
    else:
        setting = SystemSetting(
            key=RESOURCE_SIZING_SETTING_KEY,
            value_json=json.dumps(payload),
            updated_by=updated_by,
        )
        db.add(setting)

    db.commit()

    return get_resource_sizing_assumptions(db)["values"]
