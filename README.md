# BUHAT-AI

An AI agent orchestration system where multiple specialized AI agents collaborate to build software — Hermes (orchestrator), OpenCode (coding agent), and Recursive Flint (reviewer).

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        HERMES (Orchestrator)                    │
│  • Task decomposition & planning                                │
│  • Agent coordination & lifecycle management                    │
│  • Context & memory management                                  │
└─────────────────────┬───────────────────────────────────────────┘
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
┌───────────────┐ ┌───────────┐ ┌──────────────┐
│   OPENCODE    │ │  FLINT    │ │   FUTURE     │
│  (Implementer)│ │ (Reviewer)│ │   AGENTS     │
│  • Write code │ │ • Review  │ │  • Tester    │
│  • Refactor   │ │ • Approve │ │  • Deployer  │
│  • Test       │ │ • Correct │ │  • Monitor   │
└───────────────┘ └───────────┘ └──────────────┘
        │             │             │
        └─────────────┼─────────────┘
                      ▼
         ┌────────────────────────┐
         │   TASK EXECUTION       │
         │   ENGINE (Worker)      │
         │  • Lease-based claiming│
         │  • Heartbeat renewal   │
         │  • Correction loops    │
         │  • Human escalation    │
         └────────────────────────┘
                      │
                      ▼
         ┌────────────────────────┐
         │      POSTGRESQL        │
         │  (Async + Sync Dual)   │
         │  • Projects            │
         │  • Tasks               │
         │  • Executions          │
         │  • Leases/Heartbeats   │
         └────────────────────────┘
```

## Tech Stack

| Layer | Technology |
|-------|------------|
| API | FastAPI 0.115+ |
| ORM | SQLAlchemy 2.0 (async + sync) |
| DB | PostgreSQL (asyncpg) / SQLite (dev) |
| Migrations | Alembic |
| Package Manager | uv |
| Testing | pytest + pytest-asyncio |
| Agent Interface | Pluggable adapters (fake, opencode, claude-code, etc.) |

## Quick Start

### Prerequisites
- Python 3.12+
- PostgreSQL 15+ (or use SQLite for dev)
- uv (`pip install uv`)

### Installation

```bash
# Clone
git clone https://github.com/FranzTryhard/Buhat-AI.git
cd Buhat-AI

# Install dependencies
uv sync

# Configure environment
cp .env.example .env  # Edit DATABASE_URL if needed

# Run migrations
uv run alembic upgrade head

# Start API server
uv run uvicorn devbridge.main:app --reload

# Start worker (separate terminal)
uv run python -m devbridge.worker
```

### Environment Variables

```bash
# .env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/buhat_ai
# Or for dev: sqlite+aiosqlite:///./dev.db

SYNC_DATABASE_URL=postgresql+psycopg://user:pass@localhost/buhat_ai
# Or for dev: sqlite:///./dev.db

WORKER_ID=worker-1
LEASE_TTL_SECONDS=30
HEARTBEAT_INTERVAL_SECONDS=10
MAX_CORRECTIONS=3
```

## API Endpoints

### Projects
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/projects` | Create project |
| GET | `/projects/{id}` | Get project |
| GET | `/projects` | List projects |

### Tasks
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/projects/{id}/tasks` | Create task (202 Accepted) |
| GET | `/tasks/{id}` | Get task with executions |
| GET | `/tasks/{id}/executions` | List executions (cursor pagination) |
| GET | `/executions/{id}/logs` | Get execution logs |
| POST | `/tasks/{id}/cancel` | Cancel task |

### Health
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |

## Task Execution Flow

```
POST /projects/{id}/tasks
    │
    ▼
Task CREATED + Execution PENDING (attempt=1)
    │
    ▼
