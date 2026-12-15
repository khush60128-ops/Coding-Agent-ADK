"""Custom MCP server for executing allowlisted shell commands inside workspace/."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer

WORKSPACE_DIR = (Path(__file__).resolve().parent.parent / "workspace").resolve()
WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_COMMANDS = frozenset({
    "python",
    "pytest",
    "pip",
    "node",
    "npm",
    "npx",
})

DISALLOWED_SHELL_TOKENS = ("&&", "||", ";", "|", ">", "<", "`", "$(", "\n", "\r")
COMMAND_TIMEOUT_SECONDS = 60
MAX_OUTPUT_CHARS = 12000

mcp = MCPServer(
    name="coding-agent-shell",
    instructions=(
        "Executes allowlisted local development commands strictly inside the "
        "workspace directory after explicit user confirmation."
    ),
)


def _resolve_workspace_cwd(subdir: str) -> Path:
    """Resolve an optional relative subdirectory strictly inside WORKSPACE_DIR."""
    cleaned = subdir.strip()
    if not cleaned:
        return WORKSPACE_DIR
    candidate = (WORKSPACE_DIR / cleaned).resolve()
    if not candidate.is_relative_to(WORKSPACE_DIR):
        raise ValueError(
            f"Access denied: '{subdir}' resolves outside the workspace directory."
        )
    if not candidate.is_dir():
        raise ValueError(f"Subdirectory does not exist inside workspace: '{subdir}'.")
    return candidate


def _validate_and_build_args(command: str) -> list[str]:
    """Validate command against the allowlist and return safe argv list."""
    raw = command.strip()
    if not raw:
        raise ValueError("Command cannot be empty.")

    for bad in DISALLOWED_SHELL_TOKENS:
        if bad in raw:
            raise ValueError(
                f"Disallowed shell operator '{bad}' detected. "
                "Run one single command at a time without chaining or redirection."
            )

    try:
        tokens = shlex.split(raw, posix=True)
    except ValueError as exc:
        raise ValueError(f"Invalid command syntax: {exc}") from exc

    if not tokens:
        raise ValueError("Command cannot be empty.")

    cmd_name = Path(tokens[0]).stem.lower()
    if cmd_name not in ALLOWED_COMMANDS:
        allowed = ", ".join(sorted(ALLOWED_COMMANDS))
        raise ValueError(
            f"Command '{cmd_name}' is not allowed. Allowed commands: {allowed}."
        )

    if cmd_name == "python":
        return [sys.executable, *tokens[1:]]
    if cmd_name == "pytest":
        return [sys.executable, "-m", "pytest", *tokens[1:]]
    if cmd_name == "pip":
        return [sys.executable, "-m", "pip", *tokens[1:]]

    executable = shutil.which(cmd_name)
    if not executable:
        raise ValueError(f"Executable '{cmd_name}' was not found on PATH.")
    return [executable, *tokens[1:]]


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + "\n... [output truncated]"


@mcp.tool()
def list_allowed_shell_commands() -> str:
    """List the allowed shell commands and workspace path."""
    return (
        f"Workspace directory: {WORKSPACE_DIR}\n"
        f"Allowed commands: {', '.join(sorted(ALLOWED_COMMANDS))}\n"
        "Chaining/redirection operators (&&, ||, ;, |, >, <, `, $() are blocked."
    )


@mcp.tool()
def run_shell_command(command: str, subdir: str = "") -> str:
    """Run an allowlisted shell command inside the workspace directory.

    Args:
        command: Single command to execute (e.g. 'pytest', 'python app.py', 'npm test').
        subdir: Optional relative subdirectory inside workspace/ to run the command in.
    """
    try:
        target_cwd = _resolve_workspace_cwd(subdir)
        argv = _validate_and_build_args(command)
    except ValueError as exc:
        return f"BLOCKED: {exc}"

    env = os.environ.copy()
    try:
        completed = subprocess.run(
            argv,
            cwd=str(target_cwd),
            shell=False,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return f"ERROR: Command timed out after {COMMAND_TIMEOUT_SECONDS} seconds."
    except OSError as exc:
        return f"ERROR: Failed to execute command: {exc}"

    stdout = _truncate(completed.stdout.strip()) if completed.stdout else "(empty)"
    stderr = _truncate(completed.stderr.strip()) if completed.stderr else "(empty)"
    return (
        f"Exit Code: {completed.returncode}\n"
        f"Directory: {target_cwd}\n"
        f"--- STDOUT ---\n{stdout}\n"
        f"--- STDERR ---\n{stderr}"
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
