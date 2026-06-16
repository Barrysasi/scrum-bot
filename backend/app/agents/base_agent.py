# backend/app/agents/base_agent.py

import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.conversation import Conversation, Message
from app.services.ai_service import ai_service


class BaseAgent:
    """
    Foundation class for all agents.

    Every agent in this system (RequirementAgent, ScrumAgent, ReportingAgent)
    inherits from this class. This means they all automatically get:

    1. load_history()  — fetch previous messages from DB
    2. save_message()  — persist a message to DB
    3. run()           — must be implemented by each specific agent

    This is the "Don't Repeat Yourself" (DRY) principle in action.
    """

    agent_type: str = "base"  # subclasses override this

    def __init__(self, db: AsyncSession):
        self.db = db
        self.ai = ai_service  # shared AI service with fallback

    async def load_history(
        self,
        conversation_id: uuid.UUID,
        limit: int = 20,
    ) -> list[Message]:
        """
        Load the last N messages from a conversation.

        Why limit=20?
        AI models have a context window limit.
        Sending 200 messages would exceed token limits and cost more.
        20 messages gives enough context for continuity without waste.
        """
        result = await self.db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .limit(limit)
        )
        return result.scalars().all()

    async def save_message(
        self,
        conversation_id: uuid.UUID,
        role: str,          # "user" | "assistant" | "system"
        content: str,
        metadata: dict = None,
    ) -> Message:
        """
        Persist a message to the database.

        Every user message AND every AI response is saved.
        This is how we maintain conversation memory across HTTP requests.
        HTTP is stateless — the DB is our memory.
        """
        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            agent_type=self.agent_type,
            metadata_=metadata or {},
        )
        self.db.add(message)
        await self.db.flush()  # get message.id before commit
        return message

    async def get_or_create_conversation(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID | None,
        title: str = "New Conversation",
    ) -> Conversation:
        """
        If conversation_id provided → load existing conversation.
        If None → create a new one.

        This handles both "start new chat" and "continue existing chat".
        """
        if conversation_id:
            result = await self.db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                )
            )
            conv = result.scalar_one_or_none()
            if conv:
                return conv

        # Create new conversation
        conv = Conversation(
            user_id=user_id,
            title=title,
        )
        self.db.add(conv)
        await self.db.flush()
        return conv

    def format_history_for_prompt(self, messages: list[Message]) -> str:
        """
        Convert DB message objects into a plain text conversation history
        that we inject into the AI prompt.

        Example output:
            User: I want to build an E-commerce app
            Assistant: What products will you be selling?
            User: Electronics
        """
        lines = []
        for msg in messages:
            role_label = "User" if msg.role == "user" else "Assistant"
            lines.append(f"{role_label}: {msg.content}")
        return "\n".join(lines)

    async def run(self, *args, **kwargs) -> str:
        """
        Each subclass MUST implement this method.
        This is the agent's main logic.
        """
        raise NotImplementedError("Subclasses must implement run()")