# Build a GitHub MCP Server using Python

A practical, read-only [Model Context Protocol](https://modelcontextprotocol.io/)
server that lets compatible AI clients retrieve GitHub repositories, issues,
search results, and pull requests through the GitHub REST API.

## Features

- Five focused read-only MCP tools, two resources, and two prompts; no create,
  update, merge, or delete operations.
- Async GitHub REST requests with HTTPX, timeouts, safe error messages, and
  bounded transient retries.
- Optional server-side GitHub token authentication for private repository
  access and higher API limits.
- Validated inputs, capped result limits, paginated results, and normalized
  responses.
- Streamable HTTP transport by default at `http://127.0.0.1:8000/mcp`;
  diagnostics go to stderr.
- Mocked unit tests that do not call GitHub.

## Architecture

```mermaid
flowchart LR
    Host["MCP-compatible host"] <-->|"Streamable HTTP"| Server["FastMCP tools"]
    Server --> Validation["Input validators"]
    Server --> Client["Async GitHub client"]
    Config["Environment / .env"] --> Client
    Client -->|"HTTPS, GitHub REST API"| API["api.github.com"]
    Client --> Errors["Safe application errors"]
    Errors --> Server
```

## Technology

- Python 3.11+
- Official MCP Python SDK (`mcp[cli]`) and FastMCP
- HTTPX and python-dotenv
- pytest and pytest-asyncio
- uv for dependency and lockfile management

## Prerequisites

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- A GitHub token only if the server needs private repository access or you want
  authenticated API limits. Public repositories can be queried without a token.

## Installation

From the project directory:

```powershell
uv sync --locked
Copy-Item .env.example .env
```

`GITHUB_API_BASE` defaults to `https://api.github.com`. For safety, the server
rejects any other API host.

### Optional: create a token for private repository access

You do not need a token to read public repositories. To let the server access
private repositories, create a fine-grained personal access token:

1. On GitHub, open **Settings → Developer settings → Personal access tokens →
   Fine-grained tokens**, then choose **Generate new token**.
2. Set an expiration and choose the account that owns the repositories as the
   **Resource owner**.
3. Under **Repository access**, select **Only select repositories** and choose
   only the repositories this server needs.
4. Under **Repository permissions**, grant **Metadata: Read-only**. Also grant
   **Issues: Read-only** and/or **Pull requests: Read-only** for the tools you
   plan to use.
5. Generate the token and copy it. GitHub may not show it again.
6. In the project folder, open `.env` and set `GITHUB_TOKEN` to the copied
   value:

   ```powershell
   notepad .env
   ```

   ```dotenv
   GITHUB_TOKEN=github_pat_paste_your_token_here
   GITHUB_API_BASE=https://api.github.com
   ```

Keep `.env` local; it is ignored by git. Never paste the token into chat, source
code, or tool arguments. Restart the MCP host or Inspector after changing the
token so the server process reloads it. Organization tokens may require
administrator approval or SSO authorization before they can access
organization repositories.

## Run the server

```powershell
uv run python -m github_mcp.server
```

The server uses Streamable HTTP and listens on `http://127.0.0.1:8000/mcp` by
default. Keep this process running while your MCP host or Inspector connects.

## Available MCP tools

| Tool | Arguments | Description |
| --- | --- | --- |
| `list_repositories` | `owner` (string), `owner_type` (`user` or `organization`, default `user`), `limit` (1–500, default 10) | List repositories ordered by most recently updated. |
| `get_repository_issues` | `owner`, `repo`, `state` (`open`, `closed`, or `all`, default `open`), `limit` (1–500, default 10) | List repository issues. Pull requests are excluded. |
| `search_issues` | `query` (1–256 characters), `limit` (1–500, default 10) | Search issues using GitHub Search syntax. |
| `get_issue_details` | `owner`, `repo`, `issue_number` (positive integer) | Retrieve one issue or pull request by number. |
| `list_pull_requests` | `owner`, `repo`, `state` (`open`, `closed`, or `all`, default `open`), `limit` (1–500, default 10) | List repository pull requests. |

Tool results contain only selected fields such as title, state, author, labels,
timestamps, and GitHub HTML URLs. GitHub API errors are translated to readable
messages without returning raw response bodies, credentials, or stack traces.

## Available MCP resources

| Resource URI | Description |
| --- | --- |
| `github://repos/{owner}/{repo}/issues/{state}/{limit}` | Read normalized repository issues for `open`, `closed`, or `all` state. The limit must be 1–500. |
| `github://repos/{owner}/{repo}/issues/{issue_number}` | Read one issue or pull request by its positive issue number. |

Both resources return JSON containing the same normalized fields as the tools.

## Available MCP prompts

| Prompt | Arguments | Description |
| --- | --- | --- |
| `prioritize_repository_issues` | `owner`, `repo`, `state` (default `open`), `limit` (default 20) | Directs the model to group issues by evidence from labels and update times. |
| `summarize_github_issue` | `owner`, `repo`, `issue_number` | Directs the model to summarize an issue resource and note missing context. |

## Test with pytest

```powershell
uv run pytest
```

Tests use HTTPX mock transports and make no live GitHub requests.

### Discover and call tools with MCP Inspector

Start the server in one PowerShell window:

```powershell
uv run python -m github_mcp.server
```

In another window, launch Inspector:

```powershell
npx -y @modelcontextprotocol/inspector@latest
```

In the Inspector UI, select **Streamable HTTP** and enter
`http://127.0.0.1:8000/mcp`, then click **Connect**. Include the `/mcp` path:
the server endpoint is not the root URL, and connecting to
`http://127.0.0.1:8000/` returns 404. Verify that the tools, resources, and
prompts are discoverable. Select a tool, provide test arguments (for example
`owner: "modelcontextprotocol"` and `limit: 5` for `list_repositories`), then
run it and inspect the structured response.

## Connect an MCP-compatible host

MCP host configuration locations and schemas vary. Configure the host to
connect to the running Streamable HTTP endpoint. This generic example is a
starting point:

```json
{
  "mcpServers": {
    "github": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

Start the server separately and set `GITHUB_TOKEN` in its environment if
needed; the server also reads a project `.env` file. Follow your host's
documentation if its HTTP configuration uses a different schema.

Example prompts:

- “List the latest five repositories for modelcontextprotocol.”
- “Find open issues in the python-sdk repository.”
- “Search GitHub issues related to MCP authentication.”
- “Retrieve details of issue number 100 from a repository.”
- “List open pull requests in a repository.”

For repository-specific prompts, include its owner and repository name.

## Security considerations

- **Read-only scope:** all operations use GitHub `GET` endpoints. No write
  tools are registered.
- **Credential handling:** tokens are read from server environment or `.env`,
  never accepted as tool arguments, and never logged. Keep the token out of
  source control and use host-managed secrets where possible.
- **Minimum permissions:** for private repositories, use a fine-grained token
  scoped only to the required repositories with read-only **Metadata**,
  **Issues**, and **Pull requests** permissions. Public repository reads can
  work without a token.
- **Restricted destination:** `GITHUB_API_BASE` accepts only
  `https://api.github.com`, preventing arbitrary destinations.
- **Limits and timeouts:** inputs are validated, results are capped at 500,
  API requests time out, and retries are bounded.
- **Shared identity warning:** one configured server token represents the
  server's GitHub identity; it does not provide per-user authorization. Do not
  expose private repository access to multiple users unless you implement and
  enforce an authorization model (for example, per-user OAuth/token isolation,
  identity verification, repository allowlists, and audit controls) outside
  this tutorial server.

## Troubleshooting

- **401 / authentication failure:** check that the token is valid and supplied
  to the server process. Public data requests do not require a token.
- **403 / permission denied:** verify token repository access and read-only
  permissions. Rate limits are reported separately when GitHub identifies one.
- **404 / not found or inaccessible:** GitHub also returns 404 for private
  resources the token cannot access.
- **No tools discovered:** confirm the server is running and the host connects
  to `http://127.0.0.1:8000/mcp` using Streamable HTTP. Reload the host after
  editing its configuration.
- **Import/dependency errors:** run `uv sync --locked` using Python 3.11+.
- **Unexpected terminal output:** application diagnostics go to stderr.

## Future enhancements

- GitHub Enterprise support with explicit allowlisted API hosts.
- Optional per-user OAuth authorization and repository access policies.
- Additional read-only operations such as commit and release summaries.
- Structured logging and metrics suitable for a separately secured deployment.
