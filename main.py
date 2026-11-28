from contextlib import asynccontextmanager
import logging
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from cache import get_cached, set_cached
from database import AsyncSessionLocal, get_session, init_db
from loader import sync_products_to_db
from models import Brand, Category, Product
from schemas import BrandOut, ProductOut

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """При старте создаёт таблицы, а если база пустая — пытается наполнить её из DummyJSON."""
    await init_db()
    async with AsyncSessionLocal() as session:
        count = await session.scalar(select(func.count(Product.id)))
        if not count:
            try:
                await sync_products_to_db()
            except Exception as exc:
                logger.error("Ошибка автосинхронизации при запуске: %s", exc)
    yield


app = FastAPI(
    title="DummyJSON Catalog API",
    description="Асинхронный сервис загрузки и отображения каталога товаров (3NF + SQLAlchemy + TTL Cache)",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/", include_in_schema=False)
async def root():
    """Перенаправляет с корневого адреса на интерактивную документацию Swagger."""
    return RedirectResponse(url="/docs")


@app.post("/sync", tags=["Обновление БД"])
async def trigger_sync():
    """Принудительно обновляет данные из DummyJSON в базе данных и сбрасывает кэш."""
    count = await sync_products_to_db()
    if count == 0:
        raise HTTPException(
            status_code=502,
            detail="Не удалось получить данные от DummyJSON. Проверьте подключение к сети или VPN.",
        )
    return {"status": "ok", "synced_products": count}


@app.get("/category/{category_name}", response_model=list[ProductOut], tags=["Каталог"])
async def get_products_by_category(
    category_name: str, session: AsyncSession = Depends(get_session)
):
    """Возвращает все товары указанной категории (с кэшированием)."""
    cache_key = f"category:{category_name.lower()}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    stmt = (
        select(Product)
        .join(Product.category)
        .where(func.lower(Category.name) == category_name.lower())
        .options(
            selectinload(Product.category),
            selectinload(Product.brand),
            selectinload(Product.reviews),
        )
    )
    products = list((await session.scalars(stmt)).all())
    if not products:
        raise HTTPException(status_code=404, detail=f"Категория '{category_name}' не найдена или пуста")

    result = [ProductOut.from_orm_model(p) for p in products]
    set_cached(cache_key, result)
    return result


@app.get("/brands/", response_model=list[BrandOut], tags=["Бренды"])
async def get_all_brands(session: AsyncSession = Depends(get_session)):
    """Возвращает список всех брендов из базы."""
    cache_key = "brands:all"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    stmt = select(Brand).order_by(Brand.name)
    brands = list((await session.scalars(stmt)).all())
    result = [BrandOut.model_validate(b) for b in brands]
    set_cached(cache_key, result)
    return result


@app.get("/brand/{brand_name}", response_model=list[ProductOut], tags=["Бренды"])
async def get_products_by_brand(
    brand_name: str, session: AsyncSession = Depends(get_session)
):
    """Возвращает все товары указанного бренда (с кэшированием)."""
    cache_key = f"brand:{brand_name.lower()}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    stmt = (
        select(Product)
        .join(Product.brand)
        .where(func.lower(Brand.name) == brand_name.lower())
        .options(
            selectinload(Product.category),
            selectinload(Product.brand),
            selectinload(Product.reviews),
        )
    )
    products = list((await session.scalars(stmt)).all())
    if not products:
        raise HTTPException(status_code=404, detail=f"Товары бренда '{brand_name}' не найдены")

    result = [ProductOut.from_orm_model(p) for p in products]
    set_cached(cache_key, result)
    return result


@app.get("/products/", response_model=list[ProductOut], tags=["Каталог"])
async def get_all_products(session: AsyncSession = Depends(get_session)):
    """Возвращает все SKU, которые есть в базе (с кэшированием)."""
    cache_key = "products:all"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    stmt = (
        select(Product)
        .options(
            selectinload(Product.category),
            selectinload(Product.brand),
            selectinload(Product.reviews),
        )
        .order_by(Product.id)
    )
    products = list((await session.scalars(stmt)).all())
    result = [ProductOut.from_orm_model(p) for p in products]
    set_cached(cache_key, result)
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
