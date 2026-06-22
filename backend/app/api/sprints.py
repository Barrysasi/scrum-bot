from typing import List
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.database import get_db
from app.models.sprint import Sprint
from app.schemas.sprint import SprintCreate, SprintUpdate, SprintResponse
from app.api.auth import get_demo_user
from app.models.user import User

router = APIRouter()

@router.get("", response_model=List[SprintResponse])
async def list_sprints(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    result = await db.execute(select(Sprint).order_by(Sprint.created_at.desc()))
    return result.scalars().all()

@router.post("", response_model=SprintResponse, status_code=status.HTTP_201_CREATED)
async def create_sprint(sprint_in: SprintCreate, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    new_sprint = Sprint(
        name=sprint_in.name,
        goal=sprint_in.goal,
        start_date=sprint_in.start_date,
        end_date=sprint_in.end_date,
        status="active",  # set newly created sprints active for ease of use
        owner_id=current_user.id
    )
    db.add(new_sprint)
    await db.commit()
    await db.refresh(new_sprint)
    return new_sprint

@router.get("/{sprint_id}", response_model=SprintResponse)
async def get_sprint(sprint_id: uuid.UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = result.scalars().first()
    if not sprint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sprint not found")
    return sprint

@router.put("/{sprint_id}", response_model=SprintResponse)
async def update_sprint(sprint_id: uuid.UUID, sprint_in: SprintUpdate, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = result.scalars().first()
    if not sprint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sprint not found")
    
    update_data = sprint_in.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(sprint, field, value)
        
    await db.commit()
    await db.refresh(sprint)
    return sprint

@router.delete("/{sprint_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sprint(sprint_id: uuid.UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = result.scalars().first()
    if not sprint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sprint not found")
    
    await db.delete(sprint)
    await db.commit()
    return None
