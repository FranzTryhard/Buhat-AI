# BUHAT-AI — Project Overview

## 1. Project Purpose

BUHAT-AI is an AI agent orchestration system designed to coordinate specialized AI agents to perform software development tasks.

Its goal is to let a user submit a development task to an orchestrator, which delegates implementation, testing, and code review to specialized agents.

## 2. Current Technology Stack

| Component | Technology |
|---|---|
| Language | Python |
| Backend framework | FastAPI (implemented: /health endpoint) |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Dependency management | uv |
| Coding agent | OpenCode |
| Orchestrator | Hermes Agent |
| Primary model | NVIDIA Nemotron 3 Ultra 550B-A55B via Kilo Code |
| Review model | Recursive Flint v1.1 via Kilo Code |
| Version control | Git |

Note: Planned technologies are not necessarily implemented.

**Python version:** `pyproject.toml` specifies `>=3.14` (likely a typo; Python 3.14.7 verified locally).

## 3. Intended Agent Workflow

1. User submits a development task.
2. Hermes analyzes the task and creates an execution plan.
3. OpenCode implements the requested changes.
4. OpenCode runs relevant tests and reports results.
5. Recursive Flint independently reviews the implementation.
6. Hermes evaluates the review findings.
7. If changes are required, Hermes delegates corrections to OpenCode.
8. The implementation is reviewed again.
9. Hermes reports the final result to the user.

## 4. Current Development Status

- Initial Python backend project structure exists.
- SQLAlchemy models and database configuration exist.
- Alembic migration infrastructure exists.
- PostgreSQL connectivity has been verified.
- Git repository initialized.
- Initial baseline commit created.
- Hermes and OpenCode have been configured for manual delegation.
- Recursive Flint has been configured as the review subagent.
- A manual implementation and review cycle has been tested.
- **FastAPI application implemented** with `/health` endpoint.
- **CLI partially implemented**: only script entry point launching uvicorn server (no Typer CLI).
- **Agent execution engine: MISSING** (not implemented).
- **GitHub API integration/webhooks: MISSING** (schema only, no client/handler code).
- **Automated implementation/review cycles: NOT FULLY AUTOMATED / NOT YET VERIFIED**.
- **README.md: EMPTY** (0 lines, 0 bytes)

**Project naming distinction:** BUHAT-AI (project) vs `devbridge` (Python package) — preserve this distinction.

## 5. Current Git Baseline

- Branch: main
- Commit: 3da77b3
- Commit message: chore: establish BUHAT-AI project baseline

## 6. Important Development Principles

- Preserve existing working functionality.
- Inspect before modifying.
- Make small, controlled changes.
- Run relevant tests after implementation.
- Require independent review for code changes.
- Never expose secrets or credentials.
- Never commit without an intentional decision.
- Document important architectural changes.

## 7. Documentation Accuracy

This document describes the known project state as of December 10, 2026.

Update it when verified implementation changes make any information outdated.
Do not describe planned features as completed features.
