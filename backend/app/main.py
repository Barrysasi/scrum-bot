import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import create_tables

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("scrumbot")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Try to create tables
    logger.info("Initializing database tables...")
    try:
        await create_tables()
        logger.info("Database tables initialized successfully.")
        
        # Create demo user if not exists
        from app.models.user import User
        from app.database import AsyncSessionLocal
        from sqlalchemy.future import select
        
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(User).where(User.email == "demo@scrumly.com"))
            demo_user = result.scalars().first()
            if not demo_user:
                demo_user = User(
                    email="demo@scrumly.com",
                    full_name="Demo User",
                    hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyWxWxWxWxW", # Dummy hash for demo
                    role="scrum_master"
                )
                db.add(demo_user)
                await db.commit()
                logger.info("Demo user created: demo@scrumly.com / demo123")
    except Exception as e:
        logger.error(f"Error initializing database: {e}")
        logger.info("Continuing startup (development fallback enabled).")
    yield
    # Shutdown: Clean up resources if needed
    logger.info("Shutting down application...")

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

# Set CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent.parent

@app.get("/api/health")
async def health():
    return {
        "app": settings.app_name,
        "env": settings.app_env,
        "status": "healthy",
        
    }

# We will import and register routers here
from app.api import auth, sprints, tasks, standups, chat
app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(sprints.router, prefix="/api/sprints", tags=["Sprints"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["Tasks"])
app.include_router(standups.router, prefix="/api/standups", tags=["Standups"])
app.include_router(chat.router, prefix="/api/chat", tags=["Chat & Agents"])

# Mount premium glassmorphic frontend using an absolute path so it works
# no matter where the app is launched from.
app.mount("/", StaticFiles(directory=str(BASE_DIR / "static"), html=True), name="static")

# Add this to main.py — after the /health route

@app.get("/health/ai", tags=["System"])
async def test_ai_connection():
    """
    Tests both Gemini and OpenRouter connections.
    Visit http://localhost:8000/health/ai to verify AI is working.
    """
    from app.services.ai import ai_service
    results = await ai_service.test_connection()
    return {
        "gemini": results.get("gemini"),
        "openrouter": results.get("openrouter"),
        "primary_active": settings.gemini_enabled,
        "fallback_active": settings.openrouter_enabled,
    }
