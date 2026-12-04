from datetime import date

import anyio
import pytest
from garmin_personal_api import HttpError
from mcp import Client

from garmin_mcp import server


class FakeClient:
    def __init__(self, fail_first_with_401: bool = False):
        self.calls = []
        self.fail = fail_first_with_401

    def search_activities(self, **kwargs):
        self.calls.append(("search_activities", kwargs))
        if self.fail:
            self.fail = False
            raise HttpError(status_code=401, method="GET", url="u", response_text="")
        return [{"activityId": 1, "activityName": "Run"}]

    def get_daily_summaries(self, start, end):
        self.calls.append(("get_daily_summaries", start, end))
        return {"data": [{"calendarDate": str(end)}]}

    def update_bearer_token(self, token):
        self.calls.append(("update_bearer_token", token))


@pytest.fixture
def fake(monkeypatch):
    fake = FakeClient()
    session = server.GarminSession()
    session._client = fake
    monkeypatch.setattr(server, "garmin", session)
    return fake, session


def call(name, args):
    async def go():
        async with Client(server.mcp) as c:
            return await c.call_tool(name, args)

    return anyio.run(go)


def test_tools_are_read_only():
    async def go():
        async with Client(server.mcp) as c:
            return (await c.list_tools()).tools

    tools = {t.name: t for t in anyio.run(go)}
    assert set(tools) == {"get_recent_activities", "get_daily_summary"}
    assert all(t.annotations.read_only_hint for t in tools.values())


def test_recent_activities(fake):
    client, _ = fake
    result = call("get_recent_activities", {"limit": 5, "activity_type": "running"})
    assert not result.is_error
    assert "Run" in result.content[0].text
    assert client.calls[0][1]["limit"] == 5
    assert client.calls[0][1]["activity_type"] == "running"


def test_daily_summary_range(fake):
    client, _ = fake
    result = call("get_daily_summary", {"day": "2026-12-04", "days": 7})
    assert not result.is_error
    assert client.calls[0] == ("get_daily_summaries", date(2026, 11, 28), date(2026, 12, 4))


def test_bad_input_is_tool_error(fake):
    assert call("get_daily_summary", {"day": "yesterday"}).is_error
    assert call("get_recent_activities", {"limit": 0}).is_error


def test_reauth_on_401(fake, monkeypatch):
    client, session = fake
    client.fail = True
    monkeypatch.setattr(session, "_connect", lambda force_refresh=False: client)
    result = call("get_recent_activities", {})
    assert not result.is_error
    assert len([c for c in client.calls if c[0] == "search_activities"]) == 2


def test_missing_key_is_tool_error(monkeypatch, tmp_path):
    monkeypatch.delenv("GARMIN_PERSONAL_API_KEY", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(server, "garmin", server.GarminSession())
    result = call("get_daily_summary", {})
    assert result.is_error
    assert "API key" in result.content[0].text
