# Quickstart Guide - Intelligent Bid Workflow Hub

**Target**: Get a local development environment running in under 30 minutes

**Audience**: Developers setting up the bid workflow system for the first time

## Prerequisites

- **Docker** 20.10+ and **Docker Compose** 2.0+
- **Node.js** 18+ and **npm** 9+
- **Python** 3.10+
- **Git** 2.30+
- **curl** or **Postman** (for API testing)

**Platform Support**: macOS, Linux, Windows (WSL2)

---

## Quick Start (Recommended)

The fastest way to get started is using Docker Compose for all backend services:

```bash
# 1. Clone the repository
git clone <repository-url>
cd bid-workflow

# 2. Start all services (PostgreSQL, Redis, MinIO, Backend API, Worker)
docker-compose up -d

# 3. Run database migrations
docker-compose exec backend alembic upgrade head

# 4. Seed initial data (admin user, sample templates)
docker-compose exec backend python scripts/seed_data.py

# 5. Start the frontend development server
cd frontend
npm install
npm run dev
```

**Access the application**:
- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- MinIO Console: http://localhost:9001 (admin/password123)

**Default Credentials**:
- Username: `admin@example.com`
- Password: `admin123` (change immediately in production)

---

## Development Environment Setup

### 1. Clone and Setup Repository

```bash
git clone <repository-url>
cd bid-workflow

# Create feature branch
git checkout -b feature/your-feature-name
```

### 2. Backend Setup (Python/FastAPI)

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python3.10 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt  # Development tools (pytest, black, mypy)

# Install pre-commit hooks
pre-commit install
```

**Backend Dependencies** (from `requirements.txt`):
- `fastapi[all]` - Web framework
- `sqlalchemy[asyncio]` - ORM with async support
- `alembic` - Database migrations
- `celery[redis]` - Background job processing
- `python-docx` - DOCX manipulation
- `docxtpl` - Template engine
- `playwright` - RPA framework
- `pdfplumber` - PDF parsing
- `transformers` - ML models (deadline extraction)
- `dateparser` - Date parsing
- `redis` - Cache and message broker
- `boto3` - S3/MinIO client

### 3. Frontend Setup (React/TypeScript)

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Install Playwright for E2E tests
npx playwright install
```

**Frontend Dependencies** (from `package.json`):
- `react` 18+ and `react-dom`
- `typescript` 5+
- `@reduxjs/toolkit` - State management
- `antd` - UI component library
- `@fullcalendar/react` - Calendar views
- `yjs` and `y-websocket` - Real-time collaboration
- `axios` - HTTP client
- `react-router-dom` - Routing
- `vite` - Build tool

### 4. Environment Variables

Create `.env` files for backend and frontend:

**Backend** (`backend/.env`):

```bash
# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/bid_workflow
DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20

# Redis
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2

# Object Storage (MinIO/S3)
S3_ENDPOINT_URL=http://localhost:9000
S3_ACCESS_KEY_ID=minioadmin
S3_SECRET_ACCESS_KEY=minioadmin
S3_BUCKET_NAME=bid-documents
S3_REGION=us-east-1

# Authentication
JWT_SECRET_KEY=your-secret-key-here-change-in-production
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60

# Notifications (from docs/03-architecture/technology-decisions.md Decision 1)
MAIL_PROVIDER=alibaba_cloud_directmail
MAIL_API_KEY=your-directmail-api-key
MAIL_FROM_ADDRESS=noreply@example.com
MAIL_FROM_NAME=Bid Workflow System

DINGTALK_APP_KEY=your-dingtalk-app-key
DINGTALK_APP_SECRET=your-dingtalk-app-secret
DINGTALK_AGENT_ID=your-agent-id

# RPA (from docs/03-architecture/technology-decisions.md Decision 5)
RPA_HEADLESS=false  # Set to true in production
RPA_TIMEOUT_MS=30000
SECRETS_MANAGER_TYPE=hashicorp_vault  # or aws_secrets_manager
VAULT_ADDR=http://localhost:8200
VAULT_TOKEN=dev-token

# AI/ML Models (from docs/03-architecture/technology-decisions.md Decision 3)
HF_MODEL_NAME=shibing624/bert4ner-base-chinese
HF_CACHE_DIR=/tmp/huggingface_cache
ML_CONFIDENCE_THRESHOLD=0.85

# Feature Flags
ENABLE_OPPORTUNITY_AGGREGATION=true
ENABLE_RPA_SUBMISSION=false  # Disabled by default in dev
ENABLE_AI_DEADLINE_EXTRACTION=true

# Logging
LOG_LEVEL=INFO  # DEBUG for development
LOG_FORMAT=json  # or text for development
SENTRY_DSN=  # Optional error tracking

# Performance (from engineering constitution Section IV)
DOC_GENERATION_TIMEOUT_SECONDS=30
API_RESPONSE_TIMEOUT_MS=500
CELERY_TASK_TIMEOUT_SECONDS=300
```

