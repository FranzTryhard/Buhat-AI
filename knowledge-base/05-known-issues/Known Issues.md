# BUHAT-AI Known Issues

A record of verified bugs, limitations, and unresolved development concerns.

## Current Issues

### KI-001: Backend Application Partially Implemented

**Status:** Open  
**Priority:** High

**Description:**

The FastAPI application with `/health` endpoint and a script-based CLI entry point (launching uvicorn) are implemented. However, the agent execution engine and GitHub integration remain missing.

**Missing functionality:**
- Agent execution engine.
- GitHub integration (schema only; no client/handler code).
- Full CLI (Typer-based commands not implemented).
- Additional API routes beyond `/health`.

**Next action:**

Implement the agent execution engine and GitHub integration before expanding the orchestration functionality.

### KI-002: Automated Agent Workflow Not Yet Implemented

**Status:** Open  
**Priority:** High

**Description:**

Manual implementation and independent code review have been tested through Hermes, OpenCode, and Recursive Flint.

However, the complete automatic implementation, correction, and re-review cycle has not yet been verified.

**Next action:**

Establish reliable task delegation, review triggering, correction handling, and completion reporting.

## Issue Management Rules

- Record only verified issues.
- Include reproduction steps when applicable.
- Assign priority based on impact.
- Update issue status when resolved.
- Do not delete resolved issues; preserve their history.
- Do not treat optional improvements as bugs.
