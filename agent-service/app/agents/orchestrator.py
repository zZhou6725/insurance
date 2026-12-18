from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.agents.schemas import InsuranceAgentState, Intent
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.handoff.service import HandoffService
from .intent_router import intent_router
from .chitchat import init_chitchat_agent
from .insurance_advisor import init_insurance_advisor
from .claim_agent import init_claim_agent


logger = get_logger(__name__)


# 一、定义节点

# 1.路由节点
async def route_node(
    state: InsuranceAgentState,
) -> Command[Intent]:
    """意图识别节点，后续再完善"""
    # 1.获取active_workflow，也就是上一轮会话的工作流
    previous_workflow = state.get("active_workflow", "")
    # 2.获取上轮AI消息
    previous_ai_message = find_previous_ai_message(state['messages'])
    # 3.拼接上下文
    context = f"上轮对话工作流:{previous_workflow}\n上轮对话AI回复:{previous_ai_message}"
    # 4.意图识别
    result = await intent_router.route(state['messages'][-1].content, context)

    # 4.1.返回str，说明是寒暄，直接返回固定回复，跳至END
    if isinstance(result, str):
        return Command(
            update={
                "messages": [AIMessage(content=result)],
                "previous_workflow": previous_workflow,
                "active_workflow": "chitchat",
            },
            goto=END,
        )

    # 4.2.返回RouteResult，记录上轮工作流、本轮工作流
    return Command(
        update={
            "previous_workflow": previous_workflow,
            "active_workflow": result.intent
        },
        goto=result.intent,
    )

def find_previous_ai_message(messages: list[BaseMessage]) -> str:
    """查找本轮用户消息之前最近一条可展示的AI回复"""

    for message in reversed(messages[:-1]):
        # 跳过非AIMessage
        if not isinstance(message, AIMessage):
            continue
        # 跳过工具消息
        if message.tool_calls:
            continue
        # 如果是正常AIMessage，直接返回
        if message.text:
            return message.text
    # 如果是空消息
    return ""

# 2.闲聊节点
# async def chitchat_node(state: InsuranceAgentState) -> dict:
#     return {"messages": [AIMessage("你好，今天想聊点什么？")]}


# 3.保险推荐节点
# async def recommendation_node(state: InsuranceAgentState) -> dict:
    return {"messages": [AIMessage("保险推荐工作流暂未接入。")]}


# 5.人工节点
async def human_handoff_node(
    state: InsuranceAgentState,
    config: RunnableConfig,
) -> dict:
    configurable = config.get("configurable", {}) if config else {}
    user_id = configurable.get("user_id")
    if user_id is None:
        return {"messages": [AIMessage("当前无法确认登录用户，转人工请求未登记，请重新登录后再试。")]}

    thread_id = None
    if configurable.get("thread_id"):
        try:
            thread_id = UUID(str(configurable["thread_id"]))
        except (ValueError, TypeError):
            thread_id = None

    user_message = ""
    for message in reversed(state.get("messages", [])):
        if getattr(message, "type", None) == "human":
            user_message = str(message.content)
            break

    try:
        async with AsyncSessionFactory() as session:
            request = await HandoffService(session).create_request(
                user_id=int(user_id),
                thread_id=thread_id,
                user_message=user_message,
            )
        ticket = str(request.id)
        return {
            "messages": [
                AIMessage(
                    f"已登记转人工请求（工单号：{ticket[:8].upper()}）。"
                    "当前尚未接入实时人工坐席，客服接入后可按此工单号跟进。"
                )
            ]
        }
    except Exception:
        logger.exception("登记转人工请求失败")
        return {"messages": [AIMessage("转人工请求提交失败，请稍后再试。")]}


# 6.fallback节点
def fallback_node(state: InsuranceAgentState) -> dict:
    return {
        "messages": [
            AIMessage(
                "我暂时没太理解你的需求。可以告诉我你想办理哪类事项："
                "产品咨询、方案规划、保单查询、理赔查询或理赔材料指引，也可以明确说要转人工客服。"
            )
        ]
    }

# 二、定义主Graph
def init_insurance_orchestrator(
    checkpointer: AsyncPostgresSaver,
):
    """初始化保险顾问主Graph"""

    builder = StateGraph(InsuranceAgentState, )
    builder.add_node("route", route_node)
    builder.add_node("chitchat", init_chitchat_agent())
    builder.add_node("recommendation_plan", init_insurance_advisor())
    builder.add_node("claim", init_claim_agent())
    builder.add_node("human_handoff", human_handoff_node)
    builder.add_node("fallback", fallback_node)

    builder.add_edge(START, "route")
    builder.add_edge("chitchat", END)
    builder.add_edge("recommendation_plan", END)
    builder.add_edge("claim", END)
    builder.add_edge("human_handoff", END)
    builder.add_edge("fallback", END)

    return builder.compile(checkpointer=checkpointer)
