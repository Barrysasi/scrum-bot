from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.database import get_db
from app.models.standup import Standup
from app.models.blocker import Blocker
from app.schemas.standup import StandupCreate, StandupResponse
from app.api.auth import get_demo_user
from app.models.user import User
from app.services.ai import ai_service

router = APIRouter()

@router.get("", response_model=List[StandupResponse])
async def list_standups(sprint_id: Optional[uuid.UUID] = None, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    query = select(Standup)
    if sprint_id:
        query = query.where(Standup.sprint_id == sprint_id)
    result = await db.execute(query.order_by(Standup.created_at.desc()))
    return result.scalars().all()

@router.post("", response_model=StandupResponse, status_code=status.HTTP_201_CREATED)
async def submit_standup(standup_in: StandupCreate, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_demo_user)):
    # Parse free-form or structured inputs
    yesterday = standup_in.yesterday_work or ""
    today = standup_in.today_plan or ""
    blockers = standup_in.blockers or ""
    
    # Process through Gemini standup service
    ai_summary = await ai_service.summarize_standup(
        yesterday=yesterday,
        today=today,
        blockers=blockers,
        raw_text=standup_in.raw_text
    )
    
    new_standup = Standup(
        sprint_id=standup_in.sprint_id,
        user_id=current_user.id,
        yesterday_work=yesterday,
        today_plan=today,
        blockers=blockers,
        raw_text=standup_in.raw_text,
        ai_summary=ai_summary
    )
    
    db.add(new_standup)
    
    # Proactively log blockers to the blockers table if any are raised!
    if blockers.strip() and blockers.lower() != "none" and blockers.lower() != "no":
        new_blocker = Blocker(
            sprint_id=standup_in.sprint_id,
            description=f"Raised in standup by {current_user.full_name or current_user.email}: {blockers}",
            severity="medium",
            status="open",
            reported_by=current_user.id
        )
        db.add(new_blocker)
        
    await db.commit()
    await db.refresh(new_standup)
    return new_standup
