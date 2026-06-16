import uuid
from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel


class StandupCreate(BaseModel):
    sprint_id: Optional[uuid.UUID] = None
    standup_date: Optional[date] = None
    yesterday_work: Optional[str] = None
    today_plan: Optional[str] = None
    blockers: Optional[str] = None
    raw_text: Optional[str] = None  # Free-form text the AI will parse


class StandupResponse(BaseModel):
    id: uuid.UUID
    sprint_id: Optional[uuid.UUID] = None
    user_id: Optional[uuid.UUID] = None
    standup_date: date
    yesterday_work: Optional[str] = None
    today_plan: Optional[str] = None
    blockers: Optional[str] = None
    raw_text: Optional[str] = None
    ai_summary: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class StandupSummaryResponse(BaseModel):
    sprint_id: uuid.UUID
    total_standups: int
    summary: str
    key_blockers: list[str]
    completed_items: list[str]
    ongoing_items: list[str]
    generated_at: datetime
