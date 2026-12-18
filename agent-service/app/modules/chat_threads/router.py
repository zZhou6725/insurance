from fastapi import APIRouter, Depends, Request, status, Response
from sqlalchemy.ext.asyncio import AsyncSession


from app.modules.chat_threads.schemas import ChatThreadResponse, ChatThreadCreate, \
    ChatHistoryResponse
from app.modules.chat_threads.service import ChatThreadService
from app.infra.database import  get_session
from app.modules.auth.dependencies import CurrentUserId

router = APIRouter(prefix='/api/v1/chat-threads', tags=["会话管理的相关接口"])


def get_cservice(
        http_request: Request,
        session: AsyncSession = Depends(get_session)
):
    agent = http_request.app.state.agent
    return ChatThreadService(session, agent)

@router.post("", response_model=ChatThreadResponse)
async def create_chat_thread(
    request: ChatThreadCreate,
    user_id: CurrentUserId,
    service: ChatThreadService= Depends(get_cservice)
):
    """创建会话"""
    return await service.add(user_id, request.title)


@router.get("", response_model=list[ChatThreadResponse])
async def list_by_user(
    user_id: CurrentUserId,
    service: ChatThreadService= Depends(get_cservice)
):
    """查询会话列表"""
    return await service.list_by_user(user_id)

@router.patch("/{thread_id}", response_model=ChatThreadResponse)
async def rename_chat_thread(
    thread_id: str,
    request: ChatThreadCreate,
    user_id: CurrentUserId,
    service: ChatThreadService= Depends(get_cservice)
):
    """重命名会话"""
    return await service.rename(user_id, thread_id, request.title)

@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_thread(
    thread_id: str,
    user_id: CurrentUserId,
    service: ChatThreadService= Depends(get_cservice)
):
    """删除指定会话"""

    await service.delete(user_id, thread_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{thread_id}/messages", response_model=ChatHistoryResponse)
async def get_chat_history(
    thread_id: str,
    user_id: CurrentUserId,
    service: ChatThreadService= Depends(get_cservice)
):
    """查询历史会话"""
    return await service.get_chat_history(user_id, thread_id)

