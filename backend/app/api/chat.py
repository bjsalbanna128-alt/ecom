from typing import Annotated
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.services import chat_service
from app.services.chat_service import stream_chat
from app.schemas.chat import ChatRequest

router = APIRouter(prefix="/chat", tags=["AI流式对话"])


@router.post("/stream")
def chat_stream(
    ques: ChatRequest, current_user: Annotated[User, Depends(get_current_user)]
):
    """返回标准的sse输出"""

    return StreamingResponse(
        chat_service.stream_chat(question=ques.question, user_id=current_user.id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
        # 无缓存，长连接，关闭代理缓冲
    )
