"""Minimal read-only MCP server for the Garmin Connect Personal API.

Reads GARMIN_PERSONAL_API_KEY from a .env file (or the environment), exchanges it
for a bearer token on first use, and exposes read-only tools over stdio.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any, TypeVar

import requests
from dotenv import load_dotenv
from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
    resolve_api_key,
)
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

T = TypeVar("T")

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=True)
MAX_ACTIVITIES = 100

mcp = MCPServer(
    "garmin",
    instructions="Read-only access to the user's Garmin Connect data (activities, daily summaries).",
)


class GarminSession:
    """Lazily signs in with the Personal API key and re-authenticates once on a 401."""

    def __init__(self) -> None:
        self._api_key: str | None = None
        self._auth: PersonalApiAuthenticator | None = None
        self._client: GarminPersonalApiClient | None = None

    def _connect(self, force_refresh: bool = False) -> GarminPersonalApiClient:
        if self._api_key is None:
            self._api_key = resolve_api_key()
        if self._auth is None:
            self._auth = PersonalApiAuthenticator()
        token = self._auth.obtain_token(self._api_key, force_refresh=force_refresh)
        if self._client is None:
            self._client = GarminPersonalApiClient(token.access_token)
        else:
            self._client.update_bearer_token(token.access_token)
        return self._client

    def call(self, fn: Callable[[GarminPersonalApiClient], T]) -> T:
        try:
            client = self._client or self._connect()
            try:
                return fn(client)
            except HttpError as exc:
                if exc.status_code != 401:
                    raise
                return fn(self._connect(force_refresh=True))
        except HttpError as exc:
            raise ToolError(f"Garmin API returned HTTP {exc.status_code}") from exc
        except GarminPersonalApiError as exc:
            raise ToolError(str(exc)) from exc
        except requests.RequestException as exc:
            raise ToolError(f"Could not reach Garmin: {type(exc).__name__}") from exc


garmin = GarminSession()


def _parse_date(value: str | None, default: date) -> date:
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ToolError(f"Invalid date {value!r}; use YYYY-MM-DD") from exc


@mcp.tool(annotations=READ_ONLY)
def get_recent_activities(
    limit: int = 10,
    start_date: str | None = None,
    end_date: str | None = None,
    activity_type: str | None = None,
) -> Any:
    """List the user's most recent Garmin activities (newest first).

    Args:
        limit: Number of activities to return (1-100).
        start_date: Optional earliest date, YYYY-MM-DD.
        end_date: Optional latest date, YYYY-MM-DD.
        activity_type: Optional parent activity type key, e.g. "running" or "cycling".
    """
    if not 1 <= limit <= MAX_ACTIVITIES:
        raise ToolError(f"limit must be between 1 and {MAX_ACTIVITIES}")
    today = date.today()
    start = _parse_date(start_date, today) if start_date else None
    end = _parse_date(end_date, today) if end_date else None
    return garmin.call(
        lambda c: c.search_activities(
            limit=limit, start_date=start, end_date=end, activity_type=activity_type
        )
    )


@mcp.tool(annotations=READ_ONLY)
def get_daily_summary(day: str | None = None, days: int = 1) -> Any:
    """Get Garmin daily summaries (steps, calories, heart rate, stress, etc.).

    Args:
        day: Last date to include, YYYY-MM-DD. Defaults to today.
        days: Number of days ending on `day` to include (1-31).
    """
    if not 1 <= days <= 31:
        raise ToolError("days must be between 1 and 31")
    end = _parse_date(day, date.today())
    start = end - timedelta(days=days - 1)
    return garmin.call(lambda c: c.get_daily_summaries(start, end))


def main() -> None:
    load_dotenv(os.environ.get("GARMIN_MCP_ENV_FILE") or None)
    mcp.run()


if __name__ == "__main__":
    main()
