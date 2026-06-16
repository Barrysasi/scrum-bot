import uuid
from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel


class SprintBase(BaseModel):
    name: str
    goal: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class SprintCreate(SprintBase):
    pass


class SprintUpdate(BaseModel):
    name: Optional[str] = None
    goal: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    jira_sprint_id: Optional[str] = None
    jira_board_id: Optional[str] = None


class SprintResponse(SprintBase):
    id: uuid.UUID
    status: str
    owner_id: Optional[uuid.UUID] = None
    jira_sprint_id: Optional[str] = None
    jira_board_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SprintCloseRequest(BaseModel):
    summary: Optional[str] = None
