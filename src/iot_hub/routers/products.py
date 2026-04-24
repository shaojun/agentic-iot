import json

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.orm import Session

from ..auth import require_superadmin, get_current_active_user
from ..database import get_db
from ..models import Product, ProductAPI, User
from ..schemas import (
    ProductCreate,
    ProductUpdate,
    ProductRead,
    ProductReadBrief,
    ProductAPICreate,
    ProductAPIUpdate,
    ProductAPIRead,
)

router = APIRouter(prefix="/products", tags=["products"])


# ─── Product CRUD ────────────────────────────────────────────────────────────

@router.get("", response_model=list[ProductReadBrief])
def list_products(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    products = db.query(Product).all()
    return [
        ProductReadBrief(
            id=p.id,
            name=p.name,
            description=p.description,
            tags=p.tags_list,
            created_at=p.created_at,
        )
        for p in products
    ]


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    if db.query(Product).filter(Product.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Product name already exists.")
    product = Product(
        name=payload.name,
        description=payload.description,
        tags=json.dumps(payload.tags),
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return _product_to_read(product)


@router.get("/{product_id}", response_model=ProductRead)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    product = _get_product_or_404(db, product_id)
    _check_product_access(current_user, product)
    return _product_to_read(product)


@router.put("/{product_id}", response_model=ProductRead)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    product = _get_product_or_404(db, product_id)
    if payload.name is not None:
        product.name = payload.name
    if payload.description is not None:
        product.description = payload.description
    if payload.tags is not None:
        product.tags = json.dumps(payload.tags)
    db.commit()
    db.refresh(product)
    return _product_to_read(product)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    product = _get_product_or_404(db, product_id)
    db.delete(product)
    db.commit()


# ─── Product API definition CRUD ─────────────────────────────────────────────

@router.get("/{product_id}/apis", response_model=list[ProductAPIRead])
def list_product_apis(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    product = _get_product_or_404(db, product_id)
    _check_product_access(current_user, product)
    return [_api_to_read(a) for a in product.apis]


@router.post(
    "/{product_id}/apis",
    response_model=ProductAPIRead,
    status_code=status.HTTP_201_CREATED,
)
def create_product_api(
    product_id: int,
    payload: ProductAPICreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    _get_product_or_404(db, product_id)
    api = ProductAPI(
        product_id=product_id,
        name=payload.name,
        api_type=payload.api_type,
        description=payload.description,
        parameters_schema=json.dumps(payload.parameters_schema),
        response_schema=json.dumps(payload.response_schema),
        is_active=payload.is_active,
    )
    db.add(api)
    db.commit()
    db.refresh(api)
    return _api_to_read(api)


@router.post("/{product_id}/apis/upload", response_model=list[ProductAPIRead])
async def upload_product_apis(
    product_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    """Upload a JSON file containing a list of API definitions to bulk create/update."""
    _get_product_or_404(db, product_id)
    raw = await file.read()
    try:
        definitions: list[dict] = json.loads(raw)
        if not isinstance(definitions, list):
            raise ValueError("Expected a JSON array.")
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc}") from exc

    results = []
    for defn in definitions:
        existing = (
            db.query(ProductAPI)
            .filter(ProductAPI.product_id == product_id, ProductAPI.name == defn.get("name"))
            .first()
        )
        if existing:
            existing.api_type = defn.get("api_type", existing.api_type)
            existing.description = defn.get("description", existing.description)
            existing.parameters_schema = json.dumps(defn.get("parameters_schema", {}))
            existing.response_schema = json.dumps(defn.get("response_schema", {}))
            db.flush()
            results.append(_api_to_read(existing))
        else:
            api = ProductAPI(
                product_id=product_id,
                name=defn["name"],
                api_type=defn.get("api_type", "rpc"),
                description=defn.get("description"),
                parameters_schema=json.dumps(defn.get("parameters_schema", {})),
                response_schema=json.dumps(defn.get("response_schema", {})),
                is_active=defn.get("is_active", True),
            )
            db.add(api)
            db.flush()
            results.append(_api_to_read(api))
    db.commit()
    return results


@router.put("/{product_id}/apis/{api_id}", response_model=ProductAPIRead)
def update_product_api(
    product_id: int,
    api_id: int,
    payload: ProductAPIUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    api = _get_api_or_404(db, product_id, api_id)
    if payload.name is not None:
        api.name = payload.name
    if payload.api_type is not None:
        api.api_type = payload.api_type
    if payload.description is not None:
        api.description = payload.description
    if payload.parameters_schema is not None:
        api.parameters_schema = json.dumps(payload.parameters_schema)
    if payload.response_schema is not None:
        api.response_schema = json.dumps(payload.response_schema)
    if payload.is_active is not None:
        api.is_active = payload.is_active
    db.commit()
    db.refresh(api)
    return _api_to_read(api)


@router.delete("/{product_id}/apis/{api_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product_api(
    product_id: int,
    api_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    api = _get_api_or_404(db, product_id, api_id)
    db.delete(api)
    db.commit()


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _get_product_or_404(db: Session, product_id: int) -> Product:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    return product


def _get_api_or_404(db: Session, product_id: int, api_id: int) -> ProductAPI:
    api = (
        db.query(ProductAPI)
        .filter(ProductAPI.id == api_id, ProductAPI.product_id == product_id)
        .first()
    )
    if not api:
        raise HTTPException(status_code=404, detail="API definition not found.")
    return api


def _check_product_access(user: User, product: Product) -> None:
    """Non-superadmin users can only see products whose tags overlap their allowed_tags."""
    if user.is_superadmin:
        return
    allowed = set(user.allowed_tags_list)
    if not allowed:
        # No tags set → no access to anything
        raise HTTPException(status_code=403, detail="No tag-based access configured for this user.")
    product_tags = set(product.tags_list)
    if not allowed.intersection(product_tags):
        raise HTTPException(status_code=403, detail="Access to this product is not permitted.")


def _api_to_read(api: ProductAPI) -> ProductAPIRead:
    return ProductAPIRead(
        id=api.id,
        product_id=api.product_id,
        name=api.name,
        api_type=api.api_type,
        description=api.description,
        parameters_schema=api.parameters_schema_dict,
        response_schema=api.response_schema_dict,
        is_active=api.is_active,
        created_at=api.created_at,
        updated_at=api.updated_at,
    )


def _product_to_read(product: Product) -> ProductRead:
    return ProductRead(
        id=product.id,
        name=product.name,
        description=product.description,
        tags=product.tags_list,
        created_at=product.created_at,
        updated_at=product.updated_at,
        apis=[_api_to_read(a) for a in product.apis],
    )
