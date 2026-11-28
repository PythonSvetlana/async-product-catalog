import asyncio, logging
from datetime import datetime
from decimal import Decimal
import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from cache import invalidate_cache
from database import AsyncSessionLocal, init_db
from models import Brand, Category, Product, Review

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)
DUMMYJSON_URLS = ["https://dummyjson.com", "https://dummyjson.com"]
HEADERS = {"User-Agent": "Mozilla/5.0 Chrome/131.0.0.0", "Accept": "application/json"}

FALLBACK_PRODUCTS = [
    {"id": 1, "sku": "BEA-ESS-001", "title": "Essence Mascara", "description": "Тушь.", "category": "beauty", "brand": "Essence", "price": 9.99, "discountPercentage": 7.1, "rating": 4.9, "stock": 5, "thumbnail": "", "reviews": [{"rating": 5, "comment": "Супер!", "date": "2025-05-23T08:56:21Z", "reviewerName": "Анна", "reviewerEmail": "a@ex.com"}]},
    {"id": 78, "sku": "LAP-APP-078", "title": "MacBook Pro 14", "description": "Ноутбук M3.", "category": "laptops", "brand": "Apple", "price": 1999.99, "discountPercentage": 9.2, "rating": 4.8, "stock": 39, "thumbnail": "", "reviews": [{"rating": 5, "comment": "Мощный!", "date": "2025-07-10T14:20:00Z", "reviewerName": "Дмитрий", "reviewerEmail": "d@ex.com"}]},
    {"id": 79, "sku": "LAP-ASU-079", "title": "Asus Zenbook Pro", "description": "Ультрабук.", "category": "laptops", "brand": "Asus", "price": 1799.99, "discountPercentage": 11.1, "rating": 4.6, "stock": 45, "thumbnail": "", "reviews": []},
    {"id": 121, "sku": "SMA-APP-121", "title": "iPhone 13 Pro", "description": "Смартфон.", "category": "smartphones", "brand": "Apple", "price": 1099.99, "discountPercentage": 8.4, "rating": 4.7, "stock": 26, "thumbnail": "", "reviews": []},
    {"id": 122, "sku": "SMA-SAM-122", "title": "Samsung Galaxy S10", "description": "Смартфон.", "category": "smartphones", "brand": "Samsung", "price": 699.99, "discountPercentage": 14.2, "rating": 4.5, "stock": 19, "thumbnail": "", "reviews": []},
    {"id": 11, "sku": "FUR-ANN-011", "title": "Annibale Bed", "description": "Кровать.", "category": "furniture", "brand": "Annibale Colombo", "price": 1899.99, "discountPercentage": 5.0, "rating": 4.7, "stock": 12, "thumbnail": "", "reviews": []},
]

async def fetch_dummyjson_products() -> list[dict]:
    async with httpx.AsyncClient(timeout=15.0, headers=HEADERS, follow_redirects=True) as client:
        for url in DUMMYJSON_URLS:
            try:
                r = await client.get(url)
                r.raise_for_status()
                if r.text.strip() and (prods := r.json().get("products")):
                    return prods
            except Exception as e:
                logger.warning("API %s недоступен: %s", url, e)
    return FALLBACK_PRODUCTS

async def _get_or_create(session: AsyncSession, model, cache: dict, name: str | None):
    if not name or not name.strip(): return None
    clean = name.strip()
    if clean not in cache:
        obj = (await session.execute(select(model).where(model.name == clean))).scalar_one_or_none()
        if not obj:
            obj = model(name=clean)
            session.add(obj)
            await session.flush()
        cache[clean] = obj
    return cache[clean]

async def sync_products_to_db() -> int:
    await init_db()
    raw = await fetch_dummyjson_products()
    if not raw: return 0
    cats, brands = {}, {}
    async with AsyncSessionLocal() as s:
        for item in raw:
            cat = await _get_or_create(s, Category, cats, item["category"])
            brand = await _get_or_create(s, Brand, brands, item.get("brand"))
            prod = (await s.execute(select(Product).where(Product.id == item["id"]))).scalar_one_or_none() or Product(id=item["id"])
            s.add(prod)
            prod.sku, prod.title, prod.description = item.get("sku") or f"SKU-{item['id']}", item["title"], item.get("description")
            prod.price, prod.discount_percentage, prod.rating = Decimal(str(item["price"])), item.get("discountPercentage"), item.get("rating")
            prod.stock, prod.thumbnail, prod.category_id, prod.brand_id = item.get("stock"), item.get("thumbnail"), cat.id, brand.id if brand else None
            await s.flush()
            await s.execute(delete(Review).where(Review.product_id == prod.id))
            for rev in item.get("reviews", []):
                dt = datetime.fromisoformat(rev["date"].replace("Z", "+00:00")) if rev.get("date") else None
                s.add(Review(product_id=prod.id, rating=rev["rating"], comment=rev.get("comment"), date=dt, reviewer_name=rev.get("reviewerName"), reviewer_email=rev.get("reviewerEmail")))
        await s.commit()
    invalidate_cache()
    return len(raw)

if __name__ == "__main__":
    asyncio.run(sync_products_to_db())
