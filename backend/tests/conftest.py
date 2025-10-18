"""Pytest configuration and shared fixtures."""
import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from src.database import Base
from src.config import settings

# Test database URL (separate from production)
TEST_DATABASE_URL = settings.database_url.replace("/bid_workflow", "/bid_workflow_test")


@pytest_asyncio.fixture(scope="function")
async def db_session():
    """Create a fresh database session for each test.

    Automatically creates all tables before test and drops after.
    """
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async with async_session() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def client(db_session):
    """Create test HTTP client with overridden database dependency.

    Usage:
        async def test_endpoint(client):
            response = await client.get("/v1/opportunities")
            assert response.status_code == 200
    """
    from src.api.main import app
    from src.database import get_db

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
def sample_opportunity_data():
    """Sample opportunity data for testing."""
    return {
        "source_platform": "ccgp_central",
        "tender_title": "某市政府办公软件采购项目",
        "publishing_agency": "某市财政局",
        "budget_min": 500000.0,
        "budget_max": 800000.0,
        "budget_currency": "CNY",
        "publication_date": "2024-01-15T10:00:00",
        "deadline": "2024-02-15T16:00:00",
        "opportunity_url": "https://www.ccgp.gov.cn/notice/123456",
        "match_score": 0.85,
        "status": "active",
    }


@pytest.fixture
def sample_subscription_data():
    """Sample subscription data for testing."""
    return {
        "keywords": ["软件开发", "系统集成"],
        "regions": ["上海市"],
        "min_budget": 100000.0,
        "max_budget": 1000000.0,
        "notification_channels": {
            "dingtalk": True,
            "email": True,
            "calendar": False,
        },
        "notification_frequency": "realtime",
    }
