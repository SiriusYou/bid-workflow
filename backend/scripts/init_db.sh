#!/bin/bash
# Database initialization script
# Usage: ./scripts/init_db.sh

set -e

echo "🔧 Initializing bid_workflow database..."

# Database connection parameters (update these based on your local setup)
DB_USER="${POSTGRES_USER:-postgres}"
DB_HOST="${POSTGRES_HOST:-localhost}"
DB_PORT="${POSTGRES_PORT:-5432}"

# Create database if it doesn't exist
echo "📦 Creating database 'bid_workflow'..."
psql -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -d postgres -tc "SELECT 1 FROM pg_database WHERE datname = 'bid_workflow'" | grep -q 1 || \
    psql -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -d postgres -c "CREATE DATABASE bid_workflow"

# Create test database
echo "📦 Creating test database 'bid_workflow_test'..."
psql -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -d postgres -tc "SELECT 1 FROM pg_database WHERE datname = 'bid_workflow_test'" | grep -q 1 || \
    psql -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -d postgres -c "CREATE DATABASE bid_workflow_test"

# Apply schema
echo "🗄️  Applying schema from docs/03-architecture/data-model/schema.sql..."
# Navigate from backend/scripts/ to project root, then to schema file
SCHEMA_PATH="$(cd "$(dirname "$0")/../.." && pwd)/docs/03-architecture/data-model/schema.sql"
psql -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -d bid_workflow -f "$SCHEMA_PATH"

echo "✅ Database initialization complete!"
echo ""
echo "📊 Verify tables created:"
psql -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -d bid_workflow -c "\\dt"
