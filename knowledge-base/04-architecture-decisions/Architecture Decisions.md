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
