from fastapi import APIRouter, Depends, Header, Request, status, Response
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated


from app.modules.chat_threads.schemas import ChatThreadResponse, ChatThreadCreate, \
    ChatHistoryResponse
from app.modules.chat_threads.service import ChatThreadService
from app.infra.database import  get_session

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
    user_id: Annotated[int, Header(alias = "x-user-id")],
    service: ChatThreadService= Depends(get_cservice)
):
    """创建会话"""
    return await service.add(user_id, request.title)


@router.get("", response_model=list[ChatThreadResponse])
async def list_by_user(
    user_id: Annotated[int, Header(alias = "x-user-id")],
    service: ChatThreadService= Depends(get_cservice)
):
    """查询会话列表"""
    return await service.list_by_user(user_id)

@router.patch("/{thread_id}", response_model=ChatThreadResponse)
async def create_chat_thread(
    thread_id: str,
    request: ChatThreadCreate,
    uuid: Annotated[int, Header(alias = "x-user-id")],
    service: ChatThreadService= Depends(get_cservice)
):
    """重命名会话"""
    return await service.rename(uuid, thread_id, request.title)

@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def create_chat_thread(
    thread_id: str,
    uuid: Annotated[int, Header(alias = "x-user-id")],
    service: ChatThreadService= Depends(get_cservice)
):
    """删除指定会话"""

    await service.delete(uuid, thread_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{thread_id}/messages", response_model=ChatHistoryResponse)
async def create_chat_thread(
    thread_id: str,
    uuid: Annotated[int, Header(alias = "x-user-id")],
    service: ChatThreadService= Depends(get_cservice)
):
    """查询历史会话"""
    return await service.get_chat_history(uuid, thread_id)


