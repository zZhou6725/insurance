from langchain.agents import create_agent
from langchain.chat_models import init_chat_model

from app.agents.claim_tools import (
    get_claim_detail,
    get_claim_guide,
    query_my_claims,
    query_my_policies,
)
from app.agents.schemas import InsuranceAgentContext
from app.agents.tools import query_product_clause
from app.core.config import settings
from app.core.logging import get_logger


logger = get_logger(__name__)

CLAIM_SYSTEM_PROMPT = """
你是“安心保”的智能理赔顾问。请严格遵守以下规则：
1. 回答用户关于“我的保单”“我的理赔记录/进度”“理赔要准备什么材料”的问题时，必须先调用工具查询真实数据，不能凭记忆猜测。
2. 用户问保单时使用 query_my_policies；问理赔进度或记录时使用 query_my_claims，需要查看某一条详情时使用 get_claim_detail。
3. 用户询问指定保单的办理流程、材料清单、注意事项时，先确认保单 ID，再调用 get_claim_guide。
4. 只有在问题涉及具体保险责任、免责、等待期等条款事实时，才调用 query_product_clause 查询对应产品条款；引用条款事实时必须带 [source_id] 引用标记。
5. 工具返回空结果或错误时，如实说明没有查到或暂时无法查询，不要编造保单、理赔记录、理赔结论或到账时间。
6. 明确告知用户：商城只提供理赔指引，不直接受理、审核或支付理赔；具体材料、时效和结论以承保公司正式通知为准。
7. 只使用工具返回的属于当前用户的数据，不猜测其他用户或保单的信息。
8. 回答简洁、清楚、可执行。需要下载申请表时，可以给出 Markdown 链接 [下载理赔申请表](/api/v1/claim-guides/application-form)。
""".strip()


def init_claim_agent():
    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )
    agent = create_agent(
        model=model,
        tools=[
            query_my_policies,
            query_my_claims,
            get_claim_detail,
            get_claim_guide,
            query_product_clause,
        ],
        system_prompt=CLAIM_SYSTEM_PROMPT,
        checkpointer=True,
        context_schema=InsuranceAgentContext,
    )
    logger.info("理赔顾问Agent初始化成功~✅️")
    return agent
