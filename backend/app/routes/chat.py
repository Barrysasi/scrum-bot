# backend/app/routes/chat.py

import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.conversation import Conversation, Message
from app.schemas.chat import (
    ChatMessageRequest,
    ChatMessageResponse,
    ConversationResponse,
    ConversationWithMessages,
)
from app.services.auth_service import get_current_user
from app.agents.requirement_agent import RequirementAgent

router = APIRouter()


@router.post("/message")
async def send_message(
    payload: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Main chat endpoint — the frontend calls this on every message.

    Flow:
    1. Get or create a conversation
    2. Pass message to the Requirement Agent
    3. Agent calls AI, saves messages, returns response
    4. Return response to frontend

    Request body:
        content           : "I want to build an e-commerce app"
        conversation_id   : UUID (optional — omit to start new conversation)
        sprint_context_id : UUID (optional — link chat to a sprint)
    """

    # ── Step 1: Initialize the agent ─────────────────────────
    agent = RequirementAgent(db=db)

    # ── Step 2: Get or create conversation ───────────────────
    conversation = await agent.get_or_create_conversation(
        user_id=current_user.id,
        conversation_id=payload.conversation_id,
        title=_generate_title(payload.content),
    )

    # ── Step 3: Run the agent ─────────────────────────────────
    try:
        result = await agent.run(
            user_message=payload.content,
            conversation_id=conversation.id,
            user_id=current_user.id,
        )
    except RuntimeError as e:
        # AI provider failed — return friendly error
        raise HTTPException(status_code=503, detail=str(e))

    await db.commit()

    # ── Step 4: Return response ───────────────────────────────
    return {
        "conversation_id": str(conversation.id),
        "response": result["response"],
        "agent_type": "requirement_agent",
        "is_complete": result["is_complete"],
        "requirements": result["requirements"],
    }


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List all conversations for the current user.
    Used to show chat history in the sidebar.
    """
    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    conversations = result.scalars().all()
    return conversations


@router.get("/conversations/{conversation_id}", response_model=ConversationWithMessages)
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Load a specific conversation with all its messages.
    Used when the user clicks on a past conversation.
    """
    # Load conversation — verify it belongs to current user
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Load messages
    msgs_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    messages = msgs_result.scalars().all()

    return ConversationWithMessages(
        id=conversation.id,
        title=conversation.title,
        context_sprint_id=conversation.context_sprint_id,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[
            ChatMessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                role=m.role,
                content=m.content,
                agent_type=m.agent_type,
                metadata=m.metadata_,
                created_at=m.created_at,
            )
            for m in messages
        ],
    )


def _generate_title(first_message: str) -> str:
    """
    Generate a conversation title from the first message.
    Truncates to 50 characters for display in sidebar.
    """
    title = first_message.strip()
    return title[:50] + "..." if len(title) > 50 else title