**Frontend** (`frontend/.env`):

```bash
# API Configuration
VITE_API_BASE_URL=http://localhost:8000
VITE_WS_URL=ws://localhost:8000/ws  # WebSocket for real-time collaboration

# Feature Flags
VITE_ENABLE_REAL_TIME_COLLABORATION=true
VITE_ENABLE_RPA_MONITORING=false

# Monitoring
VITE_SENTRY_DSN=  # Optional frontend error tracking
```

### 5. Database Setup & Migrations

```bash
# Start PostgreSQL (if not using Docker Compose)
# macOS: brew services start postgresql@14
# Linux: sudo systemctl start postgresql

# Create database
createdb bid_workflow

# Run migrations
cd backend
alembic upgrade head

# Seed initial data (admin user, sample templates, test opportunities)
python scripts/seed_data.py

# Optional: Load sample opportunities from fixtures
python scripts/load_fixtures.py --file fixtures/opportunities_sample.json
```

**Database Schema** (from `docs/03-architecture/data-model/entities.md`):
- 11 core tables: opportunities, subscriptions, bid_projects, document_templates, generated_documents, review_tasks, review_comments, audit_log, users, notifications, subscription_matches
- Full-text search indexes on opportunity titles and agency names
- JSONB columns for flexible metadata storage
- Audit trail with immutable append-only design

---

## Running the Application

### Option 1: Docker Compose (All Services)

```bash
# Start all services in detached mode
docker-compose up -d

# View logs
docker-compose logs -f backend  # Backend API logs
docker-compose logs -f worker   # Celery worker logs
docker-compose logs -f frontend # Frontend dev server logs

# Stop all services
docker-compose down

# Reset all data (WARNING: Destroys all data)
docker-compose down -v
docker-compose up -d
docker-compose exec backend alembic upgrade head
docker-compose exec backend python scripts/seed_data.py
```

### Option 2: Manual Start (Backend + Frontend Separately)

**Terminal 1 - Backend API**:
```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 - Celery Worker** (for async document generation):
```bash
cd backend
source venv/bin/activate
celery -A app.celery_app worker --loglevel=info
```

**Terminal 3 - Celery Beat** (for scheduled opportunity aggregation):
```bash
cd backend
source venv/bin/activate
celery -A app.celery_app beat --loglevel=info
```

**Terminal 4 - Frontend Dev Server**:
```bash
cd frontend
npm run dev
```

**Terminal 5 - WebSocket Server** (for real-time collaboration):
```bash
cd backend
source venv/bin/activate
python -m app.websocket_server
```

---

## Testing

### Backend Tests

```bash
cd backend
source venv/bin/activate

# Run all tests with coverage
pytest --cov=app --cov-report=html --cov-report=term

# Run specific test categories
pytest tests/unit/           # Unit tests (models, validation)
pytest tests/integration/    # Integration tests (API endpoints, database)
pytest tests/e2e/           # E2E tests (RPA submission flows)

# Run tests matching pattern
pytest -k "test_opportunity" -v

# Run with detailed output
pytest -vv --tb=short

