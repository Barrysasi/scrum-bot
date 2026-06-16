import uuid
from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel


class ChatMessageRequest(BaseModel):
    content: str
    conversation_id: Optional[uuid.UUID] = None
    sprint_context_id: Optional[uuid.UUID] = None


class ChatMessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    agent_type: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    id: uuid.UUID
    title: str
    context_sprint_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConversationWithMessages(ConversationResponse):
    messages: list[ChatMessageResponse] = []
