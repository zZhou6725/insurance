from app.core.exceptions import ApplicationError


class ChatThreadNotFoundError(ApplicationError):
    """会话不存在或不属于当前用户"""

    status_code = 400
    code = "CHAT_THREAD_NOT_FOUND"
    message = "会话不存在或不属于当前用户"


class ChatThreadInterruptedError(ApplicationError):
    """会话正在等待用户确认，不能直接追加普通消息。"""

    status_code = 409
    code = "CHAT_THREAD_INTERRUPTED"
    message = "当前会话有待确认的方案，请先确认或取消后再继续对话"
