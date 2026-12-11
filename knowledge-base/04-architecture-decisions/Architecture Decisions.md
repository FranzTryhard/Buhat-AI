# BUHAT-AI Architecture Decisions

A record of important technical and architectural decisions.

## ADR-001: Python Backend

**Status:** Accepted

**Decision:** Use Python as the primary backend language.

**Reason:**
- Strong ecosystem for AI and agent development.
- Integrates with AI frameworks and APIs.
- Suitable for backend services and orchestration.

## ADR-002: PostgreSQL Database

**Status:** Accepted

**Decision:** Use PostgreSQL as the primary relational database.

**Reason:**
- Reliable relational data storage.
- Supports structured relationships between projects, tasks, executions, and agents.
- Works with SQLAlchemy.

## ADR-003: SQLAlchemy and Alembic

**Status:** Accepted

**Decision:** Use SQLAlchemy for database interaction and Alembic for schema migrations.

**Reason:**
- Centralized database models.
- Structured schema management.
- Easier database evolution.

## ADR-004: Hermes as Orchestrator

**Status:** Accepted for initial setup

**Decision:** Use Hermes Agent to coordinate specialized AI agents.

**Reason:**
- Provides an existing agent orchestration environment.
- Can delegate tasks to coding tools.
- Supports auxiliary agents and review workflows.

## ADR-005: OpenCode as Coding Agent

**Status:** Accepted for initial setup

**Decision:** Use OpenCode for repository inspection, implementation, and testing.

**Reason:**
- Provides coding-agent capabilities.
- Can work directly with the BUHAT-AI repository.
- Can be invoked through Hermes using its installed skill.

## ADR-006: Git for Version Control

**Status:** Accepted

**Decision:** Use Git to track project changes and establish recovery points.

**Rules:**
- Keep meaningful commits.
- Review changes before committing.
- Never include secrets or local environment files.
- Do not push without authorization.

## ADR-007: Markdown Knowledge Base

**Status:** Accepted

**Decision:** Use Markdown files organized in an Obsidian-compatible vault.

**Reason:**
- Human-readable documentation.
- Easy for coding agents to inspect.
- Version-controlled alongside the project.
- No dependency on a proprietary database format.

## Future Decisions

New architectural decisions must be documented with:
- Decision title.
- Status.
- Context.
- Chosen approach.
- Reasoning.
- Consequences and trade-offs.

Do not treat proposed technologies as accepted decisions until explicitly confirmed.

## ADR-008: Agent Execution Workflow

**Status:** Accepted
**Date:** 2026-12-10

### Context
BUHAT-AI has a FastAPI health endpoint, PostgreSQL-backed SQLAlchemy models, an initial test suite, and documented agent roles. The task execution engine is not implemented. Manual coordination through Hermes, OpenCode, and Recursive Flint has been tested.

The workflow must preserve execution history, recover from worker restarts, isolate repository changes, and keep high-impact Git actions under user control.

### Decision
Use a PostgreSQL-backed task queue and a separate worker process. FastAPI accepts tasks and reports status. The worker executes queued stages outside request handlers. Start with one worker; use transactional claiming that can safely support multiple workers later.

Keep PostgreSQL as the source of truth for tasks and executions. Do not add a message broker in the first version.

### Workflow
1. The API validates a request and stores a Task with its first queued Execution in one transaction, then returns 202 Accepted.
2. The worker claims the execution, records a lease and heartbeat, and creates a task-specific Git worktree.
3. Hermes coordinates the plan and agent roles.
4. OpenCode implements the task and runs relevant tests in the worktree.
5. Recursive Flint reviews the exact diff in read-only mode.
6. If changes are required, create a new OpenCode execution attempt with the findings, then request another independent review. Limit correction rounds to two by default, configurable.
7. After tests pass and the reviewer approves, complete the task and preserve the worktree and report for human inspection. If clarification is required or correction rounds are exhausted, move the task to a human-attention state.

Each plan, implementation, review, and correction attempt is a separate Execution linked to the same Task. Preserve old attempts instead of overwriting them.

### Persistence and recovery
Extend Execution with a stage, attempt number, worker identity, lease expiry, heartbeat, and structured result or artifact references. Keep ExecutionLog append-only for progress events. Redact credentials and do not store secrets in prompts, agent configuration, logs, or result payloads.

Use at-least-once execution semantics. If a worker lease expires, mark the attempt interrupted and start a new attempt only after checking whether the external agent run can be resumed safely. Use task, stage, and attempt identifiers for idempotency and correlation.

### Workspace and Git safety
Resolve each Project to a repository path relative to a server-configured workspace root. Never accept arbitrary filesystem paths from task input. Run work in a dedicated worktree and retain the diff for review.

Do not commit, push, merge, deploy, or delete user data automatically. Those actions require explicit user approval. Keep GitHub API and pull-request automation out of the first implementation slice.

### API surface
- POST /projects/{project_id}/tasks creates a task and queues its first execution.
- GET /tasks/{task_id} returns task status, latest stage, and summary.
- GET /tasks/{task_id}/executions returns stage attempts and results.
- GET /executions/{execution_id}/logs returns ordered progress events with cursor pagination.
- POST /tasks/{task_id}/cancel requests cancellation and records the outcome.

Keep /health as the service-health endpoint. Run schema migrations through Alembic before service startup; do not create production tables from FastAPI lifespan startup.

### Agent adapter
Define an asynchronous adapter that accepts a stage, task context, workspace, timeout, and correlation ID, then returns a structured result and artifact references. Build a deterministic fake adapter first.

Before connecting live agents, verify the supported non-interactive invocation and result-capture interface of the installed Hermes/OpenCode setup. Do not depend on terminal UI scraping.

### Implementation order
1. Build the task state machine, transactional queue, worker, and a fake adapter. Include the minimum task creation and status API needed for an end-to-end local flow.
2. Add execution history, logs, cancellation, lease recovery, and correction-loop handling.
3. Add the isolated worktree manager and connect the live Hermes adapter after its interface is verified.
4. Add GitHub and pull-request automation as a later decision.

### Verification
Test atomic task creation, exclusive execution claims, lease recovery without losing prior attempts, success/failure/timeout/cancellation states, correction limits, and worktree path boundaries. Tests must use fake agents and must not commit, push, merge, or invoke real agents.

### Consequences
- PostgreSQL remains the durable source of task and execution state.
- Stage history makes retries and review cycles auditable.
- A worker keeps long agent runs out of API requests.
- A fake adapter and stable interface reduce coupling to a particular agent CLI.
- GitHub automation and multiple workers can be added later without changing the user-visible task lifecycle.
