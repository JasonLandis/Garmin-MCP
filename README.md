# Garmin-MCP

An MCP server that connects to the Garmin Connect Personal API. It is read-only.

## Tools

- `get_recent_activities(limit=10, start_date?, end_date?, activity_type?)`: newest activities first.
- `get_daily_summary(day?, days=1)`: daily summaries (steps, calories, heart rate, stress…) for `days` ending on `day` (default today).

## Setup

Requires Python 3.12+ and a Personal API key from
[Garmin Connect](https://connect.garmin.com/app/settings/personalApiToken).

```shell
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows (or: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # then put your key in .env
```

The server loads `GARMIN_PERSONAL_API_KEY` from `.env` in the repo root (override the path with
`GARMIN_MCP_ENV_FILE`). Bearer tokens are cached by the Garmin library in
`~/.config/garmin/connect-personal-api-bearer-token.json` and refreshed automatically.

## Use with an MCP client

Example Claude Desktop / Claude Code config (stdio):

```json
{
  "mcpServers": {
    "garmin": {
      "command": "D:\\Repositories\\Personal\\Garmin-MCP\\.venv\\Scripts\\python.exe",
      "args": ["D:\\Repositories\\Personal\\Garmin-MCP\\garmin_mcp\\server.py"]
    }
  }
}
```

## Tests

```shell
pip install pytest
python -m pytest
```
