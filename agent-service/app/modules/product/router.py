from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.infra.database import get_session
from app.modules.product.models import Product
from app.modules.product.schemas import ProductResponse
from app.common.schemas import PageResult
from app.modules.product.service import ProductService

from decimal import Decimal

router = APIRouter(prefix="/api/v1/products", tags = ["产品管理的相关接口"])


async def get_product_service(
    session: AsyncSession = Depends(get_session),
) -> ProductService:
    return ProductService(session)

@router.get("", response_model=list[ProductResponse])
async def list_products(
    category: str | None = None,
    service:  ProductService = Depends(get_product_service)) \
-> list[ProductResponse]:
    return await service.list_products(category)

@router.get("/page", response_model=PageResult[ProductResponse])
async def list_product_page(
    category: str | None = None,
    product_name: str | None = None,
    page: int = 1,
    page_size: int = 20,
    service: ProductService = Depends(get_product_service)
):
    # 2. 查询， 返回tuple[list[Product], int]
    products, total = await service.list_product_page(category, product_name, page, page_size)

    # 3. 封装结果返回
    return PageResult(
        items=products,
        page=page,
        page_size=page_size,
        total=total
    )



@router.get("/candidates", response_model=list[ProductResponse])
async def list_candidates(
    categories: list[str] = Query(min_length=1),
    premium_min: Decimal | None = None,
    limit_per_category: int = 5,
    service: ProductService = Depends(get_product_service),
) -> list[Product]:
    return await service.list_candidates(
        categories=categories,
        premium_min=premium_min,
        limit_per_category=limit_per_category,
    )


@router.get("/{product_id}", response_model=ProductResponse, summary="查询产品详情")
async def get_product(
    product_id: int,
    service: ProductService = Depends(get_product_service),
) -> Product:
    return await service.get_product(product_id)
