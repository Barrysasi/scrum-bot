import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation, Message
from app.models.sprint import Sprint
from app.models.task import Task
from app.models.standup import Standup
from app.models.blocker import Blocker
from app.models.user import User
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse
from app.services.ai import ai_service


class ChatPipeline:
    def __init__(self):
        self.ai_service = ai_service

    async def send_message(self, req: ChatMessageRequest, db: AsyncSession, current_user: User) -> ChatMessageResponse:
        conversation = await self._resolve_conversation(req, db, current_user)
        await self._create_message(db, conversation.id, "user", req.content)

        sprint_context_id = await self._resolve_sprint_context(db, req.sprint_context_id)
        ai_context = await self._build_agile_context(db, conversation.id, sprint_context_id)

        ai_reply_text, ai_metadata = await self.ai_service.generate_sprint_chat_response(
            query=req.content,
            context=ai_context,
        )

        ai_message = await self._create_message(
            db,
            conversation.id,
            "assistant",
            ai_reply_text,
            agent_type=ai_metadata.get("agent_type", "ScrumMasterAgent"),
            metadata=ai_metadata,
        )

        await db.commit()
        await db.refresh(ai_message)

        return ChatMessageResponse(
            id=ai_message.id,
            conversation_id=ai_message.conversation_id,
            role=ai_message.role,
            content=ai_message.content,
            agent_type=ai_message.agent_type,
            metadata=ai_message.metadata_ or {},
            created_at=ai_message.created_at,
        )

    async def _resolve_conversation(self, req: ChatMessageRequest, db: AsyncSession, current_user: User) -> Conversation:
        if req.conversation_id:
            result = await db.execute(
                select(Conversation).where(
                    Conversation.id == req.conversation_id,
                    Conversation.user_id == current_user.id,
                )
            )
            conversation = result.scalars().first()
            if not conversation:
                raise ValueError("Conversation not found")
            if req.sprint_context_id and conversation.context_sprint_id != req.sprint_context_id:
                conversation.context_sprint_id = req.sprint_context_id
            return conversation

        title = req.content[:40] + ("..." if len(req.content) > 40 else "")
        conversation = Conversation(
            user_id=current_user.id,
            title=title,
            context_sprint_id=req.sprint_context_id,
        )
        db.add(conversation)
        await db.flush()
        await db.refresh(conversation)
        return conversation

    async def _create_message(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        agent_type: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> Message:
        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            agent_type=agent_type,
            metadata_=metadata,
        )
        db.add(message)
        await db.flush()
        await db.refresh(message)
        return message

    async def _resolve_sprint_context(self, db: AsyncSession, sprint_context_id: Optional[uuid.UUID]) -> Optional[uuid.UUID]:
        if sprint_context_id:
            return sprint_context_id

        result = await db.execute(
            select(Sprint)
            .where(Sprint.status == "active")
            .order_by(Sprint.created_at.desc())
            .limit(1)
        )
        active_sprint = result.scalars().first()
        if active_sprint:
            return active_sprint.id

        result = await db.execute(select(Sprint).order_by(Sprint.created_at.desc()).limit(1))
        recent_sprint = result.scalars().first()
        return recent_sprint.id if recent_sprint else None

    async def _build_agile_context(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        sprint_context_id: Optional[uuid.UUID],
    ) -> dict:
        sprint_data = {}
        tasks_data = []
        blockers_data = []
        standups_data = []

        if sprint_context_id:
            sprint_res = await db.execute(select(Sprint).where(Sprint.id == sprint_context_id))
            sprint = sprint_res.scalars().first()
            if sprint:
                sprint_data = {
                    "id": str(sprint.id),
                    "name": sprint.name,
                    "goal": sprint.goal,
                    "status": sprint.status,
                }

                tasks_res = await db.execute(select(Task).where(Task.sprint_id == sprint_context_id))
                tasks_data = [
                    {
                        "title": task.title,
                        "status": task.status,
                        "priority": task.priority,
                        "story_points": task.story_points,
                        "assignee_name": None,
                    }
                    for task in tasks_res.scalars().all()
                ]

                blockers_res = await db.execute(select(Blocker).where(Blocker.sprint_id == sprint_context_id))
                blockers_data = [
                    {
                        "description": blocker.description,
                        "status": blocker.status,
                        "severity": blocker.severity,
                    }
                    for blocker in blockers_res.scalars().all()
                ]

                standups_res = await db.execute(select(Standup).where(Standup.sprint_id == sprint_context_id))
                standups_data = [
                    {
                        "yesterday": standup.yesterday_work,
                        "today": standup.today_plan,
                        "blockers": standup.blockers,
                    }
                    for standup in standups_res.scalars().all()
                ]

        history_res = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(8)
        )
        history_list = [
            {"role": message.role, "content": message.content}
            for message in reversed(history_res.scalars().all())
        ]

        return {
            "sprint": sprint_data,
            "tasks": tasks_data,
            "blockers": blockers_data,
            "standups": standups_data,
            "history": history_list,
        }


chat_pipeline = ChatPipeline()
