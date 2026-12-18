import json

from fastapi.encoders import jsonable_encoder
from langchain.tools import ToolRuntime, tool
from langgraph.config import get_stream_writer
from langgraph.types import interrupt

from app.agents.schemas import InsuranceAgentContext
from app.infra.database import AsyncSessionFactory
from app.modules.product.models import Product
from app.modules.product.service import ProductService
from app.modules.insurance_plan.schemas import (
    InsurancePlanCreate,
    InsurancePlanSaveItem,
    InsurancePlanSaveRequest,
)
from app.modules.insurance_plan.service import InsurancePlanService
from decimal import Decimal

@tool
async def query_candidate_products(
    categories: list[str],
    premium_min: Decimal | None = None,
    limit_per_category: int = 5
):
    """
        根据险种和保费条件查询可用于推荐的候选保险产品。当用户咨询具体保险产品或需要保险产品推荐时使用。
        Args:
            categories: 产品分类列表，可选值为 medical、critical_illness、life、accident。
            premium_min: 最低保费上限，可选参数，只返回最低保费小于该值的产品。
            limit_per_category: 每个险种最多返回的产品数量，可选参数，默认5。
        """

    try:
        async with AsyncSessionFactory() as session:
            # 1. 初始化service
            service = ProductService(session)
            # 2. 调用service，得到候选产品
            products: list[Product] = await service.list_candidates(
                categories,
                premium_min,
                limit_per_category
            )

            # 3.返回给AI，最好把Product处理成json返回
            return jsonable_encoder(products)
    except Exception:
        # 工具异常必须转成 ToolMessage，否则会留下悬空的 tool_call，污染整个会话
        return json.dumps(
            {"error": "候选产品查询暂时失败，请稍后再试。"},
            ensure_ascii=False,
        )

@tool
async def save_insurance_plan(
    plan: InsurancePlanCreate,
    runtime: ToolRuntime[InsuranceAgentContext],
) -> dict[str, str]:
    """
    保存当前用户的保险推荐方案。
    当你查询完候选产品后，根据用户画像、候选产品生成保险组合方案，保存到数据库
    """
    decision = interrupt(
        {
            "plan": plan.model_dump(mode="json"),
            "confirm_info": "是否确认保存这份保险推荐方案？",
            "action": ["approve", "reject"],
        }
    )

    # 如果用户拒绝，则拒绝向下执行
    if decision.get("action") != "approve":
        return {"message": f"用户取消保存保险方案, 原因:{decision.get('reject_reason')}"}

    try:
        async with AsyncSessionFactory() as session:
            service = InsurancePlanService(session)
            saved_plan = await service.save_current_plan(
                user_id=runtime.context.user_id,
                data=InsurancePlanSaveRequest(
                    plan_name=plan.plan_name,
                    summary=plan.summary,
                    budget_note=plan.budget_note,
                    insured_profile=plan.insured_profile,
                    items=[
                        InsurancePlanSaveItem(
                            product_id=item.product_id,
                            category=item.category,
                            priority=item.priority,
                            recommendation_reason=item.recommendation_reason,
                            annual_premium_budget=item.annual_premium_budget,
                        )
                        for item in plan.items
                    ],
                ),
            )
    except Exception:
        return {"message": "保险方案保存失败，请稍后再试。"}

    return {
        "plan_id": str(saved_plan.id),
        "message": "保险方案保存成功",
    }

@tool
async def query_product_clause(
    query: str,
    k: int,
    product_id: int,
)-> str:
    """查询指定保险产品的条款内容。
    Args:
        query: 需要从保险条款中查询的问题。
        k: 返回的文档数量
        product_id: 保险产品ID。
    """
    try:
        from app.rag import retriever

        chunks = await retriever.retrieve(query, k, product_id)
    except Exception:
        return "保险条款检索服务暂时不可用，请稍后再试；当前无法核对条款原文，请不要编造条款内容。"

    if not chunks:
        return "没有查询到相关保险条款。"

    # 把model转换字典数据
    sources = {
        # 给文档编号，最终格式 {"ref-001": {"content": ""}}
        f"ref-{i:03d}": {
            "product_id": chunk.product_id,
            "clause_name": chunk.clause_name,
            "section_path": chunk.section_path,
            "content": chunk.content,
        }
        for i, chunk in enumerate(chunks, start=1)
    }

    # 把sources写到自定义事件中
    writer = get_stream_writer()
    writer({"type": "additional_info", "data": sources})

    # 以JSON格式返回
    return json.dumps(sources, ensure_ascii=False)

    # return "\n\n".join(
    #     f"章节：{' > '.join(chunk.section_path)}\n"
    #     f"内容：{chunk.content}"
    #     for chunk in chunks
    # )
