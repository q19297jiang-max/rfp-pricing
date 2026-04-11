"""Pricing catalog API endpoints."""
import csv
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import Session
from typing import List
from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission
from ..models import User, PricingCategory, PricingItem, CostTypeEnum
from ..schemas import (
    PricingCategoryCreate,
    PricingCategoryResponse,
    PricingItemCreate,
    PricingItemUpdate,
    PricingItemResponse,
)

router = APIRouter()


ALLOWED_COST_TYPES = {"hardware", "software", "cloud", "man_day"}


def _normalize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {(str(key).strip().lower() if key is not None else ""): value for key, value in row.items()}


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return True
    return str(value).strip().lower() not in {"false", "0", "no", "n"}


def _to_decimal(value: Any) -> Decimal:
    if value is None or str(value).strip() == "":
        raise ValueError("Price is required")
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Invalid price value")


def _parse_csv_rows(file_content: bytes) -> List[Dict[str, Any]]:
    decoded = file_content.decode("utf-8-sig")
    reader = csv.DictReader(StringIO(decoded))
    return [_normalize_row(row) for row in reader if row]


def _parse_xlsx_rows(file_content: bytes) -> List[Dict[str, Any]]:
    workbook = load_workbook(filename=BytesIO(file_content), data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return []

    headers = [str(cell).strip().lower() if cell is not None else "" for cell in rows[0]]
    data_rows: List[Dict[str, Any]] = []
    for row in rows[1:]:
        if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        row_data = {headers[index]: row[index] if index < len(row) else None for index in range(len(headers))}
        data_rows.append(_normalize_row(row_data))
    return data_rows


def _get_assignable_category(category_id: int, db: Session) -> PricingCategory:
    category = db.query(PricingCategory).filter(PricingCategory.id == category_id).first()
    if not category:
        raise ValueError(f"Category id {category_id} not found")

    has_children = (
        db.query(PricingCategory.id)
        .filter(PricingCategory.parent_id == category.id)
        .first()
        is not None
    )
    if has_children:
        raise ValueError(f"Category id {category_id} is not a leaf category")

    return category


def _resolve_category_id(row: Dict[str, Any], db: Session) -> int:
    category_id = row.get("category_id")
    if category_id not in (None, ""):
        try:
            parsed_id = int(str(category_id).strip())
        except ValueError:
            raise ValueError("Invalid category_id")

        _get_assignable_category(parsed_id, db)
        return parsed_id

    category_name = str(row.get("category", "") or row.get("category_name", "")).strip()
    if category_name:
        category = db.query(PricingCategory).filter(PricingCategory.name == category_name).first()
        if not category:
            raise ValueError(f"Category '{category_name}' not found")
        _get_assignable_category(category.id, db)
        return category.id

    raise ValueError("category_id or category is required")


def _build_item_from_row(row: Dict[str, Any], db: Session) -> PricingItem:
    name = str(row.get("name", "")).strip()
    if not name:
        raise ValueError("name is required")

    cost_type = str(row.get("cost_type", "hardware")).strip().lower() or "hardware"
    if cost_type not in ALLOWED_COST_TYPES:
        raise ValueError("cost_type must be hardware, software, cloud, or man_day")

    category_id = _resolve_category_id(row, db)
    price = _to_decimal(row.get("price"))
    if price < 0:
        raise ValueError("price must be >= 0")

    sku = str(row.get("sku", "")).strip() or None
    if not sku:
        prefix = {
            "hardware": "HW",
            "software": "SW",
            "cloud": "CL",
            "man_day": "MD",
        }.get(cost_type, "IT")
        sku = f"{prefix}-{name[:20].replace(' ', '-').upper()}"

    return PricingItem(
        category_id=category_id,
        sku=sku,
        name=name,
        description=str(row.get("description", "") or "") or None,
        vendor=str(row.get("vendor", "") or "") or None,
        price=price,
        currency=str(row.get("currency", "USD") or "USD").strip().upper(),
        region=str(row.get("region", "") or "") or None,
        cost_type=CostTypeEnum(cost_type),
        unit=str(row.get("unit", "each") or "each").strip(),
        is_active=_to_bool(row.get("is_active")),
    )


def _category_to_response_payload(category: PricingCategory) -> Dict[str, Any]:
    return {
        "id": category.id,
        "name": category.name,
        "description": category.description,
        "parent_id": category.parent_id,
        "level": category.level,
        "created_at": category.created_at,
        "updated_at": category.updated_at,
        "children": [],
        "pricing_items": [],
    }


def _validate_parent_assignment(
    db: Session,
    *,
    category_id: Optional[int],
    parent_id: Optional[int],
) -> Optional[PricingCategory]:
    if parent_id is None:
        return None

    if category_id is not None and parent_id == category_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Category cannot be its own parent",
        )

    parent = db.query(PricingCategory).filter(PricingCategory.id == parent_id).first()
    if not parent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent category not found",
        )

    # Prevent cycles: parent cannot be a descendant of current category.
    if category_id is not None:
        visited: set[int] = set()
        current_id = parent_id
        while current_id is not None:
            if current_id in visited:
                break
            visited.add(current_id)
            if current_id == category_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid parent category: would create a cycle",
                )

            next_parent = (
                db.query(PricingCategory.parent_id)
                .filter(PricingCategory.id == current_id)
                .scalar()
            )
            current_id = next_parent

    return parent


