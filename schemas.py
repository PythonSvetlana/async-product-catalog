from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rating: int
    comment: str | None
    date: datetime | None
    reviewer_name: str | None


class ProductOut(BaseModel):
    id: int
    sku: str | None
    title: str
    description: str | None
    price: Decimal
    discount_percentage: float | None
    rating: float | None
    stock: int | None
    thumbnail: str | None
    category: str
    brand: str | None
    reviews: list[ReviewOut] = []

    @classmethod
    def from_orm_model(cls, p) -> "ProductOut":
        return cls(
            id=p.id,
            sku=p.sku,
            title=p.title,
            description=p.description,
            price=p.price,
            discount_percentage=p.discount_percentage,
            rating=p.rating,
            stock=p.stock,
            thumbnail=p.thumbnail,
            category=p.category.name,
            brand=p.brand.name if p.brand else None,
            reviews=[ReviewOut.model_validate(r) for r in p.reviews],
        )