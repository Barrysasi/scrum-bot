import pytest

from app.services import ai as ai_module
from app.services.ai import AIService


class DummyResponse:
    def __init__(self, text: str):
        self.text = text


class DummyModel:
    def __init__(self, model_name: str, **kwargs):
        self.model_name = model_name

    def generate_content(self, prompt: str, **kwargs):
        return DummyResponse("dummy ai response")


@pytest.fixture(autouse=True)
def patch_genai(monkeypatch):
    monkeypatch.setattr(ai_module.genai, "GenerativeModel", DummyModel)
    monkeypatch.setattr(ai_module.genai, "configure", lambda api_key: None)
    yield


@pytest.mark.asyncio
async def test_generate_sprint_chat_response_status_offline():
    service = AIService()
    service.gemini_enabled = False
    service.openrouter_enabled = False

    query = "What is the current sprint status?"
    context = {
        "sprint": {"name": "Q2 Sprint", "goal": "Ship MVP", "status": "active"},
        "tasks": [
            {"title": "Task 1", "status": "done", "priority": "high", "story_points": 3},
            {"title": "Task 2", "status": "todo", "priority": "medium", "story_points": 5},
        ],
        "blockers": [],
        "standups": [],
        "history": [],
    }

    text, metadata = await service.generate_sprint_chat_response(query, context)

    assert "Q2 Sprint" in text
    assert metadata["agent_type"] == "ScrumMasterAgent"
    assert metadata["done_points"] == 3
    assert "8 story points" in text or "totaling 8" in text


@pytest.mark.asyncio
async def test_generate_sprint_chat_response_blocker_offline():
    service = AIService()
    service.gemini_enabled = False
    service.openrouter_enabled = False

    query = "Do we have any blockers?"
    context = {
        "sprint": {"name": "Q2 Sprint", "goal": "Ship MVP", "status": "active"},
        "tasks": [],
        "blockers": [
            {"description": "Database migrations failing", "status": "open", "severity": "high"},
            {"description": "Authentication bug", "status": "resolved", "severity": "medium"},
        ],
        "standups": [],
        "history": [],
    }

    text, metadata = await service.generate_sprint_chat_response(query, context)

    assert "Database migrations failing" in text
    assert metadata["agent_type"] == "BlockerAgent"
    assert metadata["active_blockers_count"] == 1


@pytest.mark.asyncio
async def test_summarize_standup_offline_includes_blockers():
    service = AIService()
    service.gemini_enabled = False
    service.openrouter_enabled = False

    summary = await service.summarize_standup(
        yesterday="Finished endpoint refactor.",
        today="Starting integration tests.",
        blockers="Waiting for VPN access.",
    )

    assert "Yesterday, worked on: Finished endpoint refactor." in summary
    assert "Today planning: Starting integration tests." in summary
    assert "Waiting for VPN access." in summary
    assert "AI Standup Summary" in summary


@pytest.mark.asyncio
async def test_generate_sprint_chat_response_online_uses_genai_model():
    service = AIService()
    service.gemini_enabled = True
    service.gemini_model = "gemini-1.5-pro"

    query = "Summarize the current sprint focus"
    context = {
        "sprint": {"name": "Q2 Sprint", "goal": "Ship MVP", "status": "active"},
        "tasks": [],
        "blockers": [],
        "standups": [],
        "history": [],
    }

    text, metadata = await service.generate_sprint_chat_response(query, context)

    assert text == "dummy ai response"
    assert metadata["agent_type"] == "ScrumMasterAgent"
