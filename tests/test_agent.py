"""Run the real Deep Agents graph with a scripted transport and no API calls."""

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
import langchain_google_genai

from backend.domain import seed
from backend.pipeline import replay

TOOLS = ["read_booking", "read_offer", "read_profile", "read_history", "verify_terms"]


class ScriptedModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "test"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, **kwargs):
        if any(isinstance(m, ToolMessage) for m in messages):
            calls = [
                {
                    "id": "verdict",
                    "name": "Verdict",
                    "args": {
                        "decision": "PROPOSE_SWITCH",
                        "reason": "동일 조건 확인",
                        "evidence": ["840,000원", "660,000원"],
                        "plan": ["최종 요금 확인"],
                    },
                }
            ]
        else:
            calls = [{"id": n, "name": n, "args": {}} for n in TOOLS]
        return ChatResult(
            generations=[
                ChatGeneration(message=AIMessage(content="", tool_calls=calls))
            ]
        )


def test_graph(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test")
    monkeypatch.setattr(
        langchain_google_genai, "ChatGoogleGenerativeAI", lambda **kw: ScriptedModel()
    )
    state = seed()
    state["engine"] = "live"
    event = replay(state, "deal")
    assert {t["tool"] for t in event["trace"]} == set(TOOLS), event.get("error")
    assert event["action"] == "PROPOSE_SWITCH", event.get("error")
