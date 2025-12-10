# Bid Workflow Backend

FastAPI backend for the opportunity aggregation & subscription system.

## Prerequisites

- Python 3.10+
- PostgreSQL 14+
- Redis 7+

## Setup

### 1. Create Virtual Environment

```bash
cd backend
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment

```bash
cp .env.example .env
# Edit .env with your database credentials and settings
```

**Note**: A development .env file is included with placeholder values. For production, generate a new SECRET_KEY and configure real database/Redis credentials.

### 4. Initialize Database

```bash
./scripts/init_db.sh
```

This creates `bid_workflow` and `bid_workflow_test` databases and applies the schema.

## Running the Application

### Start FastAPI Server

```bash
uvicorn src.api.main:app --reload --port 8000
```

API documentation available at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### Start Celery Worker

```bash
celery -A src.celery_app worker --loglevel=info
```

### Start APScheduler (Aggregation Cron)

```bash
python -m src.services.aggregation.scheduler
```

## Testing

### Run All Tests

```bash
pytest
```

### Run Specific Test Categories

```bash
# Contract tests only
pytest -m contract

# Integration tests
pytest -m integration

# Unit tests
pytest -m unit

# With coverage
pytest --cov=src --cov-report=html
```

## Project Structure

```
backend/
├── src/
│   ├── models/              # SQLAlchemy ORM models
│   ├── services/            # Business logic services
│   │   ├── aggregation/    # Platform polling services
│   │   ├── subscription/   # Subscription matching
│   │   └── notification/   # Email/DingTalk/Calendar
│   ├── api/                # FastAPI routes and schemas
│   │   ├── routes/         # Endpoint definitions
│   │   └── schemas/        # Pydantic request/response models
│   ├── tasks/              # Celery async tasks
│   ├── config.py           # Settings management
│   ├── database.py         # Database session factory
│   ├── celery_app.py       # Celery configuration
│   └── redis_client.py     # Redis client
├── tests/
│   ├── contract/           # Platform API contract tests
│   ├── integration/        # Multi-component tests
│   └── unit/               # Isolated logic tests
├── scripts/
│   └── init_db.sh         # Database setup script
└── requirements.txt        # Python dependencies
```

## Development Workflow

1. **TDD Approach**: Write contract tests first, ensure they fail
2. **Implement Models**: Define SQLAlchemy models
3. **Implement Services**: Business logic in services/
4. **Implement API**: FastAPI routes in api/routes/
5. **Run Tests**: Verify all tests pass
6. **Integration Tests**: Test end-to-end workflows

## Key Technologies

- **FastAPI**: Async web framework with auto-generated OpenAPI docs
- **SQLAlchemy 2.0**: Async ORM with PostgreSQL support
- **Celery**: Distributed task queue for background jobs
- **APScheduler**: Cron-based scheduling for platform aggregation
- **Redis**: Caching, session storage, Celery broker
- **pytest**: Testing framework with async support
- **Playwright**: E2E testing for RPA workflows

## See Also

- [Quickstart Guide](../specs/001-opportunity-aggregation-subscription/quickstart.md)
- [API Documentation](../docs/06-delivery/api/openapi-spec.yaml)
- [Architecture Docs](../docs/03-architecture/)
