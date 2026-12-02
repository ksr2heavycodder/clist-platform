"""
main.py – CList FastAPI Application Entry Point
================================================
Yeh file puri FastAPI application ka starting point hai.

FastAPI kya hai?
  - Ek modern, fast Python web framework hai.
  - Automatically Swagger UI documentation generate karta hai.
  - Pydantic se type checking built-in hai.
  - async/await support karta hai (high concurrency ke liye).

Is file mein hum:
  1. FastAPI app banate hain
  2. CORS middleware add karte hain (frontend ko backend se baat karne deta hai)
  3. Routers include karte hain (each module ka apna router hoga)
  4. Health check endpoint add karte hain
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, test_connection, Base

# ─────────────────────────────────────────────────────────────
# LOGGING SETUP
# ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("clist")


# ─────────────────────────────────────────────────────────────
# LIFESPAN – runs on startup and shutdown
# ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup aur shutdown events handle karta hai.
    
    'yield' se pehle wala code STARTUP pe chalta hai.
    'yield' ke baad wala code SHUTDOWN pe chalta hai.
    """
    # STARTUP
    logger.info(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"Debug mode: {settings.DEBUG}")

    # Test database connection on startup
    if test_connection():
        logger.info("✅ MySQL database connected successfully")
    else:
        logger.error("❌ MySQL database connection FAILED – check .env settings")

    # Create all tables if they don't exist
    # (Alembic migrations handle schema changes in production)
    # In development, this ensures tables exist automatically
    try:
        import app.models  # noqa: F401 – imports all models so Base knows them
        Base.metadata.create_all(bind=engine)
        logger.info("✅ Database tables verified/created")
    except Exception as e:
        logger.error(f"❌ Failed to create tables: {e}")

    yield  # ← Application runs here

    # SHUTDOWN
    logger.info("👋 Shutting down CList backend")


# ─────────────────────────────────────────────────────────────
# FASTAPI APP INSTANCE
# ─────────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "CList – AI-Powered Competitive Programming Intelligence Platform. "
        "Connect your Codeforces, LeetCode, and CodeChef profiles and get "
        "AI-driven insights, weakness analysis, and personalized recommendations."
    ),
    docs_url="/docs",        # Swagger UI: http://localhost:8000/docs
    redoc_url="/redoc",      # ReDoc: http://localhost:8000/redoc
    lifespan=lifespan,
)


# ─────────────────────────────────────────────────────────────
# CORS MIDDLEWARE
# ─────────────────────────────────────────────────────────────
# CORS = Cross-Origin Resource Sharing
# Browser security rule hai: ek origin (localhost:5173) doosre
# origin (localhost:8000) ko request tab hi kar sakta hai jab
# server explicitly allow kare.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "https://clist-platform.vercel.app"],
    allow_credentials=True,          # Cookies / Authorization header allow
    allow_methods=["*"],             # GET, POST, PUT, DELETE, etc.
    allow_headers=["*"],             # Content-Type, Authorization, etc.
)


# ─────────────────────────────────────────────────────────────
# ROUTERS
# ─────────────────────────────────────────────────────────────
from app.routes import auth      # Phase 3
from app.routes import profiles  # Phase 4
from app.routes import analytics  # Phase 5
from app.routes import contests   # Phase 5
from app.routes import ai         # Phase 6

app.include_router(
    auth.router,
    prefix="/api/auth",
    tags=["Authentication"],
)
app.include_router(
    profiles.router,
    prefix="/api/profiles",
    tags=["Platform Profiles"],
)
app.include_router(
    analytics.router,
    prefix="/api/analytics",
    tags=["Analytics"],
)
app.include_router(
    contests.router,
    prefix="/api/contests",
    tags=["Contests"],
)
app.include_router(
    ai.router,
    prefix="/api/ai",
    tags=["AI / ML"],
)

# Phase 7+ routers (uncomment as phases progress):
# from app.routes import recommendations_advanced



# ─────────────────────────────────────────────────────────────
# HEALTH CHECK ENDPOINTS
# ─────────────────────────────────────────────────────────────
@app.get("/", tags=["Health"])
async def root():
    """Root endpoint – basic health check."""
    return {
        "message": f"Welcome to {settings.APP_NAME} API",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "status": "running",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """
    Detailed health check.
    Checks database connectivity and returns system status.
    """
    db_ok = test_connection()
    return {
        "status": "healthy" if db_ok else "degraded",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": "connected" if db_ok else "disconnected",
    }