# --- Pricing Categories ---

@router.get("/categories", response_model=List[PricingCategoryResponse])
async def get_categories(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    parent_id: int = Query(None),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get all pricing categories."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    query = db.query(PricingCategory)
    if parent_id is not None:
        query = query.filter(PricingCategory.parent_id == parent_id)
    categories = query.offset(skip).limit(limit).all()
    return [_category_to_response_payload(category) for category in categories]


@router.post("/categories", response_model=PricingCategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    category_data: PricingCategoryCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Create a new pricing category."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    parent = _validate_parent_assignment(
        db,
        category_id=None,
        parent_id=category_data.parent_id,
    )
    if parent is not None:
        category_data.level = parent.level + 1

    db_category = PricingCategory(**category_data.model_dump())
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    return _category_to_response_payload(db_category)


@router.get("/categories/{category_id}", response_model=PricingCategoryResponse)
async def get_category(
    category_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get pricing category by ID."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    category = db.query(PricingCategory).filter(PricingCategory.id == category_id).first()
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )
    return _category_to_response_payload(category)


@router.put("/categories/{category_id}", response_model=PricingCategoryResponse)
async def update_category(
    category_id: int,
    category_data: PricingCategoryCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Update pricing category."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    category = db.query(PricingCategory).filter(PricingCategory.id == category_id).first()
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    parent = _validate_parent_assignment(
        db,
        category_id=category.id,
        parent_id=category_data.parent_id,
    )
    update_data = category_data.model_dump(exclude_unset=True)
    if parent is not None:
        update_data["level"] = parent.level + 1
    elif update_data.get("parent_id") is None:
        update_data["level"] = 0

    for field, value in update_data.items():
        setattr(category, field, value)

    db.commit()
    db.refresh(category)
    return _category_to_response_payload(category)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete pricing category."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.DELETE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    category = db.query(PricingCategory).filter(PricingCategory.id == category_id).first()
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    has_children = (
        db.query(PricingCategory.id)
        .filter(PricingCategory.parent_id == category.id)
        .first()
        is not None
    )
    if has_children:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete category with child categories",
        )

    has_items = (
        db.query(PricingItem.id)
        .filter(PricingItem.category_id == category.id)
        .first()
        is not None
    )
    if has_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete category with SKU items",
        )

    db.delete(category)
    db.commit()


# --- Pricing Items ---

