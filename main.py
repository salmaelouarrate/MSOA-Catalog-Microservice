
import os
import psycopg
from psycopg.rows import dict_row

from fastapi import FastAPI, HTTPException, Depends
from jwt_guard import require_role, require_supplier_scope
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from events import publish_catalog_event


# Write Model database
POSTGRES_DSN = os.getenv(
    "DATABASE_URL",
    "host=localhost port=5433 dbname=catalog_db "
    "user=catalog_user password=CatalogLab8_2026"
)

# Read Model database (CQRS)
READ_MODEL_DSN = os.getenv(
    "READ_MODEL_DATABASE_URL",
    "host=localhost port=5433 dbname=catalog_read_db "
    "user=catalog_user password=CatalogLab8_2026"
)


app = FastAPI(
    title="Catalog Microservice",
    description="REST API for e-commerce products with Saga and CQRS event support",
    version="2.2.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://127.0.0.1:5175",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)


# =========================
# PRODUCT MODELS
# =========================

class Product(BaseModel):
    id: int
    name: str
    category: str
    price: float
    image: str
    description: str


class Price(BaseModel):
    amount: float
    currency: str


class ProductV2(BaseModel):
    id: int
    name: str
    category: str
    price: Price
    image: str
    description: str


# =========================
# WRITE MODELS
# =========================

class ProductCreate(BaseModel):
    name: str
    category: str
    price: float = Field(ge=0)
    image: str = ""
    description: str = ""
    currency: str = "MAD"


class ProductUpdate(BaseModel):
    name: str
    category: str
    price: float = Field(ge=0)
    image: str = ""
    description: str = ""
    currency: str = "MAD"


# =========================
# SAGA MODEL
# =========================

class SagaProductValidation(BaseModel):
    expected_price: float
    expected_currency: str = "MAD"


# =========================
# DATABASE CONNECTIONS
# =========================

def get_connection():
    return psycopg.connect(
        POSTGRES_DSN,
        row_factory=dict_row
    )


def get_read_connection():
    return psycopg.connect(
        READ_MODEL_DSN,
        row_factory=dict_row
    )


# =========================
# KAFKA EVENT PUBLISHING
# =========================

def publish_event(event_type: str, product: dict):
    try:
        return publish_catalog_event(
            event_type=event_type,
            product_id=product["id"],
            product=product
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Database operation succeeded but Kafka "
                f"event publication failed: {str(exc)}"
            )
        )


# =========================
# CREATE PRODUCT
# =========================

@app.post(
    "/products",
    status_code=201
)
def create_product(
    request: ProductCreate,
    claims: dict = Depends(require_supplier_scope("catalog:products:create"))
):
    connection = get_connection()

    try:
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO products
                    (name, category, price, image, description, currency, supplier_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id, name, category, price,
                              image, description, currency, supplier_id
                    """,
                    (
                        request.name,
                        request.category,
                        request.price,
                        request.image,
                        request.description,
                        request.currency,
                        claims.get("supplier_id")
                    )
                )
                product = cursor.fetchone()
    finally:
        connection.close()

    event_info = publish_event("PRODUCT_CREATED", product)

    return {
        "message": "Product created successfully",
        "product": product,
        "event": event_info
    }


# =========================
# READ ALL PRODUCTS
# =========================

@app.get("/products", response_model=list[Product])
def get_products():
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, name, category, price, image, description
                FROM products
                ORDER BY id
                """
            )
            return cursor.fetchall()
    finally:
        connection.close()


# =========================
# READ ONE PRODUCT
# =========================

@app.get("/products/{product_id}", response_model=Product)
def get_product_by_id(product_id: int):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, name, category, price, image, description
                FROM products
                WHERE id = %s
                """,
                (product_id,)
            )
            product = cursor.fetchone()

            if product is None:
                raise HTTPException(
                    status_code=404,
                    detail="Product not found"
                )

            return product
    finally:
        connection.close()


# =========================
# UPDATE PRODUCT
# =========================

@app.put("/products/{product_id}")
def update_product(
    product_id: int,
    request: ProductUpdate,
    claims: dict = Depends(require_supplier_scope("catalog:products:update"))
):
    connection = get_connection()

    try:
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE products
                    SET name = %s,
                        category = %s,
                        price = %s,
                        image = %s,
                        description = %s,
                        currency = %s
                    WHERE id = %s
                      AND (%s = 'ADMIN' OR supplier_id = %s)
                    RETURNING id, name, category, price,
                              image, description, currency, supplier_id
                    """,
                    (
                        request.name,
                        request.category,
                        request.price,
                        request.image,
                        request.description,
                        request.currency,
                        product_id,
                        claims.get("role"),
                        claims.get("supplier_id")
                    )
                )
                product = cursor.fetchone()

                if product is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Product not found or not owned by this supplier"
                    )
    finally:
        connection.close()

    event_info = publish_event("PRODUCT_UPDATED", product)

    return {
        "message": "Product updated successfully",
        "product": product,
        "event": event_info
    }