# Generate coverage report
open htmlcov/index.html  # macOS
```

**Test Database** (automatically created/dropped):
- Uses `pytest-postgresql` fixture
- Isolated test database per test session
- Automatically applies migrations before tests

### Frontend Tests

```bash
cd frontend

# Run unit tests (Vitest)
npm run test

# Run unit tests with coverage
npm run test:coverage

# Run E2E tests (Playwright)
npm run test:e2e

# Run E2E tests in headed mode (see browser)
npm run test:e2e:headed

# Generate Playwright report
npx playwright show-report
```

### Linting & Formatting

```bash
# Backend
cd backend
black .                    # Format Python code
mypy app/                  # Type checking
ruff check app/            # Fast linting
bandit -r app/             # Security checks

# Frontend
cd frontend
npm run lint               # ESLint
npm run format             # Prettier
npm run type-check         # TypeScript checking
```

---

## API Testing

### Using cURL

```bash
# Health check
curl http://localhost:8000/health

# Login and get JWT token
TOKEN=$(curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"admin123"}' \
  | jq -r '.access_token')

# Get opportunities
curl http://localhost:8000/opportunities \
  -H "Authorization: Bearer $TOKEN"

# Create a subscription
curl -X POST http://localhost:8000/subscriptions \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "keywords": ["construction", "road"],
    "regions": ["shanghai"],
    "budget_min": 1000000,
    "budget_max": 10000000,
    "notification_preference": "both"
  }'

# Generate document (async)
curl -X POST http://localhost:8000/documents/generate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "bid_project_id": "project-uuid-here",
    "template_id": "template-uuid-here",
    "variable_values": {"TENDER_NAME": "Road Construction Project"},
    "selected_modules": ["company_profile", "technical_approach"],
    "file_format": "docx"
  }'
```

### Using Postman

Import the OpenAPI spec for auto-generated requests:

1. Open Postman
2. Import → Link: `http://localhost:8000/openapi.json`
3. Create environment with variable: `baseUrl = http://localhost:8000`
4. Set Authorization → Bearer Token with JWT from `/auth/login`

---

## Development Workflows

### Adding a New API Endpoint

1. **Define route** in `backend/app/api/routes/`
2. **Create schema** in `backend/app/schemas/` (Pydantic models)
3. **Add service logic** in `backend/app/services/`
4. **Write tests** in `tests/integration/api/`
5. **Update OpenAPI spec** (auto-generated by FastAPI)
6. **Run tests**: `pytest tests/integration/api/test_new_endpoint.py`

### Adding a New Database Entity

1. **Create SQLAlchemy model** in `backend/app/models/`
2. **Generate migration**: `alembic revision --autogenerate -m "Add new_entity table"`
3. **Review migration** in `backend/alembic/versions/`
4. **Apply migration**: `alembic upgrade head`
5. **Add seed data** in `backend/scripts/seed_data.py` (optional)
6. **Write model tests** in `tests/unit/models/`

### Adding a New Document Template

