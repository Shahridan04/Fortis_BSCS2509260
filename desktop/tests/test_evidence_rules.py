"""Offline prompt-contract checks, not claims about real-model accuracy."""
import asyncio
import json

import pytest

from core import analysis, rag
from core.evidence import EVIDENCE_RULES, CHAT_EVIDENCE_FORMAT, REPORT_EVIDENCE_FORMAT


@pytest.mark.parametrize("role", [None, *rag.ROLE_PRESETS])
def test_chat_roles_receive_evidence_rules(monkeypatch, role):
    monkeypatch.setattr(rag, "build_context_block", lambda *args: "policy.txt: section 2.3")
    messages = rag.build_chat_messages("test", "Review this policy", role=role)
    assert EVIDENCE_RULES in messages[0]["content"]
    assert CHAT_EVIDENCE_FORMAT in messages[0]["content"]
    assert "policy.txt: section 2.3" in messages[-1]["content"]
    assert "Review this policy" in messages[-1]["content"]


@pytest.mark.parametrize("prompt,is_map", [
    (analysis.FLAT_SYSTEM_PROMPT, False),
    (analysis.MAP_SYSTEM_PROMPT, True),
    (analysis.REDUCE_SYSTEM_PROMPT, False),
])
def test_analysis_paths_receive_rules_without_changing_json(monkeypatch, prompt, is_map):
    captured = []
    payload = {"key_points": [], "findings": []} if is_map else {
        "title": "Policy review", "findings": [], "diagram": None,
    }

    async def fake_chat(messages, temperature, json_mode):
        captured.extend(messages)
        assert temperature == 0.1
        assert json_mode is True
        return json.dumps(payload)

    monkeypatch.setattr(analysis, "chat", fake_chat)
    result = asyncio.run(analysis._call_json_once(prompt, "Uploaded policy excerpt"))
    assert result == payload
    assert captured[0]["content"].startswith(prompt)
    assert EVIDENCE_RULES in captured[0]["content"]
    assert (REPORT_EVIDENCE_FORMAT in captured[0]["content"]) is not is_map
    assert captured[1]["content"] == "Uploaded policy excerpt"