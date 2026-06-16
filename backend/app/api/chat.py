from typing import List
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.database import get_db
from app.models.conversation import Conversation, Message
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse, ConversationResponse, ConversationWithMessages
from app.api.auth import get_demo_user
from app.models.user import User
from app.services.chat import chat_pipeline

router = APIRouter()

@router.get("/conversations", response_model=List[ConversationResponse])
async def list_conversations(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    return result.scalars().all()

@router.get("/conversations/{conversation_id}", response_model=ConversationWithMessages)
async def get_conversation(conversation_id: uuid.UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
    )
    conv = result.scalars().first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    msg_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    messages = msg_result.scalars().all()

    return ConversationWithMessages(
        id=conv.id,
        title=conv.title,
        context_sprint_id=conv.context_sprint_id,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[
            ChatMessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                role=m.role,
                content=m.content,
                agent_type=m.agent_type,
                metadata=m.metadata_ or {},
                created_at=m.created_at,
            )
            for m in messages
        ],
    )

@router.post("/messages", response_model=ChatMessageResponse)
async def send_message(req: ChatMessageRequest, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    try:
        return await chat_pipeline.send_message(req, db, current_user)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