# =========================
# DELETE PRODUCT
# =========================

@app.delete(
    "/products/{product_id}",
    dependencies=[Depends(require_role("ADMIN"))]
)
def delete_product(product_id: int):
    connection = get_connection()

    try:
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    DELETE FROM products
                    WHERE id = %s
                    RETURNING id, name, category, price,
                              image, description, currency
                    """,
                    (product_id,)
                )
                product = cursor.fetchone()

                if product is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Product not found"
                    )
    finally:
        connection.close()

    event_info = publish_event("PRODUCT_DELETED", product)

    return {
        "message": "Product deleted successfully",
        "product_id": product_id,
        "event": event_info
    }


# =========================
# API VERSIONING
# =========================

def to_v2(product: dict) -> dict:
    result = dict(product)
    amount = result.pop("price")
    currency = result.pop("currency", "MAD")

    result["price"] = {
        "amount": amount,
        "currency": currency
    }

    return result


# Legacy API v1

@app.get("/api/v1/products", response_model=list[Product])
def get_products_v1():
    return get_products()


@app.get("/api/v1/products/{product_id}", response_model=Product)
def get_product_v1(product_id: int):
    return get_product_by_id(product_id)


# Currency-aware API v2

@app.get("/api/v2/products", response_model=list[ProductV2])
def get_products_v2():
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, name, category, price,
                       currency, image, description
                FROM products
                ORDER BY id
                """
            )

            rows = cursor.fetchall()
            return [to_v2(row) for row in rows]
    finally:
        connection.close()


@app.get("/api/v2/products/{product_id}", response_model=ProductV2)
def get_product_v2(product_id: int):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, name, category, price,
                       currency, image, description
                FROM products
                WHERE id = %s
                """,
                (product_id,)
            )

            product = cursor.fetchone()

            if product is None:
                raise HTTPException(
                    status_code=404,
                    detail="Product not found"
                )

            return to_v2(product)
    finally:
        connection.close()


# =========================
# SAGA PARTICIPANT
# =========================

@app.post("/api/saga/products/{product_id}/validate")
def validate_product_for_saga(
    product_id: int,
    request: SagaProductValidation
):
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, name, price, currency
                FROM products
                WHERE id = %s
                """,
                (product_id,)
            )

            product = cursor.fetchone()

            if product is None:
                raise HTTPException(
                    status_code=404,
                    detail="Product not found"
                )

            if (
                product["price"] != request.expected_price
                or product["currency"].upper()
                != request.expected_currency.upper()
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Product price or currency mismatch"
                )

            return {
                "validated": True,
                "product_id": product["id"],
                "product_name": product["name"],
                "price": product["price"],
                "currency": product["currency"],
                "message": "Product validated successfully for Saga"
            }
    finally:
        connection.close()


# =========================
# CQRS - CATALOG DASHBOARD
# Read only from Read Model DB
# =========================

@app.get(
    "/api/dashboard/catalog",
    dependencies=[Depends(require_role("ADMIN"))]
)
def get_catalog_dashboard():
    connection = get_read_connection()

    try:
        with connection.cursor() as cursor:

            # Global statistics
            cursor.execute(
                """
                SELECT
                    COUNT(*) AS total_products,
                    COALESCE(
                        ROUND(AVG(price)::numeric, 2), 0
                    ) AS average_price,
                    COALESCE(SUM(price), 0) AS total_catalog_value
                FROM product_read_model
                """
            )

            summary = cursor.fetchone()

            # Statistics by category
            cursor.execute(
                """
                SELECT
                    category,
                    COUNT(*) AS product_count,
                    COALESCE(
                        ROUND(AVG(price)::numeric, 2), 0
                    ) AS average_price
                FROM product_read_model
                GROUP BY category
                ORDER BY category
                """
            )

            categories = cursor.fetchall()

            return {
                "total_products": summary["total_products"],
                "average_price": float(summary["average_price"]),
                "total_catalog_value": float(
                    summary["total_catalog_value"]
                ),
                "products_by_category": [
                    {
                        "category": item["category"],
                        "product_count": item["product_count"],
                        "average_price": float(item["average_price"])
                    }
                    for item in categories
                ]
            }

    finally:
        connection.close()


