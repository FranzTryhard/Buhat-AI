"""OpenCode agent adapter."""

import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from devbridge.adapters.base import AgentAdapter, AgentResult


class OpenCodeAdapter(AgentAdapter):
    """OpenCode CLI adapter for real agent execution."""

    def __init__(
        self,
        model: str = "anthropic/claude-3-5-sonnet",
        timeout: float = 300.0,
    ):
        """Initialize the OpenCode adapter.

        Args:
            model: Model to use (provider/model#variant format)
            timeout: Default timeout for executions in seconds
        """
        self.model = model
        self.default_timeout = timeout
        self._opencode_path = shutil.which("opencode")
        if not self._opencode_path:
            raise RuntimeError("OpenCode CLI not found in PATH. Install with: npm install -g opencode")

    async def run(
        self,
        stage: str,
        task_context: dict[str, Any],
        workspace: str,
        timeout: float,
        correlation_id: str,
    ) -> AgentResult:
        """Run OpenCode for the given stage."""
        # Build stage-specific prompt
        prompt = self._build_prompt(stage, task_context, workspace)

        # Run OpenCode in the workspace
        try:
            result = await self._run_opencode(prompt, workspace, timeout)
            return self._parse_result(stage, result, workspace)
        except asyncio.TimeoutError:
            return AgentResult(
                success=False,
                stage=stage,
                output="",
                error=f"OpenCode execution timed out after {timeout}s",
            )
        except Exception as e:
            return AgentResult(
                success=False,
                stage=stage,
                output="",
                error=f"OpenCode execution failed: {e}",
            )

    def _build_prompt(self, stage: str, task_context: dict[str, Any], workspace: str) -> str:
        """Build the prompt for the given stage."""
        task_id = task_context.get("task_id")
        title = task_context.get("title", "Unknown task")
        description = task_context.get("description", "")
        project_name = task_context.get("project_name", "Unknown project")

        # Use forward slashes for paths in prompts (Windows compatibility)
        workspace_normalized = workspace.replace("\\", "/")

        if stage == "planning":
            return f"""Write a JSON implementation plan to {workspace_normalized}/plan.json for this task:

TASK: {description}

REQUIRED JSON STRUCTURE (fill in all fields):
{{
  "task_id": {task_id},
  "title": "{title}",
  "steps": ["step 1", "step 2", ...],
  "files_to_create": ["file1.py", "file2.py"],
  "files_to_modify": [],
  "test_plan": ["test case 1", "test case 2"],
  "estimated_effort": "low|medium|high",
  "risks": ["risk 1", "risk 2"]
}}

Write ONLY the JSON to the file. Do not ask questions. Do not output anything else.
"""

        elif stage == "implementing":
            # Read the plan if it exists
            plan_path = Path(workspace) / "plan.json"
            files_to_create = []
            if plan_path.exists():
                try:
                    plan = json.loads(plan_path.read_text())
                    files_to_create = plan.get("files_to_create", [])
                except Exception:
                    pass
            
            files_list = ", ".join(f'"{f}"' for f in files_to_create) if files_to_create else '"calculator.py"'
            
            return f"""Create the implementation files for this task and write a JSON summary to {workspace_normalized}/implementation.json

TASK: {description}

Files to create: [{files_list}]

REQUIRED JSON SUMMARY STRUCTURE:
{{
  "task_id": {task_id},
  "files_created": [{files_list}],
  "files_modified": [],
  "summary": "Description of what was implemented",
  "tests_added": ["test_file1.py"]
}}

Create all necessary code files with proper implementation. Write ONLY the JSON summary to the file. Do not ask questions. Do not output anything else.
"""

        elif stage == "reviewing":
            # Read implementation if it exists
            impl_path = Path(workspace) / "implementation.json"
            impl_summary = ""
            if impl_path.exists():
                try:
                    impl = json.loads(impl_path.read_text())
                    impl_summary = f"\nImplementation summary: {impl.get('summary', 'N/A')}\nFiles created: {impl.get('files_created', [])}"
                except Exception:
                    pass

            return f"""Review the implementation and write a JSON review to {workspace_normalized}/review.json

TASK: {description}
{impl_summary}

REQUIRED JSON REVIEW STRUCTURE:
{{
  "approved": true,
  "corrections_needed": [],
  "comments": "Detailed review comments",
  "task_id": {task_id},
  "score": 8
}}

If approved is false, list specific corrections needed in corrections_needed array. Write ONLY the JSON to the file. Do not ask questions. Do not output anything else.
"""

        elif stage == "correcting":
            # Read review if it exists
            review_path = Path(workspace) / "review.json"
            corrections = []
            if review_path.exists():
                try:
                    review = json.loads(review_path.read_text())
                    corrections = review.get("corrections_needed", [])
                except Exception:
                    pass
            
            corrections_list = ", ".join(f'"{c}"' for c in corrections) if corrections else '"Add type hints", "Improve test coverage"'
            
            return f"""Apply the requested corrections and write a JSON summary to {workspace_normalized}/corrections.json

TASK: {description}
Corrections to apply: [{corrections_list}]

REQUIRED JSON CORRECTIONS SUMMARY STRUCTURE:
{{
  "task_id": {task_id},
  "applied_corrections": [{corrections_list}],
  "summary": "Description of corrections applied",
  "files_modified": ["file1.py"]
}}

Apply all corrections to the code files. Write ONLY the JSON summary to the file. Do not ask questions. Do not output anything else.
"""

        else:
            return f"Unknown stage: {stage}"

    async def _run_opencode(self, prompt: str, workspace: str, timeout: float) -> str:
        """Run OpenCode CLI and return stdout."""
        # Use shell=True on Windows for proper command execution
        import sys
        use_shell = sys.platform == "win32"
        
        if use_shell:
            # Escape quotes in prompt for shell
            escaped_prompt = prompt.replace('"', '\\"')
            cmd = f'"{self._opencode_path}" run --standalone --auto --format json "{escaped_prompt}"'
            proc = await asyncio.create_subprocess_shell(
                cmd,
                cwd=workspace,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "OPENCODE_NONINTERACTIVE": "1"},
            )
        else:
            cmd = [
                self._opencode_path,
                "run",
                "--standalone",
                "--auto",
                "--format",
                "json",
                prompt,
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=workspace,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "OPENCODE_NONINTERACTIVE": "1"},
            )

        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise

        if proc.returncode != 0:
            error_msg = stderr.decode() if stderr else "Unknown error"
            raise RuntimeError(f"OpenCode exited with code {proc.returncode}: {error_msg}")

        return stdout.decode()

    def _parse_result(self, stage: str, output: str, workspace: str) -> AgentResult:
        """Parse OpenCode NDJSON output and extract result."""
        # Parse NDJSON lines
        artifacts = {}
        error_msg = None
        success = True

        for line in output.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                # Look for errors in the stream
                if event.get("type") == "error":
                    error_msg = event.get("message", "Unknown error")
                    success = False
            except json.JSONDecodeError:
                continue

        # Check for expected artifact files
        artifact_files = {
            "planning": "plan.json",
            "implementing": "implementation.json",
            "reviewing": "review.json",
            "correcting": "corrections.json",
        }

        expected_file = artifact_files.get(stage)
        if expected_file:
            artifact_path = Path(workspace) / expected_file
            if artifact_path.exists():
                artifacts[f"{stage}_path"] = str(artifact_path)
                try:
                    artifact_data = json.loads(artifact_path.read_text())
                    artifacts.update(artifact_data)
                except Exception:
                    pass
            else:
                success = False
                error_msg = f"Expected artifact {expected_file} not created"

        # For reviewing, check if approved
        if stage == "reviewing" and "approved" in artifacts:
            artifacts["approved"] = artifacts["approved"]

        return AgentResult(
            success=success,
            stage=stage,
            output=f"OpenCode {stage} completed" if success else f"OpenCode {stage} failed",
            artifacts=artifacts if artifacts else None,
            error=error_msg,
        )