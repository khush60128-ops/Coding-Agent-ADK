"""Coding Agent with GitHub (Streamable HTTP), Filesystem, and Shell MCP tools."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents.llm_agent import Agent
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.mcp_tool import (
    McpToolset,
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)
from mcp import StdioServerParameters

AGENT_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = (AGENT_DIR / "workspace").resolve()
SHELL_SERVER_PATH = (AGENT_DIR / "server" / "shell_server.py").resolve()

WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv(AGENT_DIR / ".env")

GITHUB_MCP_URL = "https://api.githubcopilot.com/mcp/"

# Scoped GitHub MCP toolsets: read-only vs. confirmation-gated write.
ALLOWED_GITHUB_READ_TOOLS = frozenset({
    "get_me",
    "get_file_contents",
    "list_branches",
    "search_repositories",
})

ALLOWED_GITHUB_WRITE_TOOLS = frozenset({
    "create_or_update_file",
    "push_files",
})


def _github_read_filter(tool: BaseTool, _readonly_context=None) -> bool:
    """Expose only selected read-only GitHub MCP tools."""
    return tool.name in ALLOWED_GITHUB_READ_TOOLS


def _github_write_filter(tool: BaseTool, _readonly_context=None) -> bool:
    """Expose only selected write GitHub MCP tools."""
    return tool.name in ALLOWED_GITHUB_WRITE_TOOLS


def _github_headers() -> dict[str, str]:
    token = os.getenv("GITHUB_PERSONAL_ACCESS_TOKEN", "").strip()
    if not token:
        return {}
    return {"Authorization": f"Bearer {token}"}


github_read_toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url=GITHUB_MCP_URL,
        headers=_github_headers(),
        timeout=30.0,
    ),
    tool_filter=_github_read_filter,
    tool_name_prefix="github_read",
)

github_write_toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url=GITHUB_MCP_URL,
        headers=_github_headers(),
        timeout=30.0,
    ),
    tool_filter=_github_write_filter,
    require_confirmation=True,
    tool_name_prefix="github_write",
)

filesystem_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=shutil.which("npx") or "npx",
            args=[
                "-y",
                "@modelcontextprotocol/server-filesystem",
                str(WORKSPACE_DIR),
            ],
        ),
        timeout=30.0,
    ),
    tool_name_prefix="fs",
)

shell_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[str(SHELL_SERVER_PATH)],
        ),
        timeout=30.0,
    ),
    require_confirmation=True,
    tool_name_prefix="shell",
)

CODING_AGENT_INSTRUCTION = f"""You are a focused Coding Agent with access to three scoped MCP toolsets:

1. **Filesystem (`fs_*`)**:
   - Strictly scoped to the local workspace directory: `{WORKSPACE_DIR}`.
   - Never attempt to read, write, or reference files outside `{WORKSPACE_DIR}`.

2. **Local Shell (`shell_*`)**:
   - Runs ONLY allowlisted local runtime/test commands (`python`, `pytest`, `pip`, `node`, `npm`, `npx`) inside `{WORKSPACE_DIR}`. `git` is NOT allowed in the shell.
   - Tool confirmation is enforced automatically by ADK (`require_confirmation=True`), so call `shell_run_shell_command` with the single command when needed and never attempt chained commands (`&&`, `||`, `;`, `|`).

3. **GitHub Read (`github_read_*`) & GitHub Write (`github_write_*`)**:
   - `github_read_*` provides read-only access (`get_me`, `get_file_contents`, `list_branches`, `search_repositories`).
   - `github_write_*` provides file write/update/push access (`create_or_update_file`, `push_files`) and requires ADK user confirmation (`require_confirmation=True`).
   - When the user asks about "my repositories" without specifying a username, call `github_read_get_me` first to get their GitHub username, then query with that username.
   - Use `github_read_*` / `github_write_*` exclusively for all GitHub operations (do not use shell commands for git/GitHub).
   - If GitHub tools fail due to missing authentication, remind the user to set `GITHUB_PERSONAL_ACCESS_TOKEN` in `coding_agent/.env`.

Be concise, verify changes with tests when appropriate, and always keep code operations safe.
"""

root_agent = Agent(
    model="gemini-3.5-flash",
    name="coding_agent",
    description=(
        "Coding agent with scoped GitHub (Streamable HTTP), local workspace "
        "filesystem, and confirmation-gated shell MCP tools."
    ),
    instruction=CODING_AGENT_INSTRUCTION,
    tools=[
        github_read_toolset,
        github_write_toolset,
        filesystem_toolset,
        shell_toolset,
    ],
)