@router.get("/items", response_model=List[PricingItemResponse])
async def get_pricing_items(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    category_id: int = Query(None),
    cost_type: str = Query(None),
    active_only: bool = Query(True),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get all pricing items."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    query = db.query(PricingItem)
    if category_id:
        query = query.filter(PricingItem.category_id == category_id)
    if cost_type:
        query = query.filter(PricingItem.cost_type == cost_type)
    if active_only:
        query = query.filter(PricingItem.is_active == True)

    items = query.offset(skip).limit(limit).all()
    return items


@router.post("/items", response_model=PricingItemResponse, status_code=status.HTTP_201_CREATED)
async def create_pricing_item(
    item_data: PricingItemCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Create a new pricing item."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    try:
        _get_assignable_category(item_data.category_id, db)
    except ValueError as error:
        error_message = str(error)
        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
                if "not found" in error_message
                else status.HTTP_400_BAD_REQUEST
            ),
            detail=error_message,
        )

    if not item_data.sku:
        from ..models import CostTypeEnum
        prefix = {
            CostTypeEnum.HARDWARE: "HW",
            CostTypeEnum.SOFTWARE: "SW",
            CostTypeEnum.CLOUD: "CL",
            CostTypeEnum.MAN_DAY: "MD",
        }.get(item_data.cost_type, "IT")
        item_data.sku = f"{prefix}-{item_data.name[:20].replace(' ', '-').upper()}"

    db_item = PricingItem(**item_data.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


@router.get("/items/{item_id}", response_model=PricingItemResponse)
async def get_pricing_item(
    item_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get pricing item by ID."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    item = db.query(PricingItem).filter(PricingItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pricing item not found",
        )
    return item


@router.put("/items/{item_id}", response_model=PricingItemResponse)
async def update_pricing_item(
    item_id: int,
    item_data: PricingItemUpdate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Update pricing item."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    item = db.query(PricingItem).filter(PricingItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pricing item not found",
        )

    update_data = item_data.model_dump(exclude_unset=True)
    if "category_id" in update_data:
        try:
            _get_assignable_category(update_data["category_id"], db)
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(error),
            )

    for field, value in update_data.items():
        setattr(item, field, value)

    db.commit()
    db.refresh(item)
    return item


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pricing_item(
    item_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete pricing item."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.DELETE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    item = db.query(PricingItem).filter(PricingItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pricing item not found",
        )

    db.delete(item)
    db.commit()


@router.post("/items/bulk", response_model=List[PricingItemResponse], status_code=status.HTTP_201_CREATED)
async def bulk_create_pricing_items(
    items: List[PricingItemCreate],
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Bulk create pricing items from spreadsheet import."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    created_items = []
    for item_data in items:
        try:
            _get_assignable_category(item_data.category_id, db)
        except ValueError:
            continue

        if not item_data.sku:
            from ..models import CostTypeEnum
            prefix = {
                CostTypeEnum.HARDWARE: "HW",
                CostTypeEnum.SOFTWARE: "SW",
                CostTypeEnum.CLOUD: "CL",
                CostTypeEnum.MAN_DAY: "MD",
            }.get(item_data.cost_type, "IT")
            item_data.sku = f"{prefix}-{item_data.name[:20].replace(' ', '-').upper()}"

        db_item = PricingItem(**item_data.model_dump())
        db.add(db_item)
        created_items.append(db_item)

    db.commit()
    for item in created_items:
        db.refresh(item)

    return created_items


@router.post("/items/import")
async def import_pricing_items(
    file: UploadFile = File(...),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Import pricing items from CSV or XLSX file."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    filename = (file.filename or "").lower()
    if not (filename.endswith(".csv") or filename.endswith(".xlsx")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv and .xlsx files are supported",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    try:
        rows = _parse_csv_rows(content) if filename.endswith(".csv") else _parse_xlsx_rows(content)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse file: {error}",
        )

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No data rows found in file",
        )

    created_count = 0
    skipped_count = 0
    errors: List[Dict[str, Any]] = []

    for index, row in enumerate(rows, start=2):
        try:
            with db.begin_nested():
                db_item = _build_item_from_row(row, db)
                db.add(db_item)
                db.flush()
            created_count += 1
        except Exception as error:
            skipped_count += 1
            errors.append({"row": index, "error": str(error)})

    db.commit()

    return {
        "created": created_count,
        "skipped": skipped_count,
        "errors": errors,
    }


@router.get("/export/items")
async def export_pricing_items(
    category_id: Optional[int] = Query(None),
    cost_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    active_only: bool = Query(True),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Export pricing items to an XLSX file."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.EXPORT):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    query = db.query(PricingItem)
    if category_id:
        query = query.filter(PricingItem.category_id == category_id)
    if cost_type:
        query = query.filter(PricingItem.cost_type == cost_type)
    if active_only:
        query = query.filter(PricingItem.is_active == True)

    items = query.all()
    if search:
        lowered = search.lower()
        items = [
            item for item in items
            if lowered in (item.name or "").lower() or lowered in (item.sku or "").lower()
        ]

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Pricing Items"
    worksheet.append([
        "category_id",
        "sku",
        "name",
        "description",
        "vendor",
        "price",
        "currency",
        "region",
        "cost_type",
        "unit",
        "is_active",
    ])

    for item in items:
        worksheet.append([
            item.category_id,
            item.sku,
            item.name,
            item.description,
            item.vendor,
            float(item.price),
            item.currency,
            item.region,
            item.cost_type.value if hasattr(item.cost_type, "value") else str(item.cost_type),
            item.unit,
            item.is_active,
        ])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="pricing-items.xlsx"'},
    )
