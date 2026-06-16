import uuid
from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel


class TaskBase(BaseModel):
    title: str
    description: Optional[str] = None
    status: str = "todo"
    priority: str = "medium"
    story_points: Optional[int] = None
    due_date: Optional[date] = None


class TaskCreate(TaskBase):
    sprint_id: Optional[uuid.UUID] = None
    assignee_id: Optional[uuid.UUID] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    story_points: Optional[int] = None
    assignee_id: Optional[uuid.UUID] = None
    due_date: Optional[date] = None
    sprint_id: Optional[uuid.UUID] = None


class TaskStatusUpdate(BaseModel):
    status: str  # todo | in_progress | done | blocked


class TaskResponse(TaskBase):
    id: uuid.UUID
    sprint_id: Optional[uuid.UUID] = None
    assignee_id: Optional[uuid.UUID] = None
    jira_issue_key: Optional[str] = None
    jira_issue_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
