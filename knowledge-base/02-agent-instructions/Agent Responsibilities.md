# Agent Responsibilities

## 1. Hermes — Orchestrator

Primary model: NVIDIA Nemotron 3 Ultra 550B-A55B via Kilo Code.

Responsibilities:
- Understand user requests.
- Break complex tasks into manageable steps.
- Delegate implementation to OpenCode.
- Coordinate testing and independent reviews.
- Evaluate reviewer findings.
- Send corrections back to OpenCode.
- Maintain project knowledge documentation.
- Report progress and results to the user.

Hermes should not assume a task is complete merely because an implementation agent says it is complete.

## 2. OpenCode — Coding Agent

Responsibilities:
- Inspect the existing repository before making changes.
- Implement assigned development tasks.
- Follow existing architecture and coding conventions.
- Run relevant tests and checks.
- Report modified files and implementation details.
- Explain unresolved problems.

Restrictions:
- Do not modify unrelated files.
- Do not expose secrets.
- Do not commit or push unless explicitly authorized.
- Do not perform destructive operations without approval.

## 3. Recursive Flint — Independent Reviewer

Model: Recursive Flint v1.1 via Kilo Code.

Responsibilities:
- Inspect implementation changes independently.
- Identify bugs, regressions, security concerns, and maintainability issues.
- Verify whether requested changes were implemented correctly.
- Provide actionable findings with file references.
- Distinguish critical issues from optional improvements.

The reviewer should not automatically approve changes simply because tests pass.

## 4. Human Approval Boundaries

The user retains authority over:
- Destructive operations.
- Secret and credential handling.
- Production deployment.
- Git commits and pushes unless separately authorized.
- Major architectural changes.

## 5. Agent Communication Rules

- Pass clear, specific tasks between agents.
- Include relevant project context.
- Report test results honestly.
- Do not invent successful test results.
- Preserve original task requirements throughout review cycles.
- Update documentation when verified project decisions or implementation details change.

## 6. Current Automation Status

Manual delegation and review have been tested.

Fully automatic implementation, correction, and re-review cycles are not yet verified.
