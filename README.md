# Coding Agent (Google ADK + MCP)

A scoped coding assistant built with **Google Agent Development Kit (ADK)** and **Model Context Protocol (MCP)**. It separates local workspace operations, confirmation-gated shell execution, and read/write GitHub actions into distinct, least-privilege MCP toolsets.

## Capabilities & Architecture

The agent (`coding_agent` in `agent.py`) connects to four MCP toolsets:

| Toolset | Prefix | Transport | Scope / Guardrails | Confirmation |
| :--- | :--- | :--- | :--- | :--- |
| **GitHub Read** | `github_read_*` | Streamable HTTP (`api.githubcopilot.com/mcp/`) | `get_me`, `get_file_contents`, `list_branches`, `search_repositories` | No |
| **GitHub Write** | `github_write_*` | Streamable HTTP (`api.githubcopilot.com/mcp/`) | `create_or_update_file`, `push_files` | Yes (`require_confirmation=True`) |
| **Local Filesystem** | `fs_*` | `stdio` (`@modelcontextprotocol/server-filesystem`) | Strictly restricted to `workspace/` | No |
| **Local Shell** | `shell_*` | `stdio` (`server/shell_server.py`) | Allowlisted: `python`, `pytest`, `pip`, `node`, `npm`, `npx` inside `workspace/` | Yes (`require_confirmation=True`) |

### Key Safety & Design Choices

1. **Split GitHub Read vs. Write Toolsets (`agent.py`)**
   - Uses `McpToolset` with `StreamableHTTPConnectionParams` and a `GITHUB_PERSONAL_ACCESS_TOKEN` Bearer header.
   - `ALLOWED_GITHUB_READ_TOOLS` and `ALLOWED_GITHUB_WRITE_TOOLS` filter the remote GitHub MCP server's tools so only the required actions are exposed.
   - Write actions (`create_or_update_file`, `push_files`) require ADK's interactive confirmation dialog before executing.

2. **Workspace-Scoped Filesystem (`agent.py`)**
   - Runs `@modelcontextprotocol/server-filesystem` via `npx` with `workspace/` as the sole allowed directory, preventing reads or writes anywhere outside `coding_agent/workspace/`.

3. **Custom Allowlisted Shell MCP Server (`server/shell_server.py`)**
   - Built with `MCPServer` (`mcp` 2.x) over `stdio`.
   - Exposes two tools: `list_allowed_shell_commands` and `run_shell_command`.
   - Enforces `cwd` inside `workspace/` (blocking `../` traversal), blocks shell chaining/redirection operators (`&&`, `||`, `;`, `|`, `>`, `<`, `` ` ``, `$(`), executes with `shell=False`, and excludes `git` so repository operations stay on the GitHub MCP toolsets.
   - Protected by `require_confirmation=True` in ADK so every command requires explicit user approval in the UI.

## Project Structure

```text
coding_agent/
├── __init__.py              # Package entry point exposing agent
├── agent.py                 # ADK root_agent and the 4 MCP toolsets
├── server/
│   └── shell_server.py      # Custom Python MCP server for allowlisted shell commands
├── workspace/
│   └── .gitkeep             # Sandboxed directory for fs_* and shell_* operations
├── .env.example             # Environment variable template
└── .gitignore               # Excludes .env, .adk/, and Python cache files
```

## Setup & Usage

1. **Prerequisites**
   - Python 3.11+ with `google-adk` and `mcp` installed in your virtual environment.
   - Node.js / `npx` (used to launch `@modelcontextprotocol/server-filesystem`).

2. **Configure environment variables**
   Copy `.env.example` to `.env` and fill in your keys:
   ```env
   GOOGLE_GENAI_USE_ENTERPRISE=FALSE
   GOOGLE_API_KEY=your_gemini_api_key
   GITHUB_PERSONAL_ACCESS_TOKEN=your_github_pat
   ```

3. **Run the agent**
   From the parent directory containing `coding_agent/`:
   ```powershell
   .\venv\Scripts\adk.exe web
   ```
   Select `coding_agent` in the ADK Web UI, or run directly in the terminal:
   ```powershell
   .\venv\Scripts\adk.exe run coding_agent
   ```
