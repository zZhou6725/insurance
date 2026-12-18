from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Product
from decimal import Decimal
from sqlalchemy import func

class ProductRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, product_id: int) -> Product | None:
        return await self.session.get(Product, product_id)

    async def list_by_category(self, category: str | None = None) -> list[Product]:
        # 1.动态条件
        # 1.1产品必须是上架的的产品
        conditions = [Product.status == 'active']
        # 1.2如果 category 不为空，添加分类查询的条件

        # 2 执行查询
        # SELECT * FROM "products"
        # WHERE status = 'active' AND category = 'medical'
        # ORDER BY id ASC
        if category:
            conditions.append(Product.category == category)
        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(Product.id.asc())
        )
        return products.all()

    async def list_page_by_category(
            self,
            category: str | None = None,
            product_name: str | None = None,
            page: int = 1,
            page_size: int = 20
    ) -> tuple[list[Product], int]:
        conditions = [Product.status == "active"]

        if category and category != "all":
            conditions.append(Product.category == category)

        if product_name:
            conditions.append(Product.name.like(f"%{product_name}%"))

        stmt = select(Product).where(*conditions).order_by(Product.id.asc())
        stmt = stmt.limit(page_size).offset((page - 1) * page_size)
        products = await self.session.scalars(stmt)
        data_list = products.all()

        count = select(func.count(Product.id)).where(*conditions)
        total = await self.session.scalar(count)
        return data_list, total

    async def find_limited_by_category(
        self,
        category: str,
        premium_min: Decimal | None,
        limit: int,
    ) -> list[Product]:
        # SELECT * FROM "products"
        # WHERE status = 'active' AND category = 'medical' AND min_premium < 2000 limit(5)
        conditions = [
            Product.status == 'active',
            Product.category == category,
        ]

        if premium_min is not None:
            conditions.append(Product.min_premium < premium_min)

        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(
                Product.min_premium.asc().nullslast(),
                Product.id.asc())
            .limit(limit)
        )
        return products.all()