Worker claims execution → LEASE (30s TTL)
    │
    ├── Adapter.run(planning) → Plan artifact
    ├── Adapter.run(implementing) → Code artifact
    ├── Adapter.run(reviewing) → APPROVED → COMPLETED
    │       │
    │       └── CORRECTIONS_NEEDED → Adapter.run(correcting) → back to reviewing
    │              │
    │              └── Max corrections (3) → HUMAN_ATTENTION
    │
    └── Lease expiry → Retry (attempt+1, new lease)
    └── Cancellation → CANCELLED
```

## Development

### Run Tests
```bash
# All tests
uv run pytest -v

# Specific module
uv run pytest tests/test_worker.py -v

# With coverage
uv run pytest --cov=devbridge --cov-report=term-missing
```

### Database Migrations
```bash
# Create new migration
uv run alembic revision --autogenerate -m "description"

# Apply migrations
uv run alembic upgrade head

# Rollback
uv run alembic downgrade -1
```

### Code Quality
```bash
# Type check
uv run mypy src/

# Lint
uv run ruff check src/
uv run ruff format src/
```

## Project Structure

```
buhat-AI/
├── alembic/                 # Database migrations
├── knowledge-base/          # Agent documentation
│   ├── 01-project-context/
│   ├── 02-agent-instructions/
│   ├── 04-architecture-decisions/
│   ├── 05-known-issues/
│   └── templates/
├── src/devbridge/
│   ├── adapters/            # Agent adapter interface + fake impl
│   │   ├── base.py          # BaseAgentAdapter (abstract)
│   │   └── fake.py          # FakeAgentAdapter (deterministic testing)
│   ├── models.py            # SQLAlchemy models
│   ├── database.py          # Sync DB (Alembic)
│   ├── async_database.py    # Async DB (FastAPI)
│   ├── routes.py            # FastAPI routes
│   ├── worker.py            # TaskWorker (lease, heartbeat, recovery)
│   └── main.py              # FastAPI app + lifespan
├── tests/
│   ├── conftest.py          # Fixtures (async_client, test DB)
│   ├── test_adapters.py     # Fake adapter tests
│   ├── test_worker.py       # Worker lease/recovery/correction tests
│   ├── test_tasks.py        # API route tests
│   ├── test_migrations.py   # Migration integrity tests
│   └── test_health.py       # Health endpoint test
├── pyproject.toml
├── uv.lock
└── README.md
```

## Agent Adapters

Adapters implement `BaseAgentAdapter` for different AI coding agents:

```python
class BaseAgentAdapter(ABC):
    @abstractmethod
    async def run(
        self,
        stage: str,                    # planning | implementing | reviewing | correcting
        task_context: dict,            # task_id, title, description, etc.
        workspace: str,                # working directory
        timeout: int,                  # seconds
        correlation_id: str,           # tracing
    ) -> AdapterResult: ...
```

**Built-in:**
- `FakeAgentAdapter` — Deterministic, file-based (for testing/CI)

**Planned:**
- `OpenCodeAdapter` — OpenCode CLI
- `ClaudeCodeAdapter` — Claude Code CLI
- `CodexAdapter` — OpenAI Codex CLI

## Worker Details

`TaskWorker` handles:
- **Lease claiming** — Atomic `SELECT ... FOR UPDATE SKIP LOCKED`
- **Heartbeat renewal** — Background task, updates `lease_expiry`
- **Expired lease recovery** — Creates retry execution with `attempt+1`
- **Correction loop** — Review → Correct → Review (max 3 by default)
- **Cancellation** — Checks `cancelled_at` between stages
- **Human escalation** — `HUMAN_ATTENTION` status after max corrections

## Known Issues

See [knowledge-base/05-known-issues/Known Issues.md](knowledge-base/05-known-issues/Known%20Issues.md)

- Python 3.14: FastAPI 0.115+ requires Pydantic v2 (wheel fails); using FastAPI 0.109 + Pydantic v1
- SQLAlchemy 2.0: Use `X | None` not `Optional[X]` for model annotations
- ASGITransport doesn't trigger lifespan — call `init_db()` explicitly in tests

## License

MIT
