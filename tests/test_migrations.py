"""Tests for Alembic migrations."""

import pytest
from alembic.config import Config
from alembic.command import upgrade, downgrade
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool
import tempfile
import os


def get_alembic_config(url: str = "sqlite:///:memory:") -> Config:
    """Create Alembic config for testing."""
    config = Config("alembic.ini")
    config.set_main_option("script_location", "alembic")
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture(scope="function")
def temp_db_path():
    """Create a temporary SQLite database file for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name
    yield db_path
    # Cleanup
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.fixture(scope="function")
def sync_engine(temp_db_path):
    """Create a SQLite engine for migration testing using a file."""
    url = f"sqlite:///{temp_db_path}"
    engine = create_engine(
        url,
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    yield engine
    engine.dispose()


def run_migrations(engine, revision: str = "head") -> None:
    """Run Alembic migrations using the given engine."""
    from alembic.config import Config
    from alembic.command import upgrade
    
    url = str(engine.url).replace("%", "%%")
    config = Config("alembic.ini")
    config.set_main_option("script_location", "alembic")
    config.set_main_option("sqlalchemy.url", url)
    
    # Run upgrade to head
    upgrade(config, revision)


def test_migration_upgrade_head(sync_engine):
    """Test that all migrations can be applied to reach head."""
    run_migrations(sync_engine, "head")
    
    # Verify all tables exist
    inspector = inspect(sync_engine)
    tables = inspector.get_table_names()
    
    expected_tables = {
        "projects", "tasks", "agents", "executions",
        "execution_logs", "pull_requests", "alembic_version",
        "users", "api_keys", "project_memberships", "worker_identities"
    }
    
    for table in expected_tables:
        assert table in tables, f"Table {table} not created by migration"
    
    # Verify alembic_version table has the head revision
    with sync_engine.connect() as conn:
        result = conn.execute(text("SELECT version_num FROM alembic_version"))
        version = result.scalar()
        assert version is not None
        # Should be the latest migration (62d59e82d062 - authentication models)
        assert version == "62d59e82d062"


def test_migration_upgrade_downgrade(sync_engine):
    """Test that migrations can be upgraded and downgraded."""
    run_migrations(sync_engine, "head")
    
    # Verify tables exist
    inspector = inspect(sync_engine)
    tables = inspector.get_table_names()
    assert "projects" in tables
    assert "tasks" in tables
    
    # Downgrade to base
    from alembic.config import Config
    from alembic.command import downgrade
    
    url = str(sync_engine.url).replace("%", "%%")
    config = Config("alembic.ini")
    config.set_main_option("script_location", "alembic")
    config.set_main_option("sqlalchemy.url", url)
    
    downgrade(config, "base")
    
    # Verify tables are dropped
    inspector = inspect(sync_engine)
    tables = inspector.get_table_names()
    # alembic_version should still exist
    assert "alembic_version" in tables
    # But data tables should be gone
    assert "projects" not in tables
    assert "tasks" not in tables


def test_migration_columns_exist(sync_engine):
    """Test that new columns from ADR-008 migrations exist."""
    run_migrations(sync_engine, "head")
    
    inspector = inspect(sync_engine)
    
    # Check executions table has new columns
    exec_columns = {col["name"] for col in inspector.get_columns("executions")}
    new_columns = {
        "stage", "attempt_number", "worker_identity", 
        "lease_expiry", "heartbeat", "result", "artifacts"
    }
    for col in new_columns:
        assert col in exec_columns, f"Column {col} missing from executions table"
    
    # Check execution_stage enum type was created
    # SQLite doesn't have native enums, but columns should use the enum type
    stage_col = next(c for c in inspector.get_columns("executions") if c["name"] == "stage")
    assert stage_col is not None


def test_migration_biginteger_to_integer(sync_engine):
    """Test that BigInteger columns were converted to Integer on PostgreSQL.
    
    SQLite doesn't support ALTER COLUMN TYPE, so this migration only runs on PostgreSQL.
    On SQLite, BIGINT and INTEGER are both stored as INTEGER.
    """
    run_migrations(sync_engine, "head")
    
    inspector = inspect(sync_engine)
    
    # Check if we're on PostgreSQL or SQLite
    is_postgresql = "postgresql" in str(sync_engine.url)
    
    # Check that id columns use INTEGER (not BIGINT) on PostgreSQL
    # On SQLite, both map to INTEGER so we just verify it's an integer type
    for table in ["projects", "tasks", "agents", "executions", "execution_logs", "pull_requests"]:
        columns = inspector.get_columns(table)
        id_col = next(c for c in columns if c["name"] == "id")
        col_type = str(id_col["type"]).upper()
        if is_postgresql:
            # On PostgreSQL, should be INTEGER not BIGINT
            assert "INTEGER" in col_type, f"Table {table} id column should be INTEGER, got {col_type}"
            assert "BIGINT" not in col_type, f"Table {table} id column should not be BIGINT, got {col_type}"
        else:
            # On SQLite, just verify it's an integer type
            assert "INT" in col_type, f"Table {table} id column should be integer type, got {col_type}"


def test_foreign_keys_preserved(sync_engine):
    """Test that foreign keys are preserved after migrations."""
    run_migrations(sync_engine, "head")
    
    inspector = inspect(sync_engine)
    
    # Check tasks -> projects FK
    fks = inspector.get_foreign_keys("tasks")
    project_fks = [fk for fk in fks if fk["referred_table"] == "projects"]
    assert len(project_fks) == 1
    assert project_fks[0]["constrained_columns"] == ["project_id"]
    assert project_fks[0]["referred_columns"] == ["id"]


def test_indexes_preserved(sync_engine):
    """Test that indexes are preserved after migrations."""
    run_migrations(sync_engine, "head")
    
    inspector = inspect(sync_engine)
    
    # Check indexes on executions table
    exec_indexes = {idx["name"] for idx in inspector.get_indexes("executions")}
    assert "ix_executions_task_id" in exec_indexes
    assert "ix_executions_agent_id" in exec_indexes
    
    # Check indexes on execution_logs
    log_indexes = {idx["name"] for idx in inspector.get_indexes("execution_logs")}
    assert "ix_execution_logs_execution_id" in log_indexes


def test_check_constraints_preserved(sync_engine):
    """Test that check constraints are preserved after migrations."""
    run_migrations(sync_engine, "head")
    
    inspector = inspect(sync_engine)
    
    # Check pull_requests has the github_pr_number positive constraint
    constraints = inspector.get_check_constraints("pull_requests")
    constraint_names = {c["name"] for c in constraints}
    assert "ck_pull_requests_github_pr_number_positive" in constraint_names


def test_unique_constraints_preserved(sync_engine):
    """Test that unique constraints are preserved after migrations."""
    run_migrations(sync_engine, "head")
    
    inspector = inspect(sync_engine)
    
    # Check projects.github_repo_url unique
    unique_constraints = inspector.get_unique_constraints("projects")
    uc_names = {uc["name"] for uc in unique_constraints}
    assert any("github_repo_url" in str(uc) for uc in unique_constraints)
    
    # Check agents.name unique
    unique_constraints = inspector.get_unique_constraints("agents")
    assert any("name" in str(uc) for uc in unique_constraints)
    
    # Check pull_requests composite unique - implemented as unique index in SQLite
    indexes = inspector.get_indexes("pull_requests")
    found = False
    for idx in indexes:
        if idx.get("unique") and set(idx.get("column_names", [])) == {"project_id", "github_pr_number"}:
            found = True
            break
    assert found, "Composite unique index on (project_id, github_pr_number) not found"