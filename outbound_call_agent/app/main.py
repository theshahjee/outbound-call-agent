"""
Main application entry point with proper lifecycle management
"""
import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import health, contacts, calls, leads, recordings, vapi
from app.database.models.base import Base, engine
from app.database.models import Lead  # noqa: F401  (registers the model with Base)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events
    """
    # Startup
    logger.info("🚀 Starting Outbound Call Agent Backend...")

    try:
        # Initialize database tables
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("✅ Database tables initialized")
    except Exception as e:
        logger.error(f"❌ Failed to initialize database: {e}")
        raise

    logger.info("✅ Application startup complete")

    yield

    # Shutdown
    logger.info("🛑 Shutting down Outbound Call Agent Backend...")

    try:
        await engine.dispose()
        logger.info("✅ Database connections closed")
    except Exception as e:
        logger.error(f"❌ Error during shutdown: {e}")

    logger.info("✅ Application shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="Outbound Call Agent API",
    description="AI-powered outbound calling agent for customer eligibility verification",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS Configuration
# Add your frontend / tunnel origins here (e.g. your production domain or an
# ngrok tunnel used during local testing).
origins = [
    "http://localhost:3000",
    "http://localhost:8080",
    "http://localhost:5173",
    # Add more allowed origins as needed, for example:
    # "https://your-frontend-domain.com",
    # "https://your-ngrok-id.ngrok-free.app",
]

# Allow additional origins from the CORS_ORIGINS env var (comma-separated)
_extra_origins = os.getenv("CORS_ORIGINS", "")
if _extra_origins:
    origins.extend(o.strip() for o in _extra_origins.split(",") if o.strip())

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add GZip compression for responses
app.add_middleware(GZipMiddleware, minimum_size=1000)


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred. Please try again later."
        }
    )


# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(contacts.router, tags=["Contacts"])
app.include_router(calls.router, tags=["Calls"])
app.include_router(vapi.router, tags=["Vapi"])  # New Vapi integration
app.include_router(leads.router, tags=["Leads"])
app.include_router(recordings.router, tags=["Recordings"])


# Root endpoint
@app.get("/", tags=["Root"])
async def root():
    """
    Root endpoint with API information
    """
    return {
        "name": "Outbound Call Agent API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "health": "/health"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8010,
        reload=True,
        log_level="info"
    )
