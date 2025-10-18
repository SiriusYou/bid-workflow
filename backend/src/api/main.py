"""FastAPI application entry point."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from ..database import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup: verify database connection
    async with engine.begin() as conn:
        print("✅ Database connection established")

    yield

    # Shutdown: close database connections
    await engine.dispose()
    print("👋 Database connections closed")


# Create FastAPI application
app = FastAPI(
    title="Bid Workflow API",
    description="Opportunity aggregation & subscription system",
    version="0.1.0",
    lifespan=lifespan,
)

# Configure CORS for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],  # Vite default ports
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    """Health check endpoint.

    Returns:
        dict: System status information
    """
    return {
        "status": "ok",
        "service": "bid-workflow-backend",
        "version": "0.1.0",
    }


@app.get("/")
async def root():
    """Root endpoint with API information.

    Returns:
        dict: Welcome message and documentation links
    """
    return {
        "message": "Bid Workflow API",
        "docs": "/docs",
        "health": "/health",
    }