1. **Create DOCX template** in Word with `{{VARIABLE_NAME}}` placeholders
2. **Upload to templates/** directory or S3 bucket
3. **Register template** in database:
   ```python
   template = DocumentTemplate(
       name="New Template",
       category="proposal",
       file_path="templates/new_template.docx",
       variables=["TENDER_NAME", "BUDGET", "DEADLINE"],
       content_modules=["company_profile", "technical_approach"]
   )
   ```
4. **Test generation** in `tests/integration/test_document_generation.py`

### Adding a New RPA Playbook

1. **Create playbook** in `backend/app/rpa/playbooks/new_platform.py`
2. **Implement steps**: login → navigate → upload → download → verify
3. **Add platform config** in `backend/app/rpa/config.py`
4. **Write E2E test** with sandbox platform
5. **Add compliance check** (see `docs/04-security-compliance/scraping_policy.md`)

---

## Troubleshooting

### Backend Issues

**Problem**: `ImportError: No module named 'app'`
- **Solution**: Ensure you're in the `backend/` directory and virtual environment is activated
- **Verify**: `which python` should point to `backend/venv/bin/python`

**Problem**: `alembic.util.exc.CommandError: Can't locate revision identified by 'xyz'`
- **Solution**: Reset migrations
  ```bash
  alembic downgrade base
  alembic upgrade head
  ```

**Problem**: Celery tasks not executing
- **Solution**: Check Redis connection and ensure worker is running
  ```bash
  redis-cli ping  # Should return PONG
  celery -A app.celery_app inspect active  # Show active tasks
  ```

**Problem**: Document generation timeout
- **Solution**: Increase timeout in `.env`: `DOC_GENERATION_TIMEOUT_SECONDS=60`
- **Debug**: Check Celery logs for specific error

### Frontend Issues

**Problem**: `CORS error` when calling API
- **Solution**: Ensure backend CORS settings allow `http://localhost:5173`
- **Check**: `backend/app/core/config.py` → `CORS_ORIGINS`

**Problem**: WebSocket connection failed
- **Solution**: Verify WebSocket server is running on port 8000
  ```bash
  curl -i -N -H "Connection: Upgrade" -H "Upgrade: websocket" \
    http://localhost:8000/ws
  ```

**Problem**: Yjs real-time collaboration not syncing
- **Solution**: Clear browser local storage and reload
- **Debug**: Open browser console → Network → WS tab → Check WebSocket messages

### Database Issues

**Problem**: `psycopg2.OperationalError: FATAL: database "bid_workflow" does not exist`
- **Solution**: Create database manually
  ```bash
  createdb bid_workflow
  alembic upgrade head
  ```

**Problem**: Migration conflict (multiple heads)
- **Solution**: Merge migration branches
  ```bash
  alembic merge heads
  alembic upgrade head
  ```

**Problem**: Slow queries on opportunities search
- **Solution**: Check full-text search index exists
  ```sql
  \d opportunities  -- Should show idx_opportunities_fulltext
  ```

### Docker Issues

**Problem**: `Error response from daemon: Conflict. The container name "/backend" is already in use`
- **Solution**: Remove existing container
  ```bash
  docker-compose down
  docker-compose up -d
  ```

**Problem**: Database data persists after `docker-compose down`
- **Solution**: Remove volumes explicitly
  ```bash
  docker-compose down -v  # WARNING: Destroys all data
  ```

**Problem**: MinIO bucket not created
- **Solution**: Create bucket manually
  ```bash
  docker-compose exec minio mc mb local/bid-documents
  ```

---

## Next Steps

After successfully running the local environment:

1. **Review the API Documentation**: Visit http://localhost:8000/docs
2. **Explore Sample Data**: Login with admin credentials and browse opportunities
3. **Run the Test Suite**: Ensure all tests pass before making changes
4. **Read Architecture Docs**: See `docs/03-architecture/` for system design
5. **Check Development Guidelines**: See `docs/07-project/engineering-constitution.md`

**Key Resources**:
- API Specification: `docs/06-delivery/api/openapi-spec.yaml`
- Data Model: `docs/03-architecture/data-model/entities.md`
- Technology Decisions: `docs/03-architecture/technology-decisions.md`
- Implementation Plan: `docs/07-project/implementation-plan.md`

---

## Production Deployment Notes

**NOT for MVP** - For reference only:

- Use managed PostgreSQL (RDS/Cloud SQL) with read replicas
- Deploy Redis Cluster for high availability
- Use managed object storage (S3/OSS) with CDN
- Enable HTTPS with valid certificates
- Set `RPA_HEADLESS=true` for RPA automation
- Configure proper secrets management (Vault/Secrets Manager)
- Enable monitoring (Prometheus + Grafana)
- Set up log aggregation (ELK stack)
- Configure backup strategy (daily DB backups, 30-day retention)

**Environment-Specific Configs**:
- `backend/.env.production` - Production settings
- `frontend/.env.production` - Production build config
- `docker-compose.production.yml` - Production orchestration

---

**Last Updated**: 2025-10-09
**Version**: 1.0.0 (MVP)
**Maintainer**: Development Team
