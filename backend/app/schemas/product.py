from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.schemas.category import CategoryResponse


class ProductBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=200, description="Product title or hardware model")
    slug: Optional[str] = Field(None, max_length=220, description="URL slug (auto-generated from name if omitted)")
    description: str = Field(
        default="Official hardware specifications and details.",
        description="Detailed product description and specifications"
    )
    price: Decimal = Field(..., gt=0, description="Product price in USD (must be > 0)")
    original_price: Optional[Decimal] = Field(None, gt=0, description="Manufacturer MSRP or strike-through price")
    brand: Optional[str] = Field(None, max_length=100, description="Brand or manufacturer name")
    badge: Optional[str] = Field(None, max_length=50, description="Marketing badge (e.g. 'HOT', 'NEW', 'SALE')")
    stock: int = Field(0, ge=0, description="Available inventory count (must be >= 0)")
    image_url: Optional[str] = Field(None, max_length=500, description="Primary product image URL")
    category_id: int = Field(..., gt=0, description="Foreign key reference to Category ID")
    subcategory: Optional[str] = Field(None, max_length=100, description="Granular subcategory (e.g. Pants & Trousers, T-Shirts, Shirts, Jackets)")
    is_active: bool = Field(True, description="Whether product is active and purchasable")
    is_featured: bool = Field(False, description="Whether to feature product on homepage")
    rating: Decimal = Field(Decimal("4.50"), ge=0, le=5, description="Customer review rating (0.0 to 5.0)")
    reviews_count: int = Field(0, ge=0, description="Total verified customer reviews count")
    merchant_id: Optional[int] = Field(None, description="Seller / Merchant user ID")
    store_name: Optional[str] = Field(None, max_length=200, description="Storefront brand name")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Product name cannot be empty or whitespace.")
        return v

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Optional[str]) -> str:
        if v is None or not str(v).strip():
            return "Official hardware specifications and details."
        return str(v).strip()

    @field_validator("stock")
    @classmethod
    def validate_stock(cls, v: int) -> int:
        if v < 0:
            raise ValueError("Invalid stock quantity: stock cannot be negative.")
        return v


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    slug: Optional[str] = Field(None, max_length=220)
    description: Optional[str] = None
    price: Optional[Decimal] = Field(None, gt=0)
    original_price: Optional[Decimal] = Field(None, gt=0)
    brand: Optional[str] = None
    badge: Optional[str] = None
    stock: Optional[int] = Field(None, ge=0)
    image_url: Optional[str] = None
    category_id: Optional[int] = Field(None, gt=0)
    subcategory: Optional[str] = Field(None, max_length=100)
    is_active: Optional[bool] = None
    is_featured: Optional[bool] = None
    rating: Optional[Decimal] = Field(None, ge=0, le=5)
    reviews_count: Optional[int] = Field(None, ge=0)
    merchant_id: Optional[int] = None
    store_name: Optional[str] = None

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not str(v).strip():
            return "Official hardware specifications and details."
        return str(v).strip()

    @field_validator("stock")
    @classmethod
    def validate_stock(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 0:
            raise ValueError("Invalid stock quantity: stock cannot be negative.")
        return v


class StockUpdate(BaseModel):
    """
    Schema for dedicated inventory and stock management operations.
    Supports either setting an absolute stock value or applying a delta adjustment.
    """
    stock: Optional[int] = Field(None, ge=0, description="Set absolute stock quantity (must be >= 0)")
    adjustment: Optional[int] = Field(None, description="Delta adjustment: positive to add inventory, negative to deduct")
    stock_delta: Optional[int] = Field(None, description="Alias for adjustment")

    @property
    def effective_adjustment(self) -> Optional[int]:
        return self.adjustment if self.adjustment is not None else self.stock_delta

    @field_validator("stock")
    @classmethod
    def validate_stock(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 0:
            raise ValueError("Invalid stock quantity: stock cannot be negative.")
        return v


class ProductResponse(ProductBase):
    id: int
    slug: str
    created_at: datetime
    updated_at: datetime
    category: Optional[CategoryResponse] = None

    # Imported marketplace tracking fields
    import_uuid: Optional[str] = None
    source_platform: Optional[str] = None
    source_id: Optional[str] = None
    source_url: Optional[str] = None
    import_status: Optional[str] = None
    duplicate_of_id: Optional[int] = None
    duplicate_score: Optional[Decimal] = None
    duplicate_reason: Optional[str] = None
    imported_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ImportedProductResponse(BaseModel):
    id: int
    name: str
    slug: str
    description: Optional[str] = None
    price: Decimal
    original_price: Optional[Decimal] = None
    brand: Optional[str] = None
    badge: Optional[str] = None
    stock: int = 0
    image_url: Optional[str] = None
    category_id: int
    category_name: Optional[str] = None
    category_slug: Optional[str] = None
    subcategory: Optional[str] = None
    merchant_id: Optional[int] = None
    store_name: Optional[str] = None
    is_active: bool = True
    rating: Decimal = Decimal("4.50")
    reviews_count: int = 0
    import_uuid: Optional[str] = None
    source_platform: Optional[str] = None
    source_id: Optional[str] = None
    source_url: Optional[str] = None
    title_fingerprint: Optional[str] = None
    import_status: Optional[str] = "ACTIVE"
    duplicate_of_id: Optional[int] = None
    duplicate_score: Optional[Decimal] = None
    duplicate_reason: Optional[str] = None
    imported_at: Optional[datetime] = None
    created_at: datetime
    already_added: Optional[bool] = False
    seller_product_id: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class ImportedProductListResponse(BaseModel):
    items: List[ImportedProductResponse]
    total: int
    page: int
    size: int
    pages: int


class ImportStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(APPROVED|REJECTED|ACTIVE|FLAGGED_DUPLICATE)$")


class CategorizationResponse(BaseModel):
    product_id: int
    product_name: str
    current_category_id: Optional[int] = None
    current_category_name: Optional[str] = None
    suggested_category_id: Optional[int] = None
    suggested_category_name: Optional[str] = None
    suggested_category_slug: Optional[str] = None
    subcategory: Optional[str] = None
    confidence: float = 0.0
    status: str = "Needs Manual Review"  # 'Categorized' or 'Needs Manual Review'
    reason: str = ""
    is_new_category: bool = False
    is_cached: bool = False
    available_categories: List[Dict[str, Any]] = []


class ConfirmAddProductRequest(BaseModel):
    category_id: Optional[int] = Field(None, description="Confirmed Category ID")
    category_name: Optional[str] = Field(None, max_length=150, description="Confirmed Category Name if creating new")
    subcategory: Optional[str] = Field(None, max_length=100, description="Optional subcategory or hardware specialty")
    stock: Optional[int] = Field(None, ge=0, description="Initial inventory stock")
    price: Optional[Decimal] = Field(None, gt=0, description="Store price")


class ScrapeUrlRequest(BaseModel):
    url: str = Field(..., min_length=10, description="Amazon or Flipkart category or search listing URL")
    max_pages: Optional[int] = Field(1, ge=1, le=5, description="Number of listing pages to scrape")
    category_id: Optional[int] = Field(None, description="Optional target Category ID")
    save_to_db: Optional[bool] = Field(False, description="Whether to persist items immediately to database or return as preview")


class SaveScrapedItemsRequest(BaseModel):
    items: List[Dict[str, Any]] = Field(..., min_length=1, description="List of scraped product dictionaries to save")
    source_platform: Optional[str] = Field("AMAZON", description="Marketplace source platform")
    category_id: Optional[int] = Field(None, description="Optional target Category ID")
    publish_live: bool = Field(
        False,
        description="If true, categorize and publish immediately to the live customer store (is_active=True, import_status='APPROVED').",
    )


class ScrapeUrlResponse(BaseModel):
    batch_id: Optional[str] = None
    source_platform: str
    target_url: str
    total_extracted: int
    imported_count: int = 0
    flagged_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    message: str
    products: List[ImportedProductResponse] = []
    scraped_items: List[Dict[str, Any]] = []


class ProductListResponse(BaseModel):
    items: List[ProductResponse]
    total: int
    page: int
    size: int
    pages: int


class ImageUploadResponse(BaseModel):
    image_url: str
    filename: str
    message: str


class MultipleImageUploadResponse(BaseModel):
    image_urls: List[str]
    filenames: List[str]
    count: int
    message: str
