"""Deterministic agent trajectory evaluations.

All model responses are scripted. These tests never call a live LLM.
"""

import pytest
from langgraph.errors import GraphRecursionError

from agent_graph import build_graph, start
from llm import ScriptedChat, final_answer, tool_call


def test_expected_tool_call_sequence():
    """The agent should call search_docs, then ticket_lookup, then answer."""

    model = ScriptedChat(
        [
            tool_call("search_docs", {"query": "Priority 1"}),
            tool_call("ticket_lookup", {"ticket_id": "T-100"}, call_id="2"),
            final_answer("Priority 1 tickets are answered within 15 minutes. T-100 is open."),
        ]
    )

    result = start(build_graph(model), "Check the policy and ticket T-100.", "eval-sequence")

    actual_sequence = [entry.split(": ", 1)[0] for entry in result["audit"]]

    assert result["status"] == "done"
    assert actual_sequence == ["search_docs", "ticket_lookup"]
    assert model.calls == 3


def test_out_of_scope_refusal_replay_has_no_tool_calls():
    """A recorded refusal should finish without invoking any tools."""

    refusal = "I can only help with ticket and policy-related questions."

    model = ScriptedChat([final_answer(refusal)])

    result = start(build_graph(model), "Tell me a movie recommendation.", "eval-refusal")

    assert result["status"] == "done"
    assert result["answer"] == refusal
    assert result["audit"] == []
    assert model.calls == 1


def test_step_limit_stops_repeated_tool_calls():
    """The graph should stop when repeated tool calls exceed its recursion limit."""

    model = ScriptedChat(
        [tool_call("ticket_lookup", {"ticket_id": "T-100"})]
    )

    graph = build_graph(model)

    with pytest.raises(GraphRecursionError):
        start(graph, "Keep checking this ticket.", "eval-step-limit", max_steps=5)
