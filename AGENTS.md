\# BUHAT-AI — Agent Instructions



These instructions apply to AI coding agents working inside this repository.



\## 1. Before Starting Any Task



1\. Read `knowledge-base/Home.md`.

2\. Read `knowledge-base/01-project-context/Project Overview.md`.

3\. Read `knowledge-base/02-agent-instructions/Agent Responsibilities.md`.

4\. Review `knowledge-base/05-known-issues/Known Issues.md` when the task involves existing issues.

5\. Review relevant architecture decisions before changing system design.

6\. Inspect the actual codebase before modifying files.



Do not assume that a planned feature has already been implemented.



\## 2. During Development



1\. Understand the existing implementation before making changes.

2\. Follow the current project architecture and established conventions.

3\. Make small, focused changes related to the assigned task.

4\. Avoid unrelated refactoring.

5\. Preserve existing working functionality.

6\. Never expose, copy, or document API keys, passwords, tokens, or other secrets.

7\. Do not modify environment files unless explicitly required and authorized.



\## 3. Testing and Verification



1\. Run relevant tests after making changes.

2\. Check for regressions in affected functionality.

3\. Report commands executed and their actual results.

4\. Never claim that a test passed if it was not executed.

5\. Clearly identify unverified behavior.



\## 4. Independent Code Review



1\. Code changes should undergo independent review.

2\. The reviewer must inspect the actual changes rather than relying only on the implementer's summary.

3\. Report findings with severity and affected files.

4\. Required corrections must be implemented and reviewed again.

5\. Do not treat an implementation as approved merely because the coding agent reports success.



\## 5. Knowledge Base Maintenance



When a task changes verified project behavior, architecture, or development status:



\- Update `Project Overview.md` if the documented project state changes.

\- Update `Development Log.md` with significant completed work.

\- Create an Architecture Decision Record when an important architectural decision is accepted.

\- Update `Known Issues.md` when issues are discovered, changed, or resolved.

\- Use the corresponding templates inside `knowledge-base/templates/`.



Do not create unnecessary documentation for trivial changes.



\## 6. Safety and Approval Boundaries



Do not perform these actions without explicit user approval:



\- Delete important project files or directories.

\- Expose or transmit secrets or credentials.

\- Modify production systems or deploy applications.

\- Push commits to remote repositories.

\- Commit changes when approval has not been granted.

\- Perform destructive database operations.



\## 7. Final Task Report



After completing a task, report:



1\. Summary of changes.

2\. Files created or modified.

3\. Tests and verification results.

4\. Independent review findings.

5\. Remaining issues or limitations.

6\. Documentation updated.



\## 8. Accuracy Rules



\- Distinguish verified facts from assumptions.

\- Never invent test results or implementation details.

\- Ask for clarification when requirements are ambiguous.

\- Report blockers instead of silently working around them.

