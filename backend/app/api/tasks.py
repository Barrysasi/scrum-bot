from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.database import get_db
from app.models.task import Task
from app.models.blocker import Blocker
from app.schemas.task import TaskCreate, TaskUpdate, TaskStatusUpdate, TaskResponse
from app.api.auth import get_current_user
from app.models.user import User

router = APIRouter()

@router.get("", response_model=List[TaskResponse])
async def list_tasks(sprint_id: Optional[uuid.UUID] = None, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    query = select(Task)
    if sprint_id:
        query = query.where(Task.sprint_id == sprint_id)
    result = await db.execute(query.order_by(Task.created_at.desc()))
    return result.scalars().all()

@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(task_in: TaskCreate, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    new_task = Task(
        title=task_in.title,
        description=task_in.description,
        status=task_in.status,
        priority=task_in.priority,
        story_points=task_in.story_points,
        due_date=task_in.due_date,
        sprint_id=task_in.sprint_id,
        assignee_id=task_in.assignee_id or current_user.id
    )
    db.add(new_task)
    await db.commit()
    await db.refresh(new_task)
    return new_task

@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(task_id: uuid.UUID, task_in: TaskUpdate, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
        
    update_data = task_in.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(task, field, value)
        
    # Handle auto blocker log if status changed to blocked
    if task_in.status == "blocked":
        # Create blocker automatically if it doesn't exist
        blocker_check = await db.execute(select(Blocker).where(Blocker.task_id == task.id, Blocker.status == "open"))
        if not blocker_check.scalars().first():
            new_blocker = Blocker(
                task_id=task.id,
                sprint_id=task.sprint_id,
                description=f"Task '{task.title}' was marked as Blocked.",
                severity=task.priority,
                status="open",
                reported_by=current_user.id
            )
            db.add(new_blocker)
            
    # Resolve blocker if status changed back from blocked
    elif task_in.status and task_in.status != "blocked":
        blocker_check = await db.execute(select(Blocker).where(Blocker.task_id == task.id, Blocker.status == "open"))
        open_blocker = blocker_check.scalars().first()
        if open_blocker:
            open_blocker.status = "resolved"
            from datetime import datetime
            open_blocker.resolved_at = datetime.utcnow()
            
    await db.commit()
    await db.refresh(task)
    return task

@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: uuid.UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    await db.delete(task)
    await db.commit()
    return None
