from core.context_manager import ContextManager
from providers.base_provider import ProviderResponse, ToolCall


def roles(cm):
    return [m.role for m in cm.messages()[1:]]


def test_system_prompt_comes_first():
    cm = ContextManager("sys")
    cm.add_user("hi")
    assert cm.messages()[0].role == "system"
    assert cm.messages()[0].content == "sys"


def test_messages_keep_order_with_tool_results():
    cm = ContextManager("sys")
    call = ToolCall.from_raw("c1", "type_text", '{"text": "x"}')
    cm.add_user("hi")
    cm.add_response(ProviderResponse(tool_calls=(call,)))
    cm.add_tool_result("c1", "done")
    assert roles(cm) == ["user", "assistant", "tool"]


def test_trim_by_message_count_drops_whole_turns():
    cm = ContextManager("sys", max_messages=4)
    cm.add_user("u1")
    cm.add_response(ProviderResponse(content="a1"))
    cm.add_user("u2")
    cm.add_response(ProviderResponse(content="a2"))
    cm.add_user("u3")
    assert roles(cm) == ["user", "assistant", "user"]
    assert cm.messages()[1].content == "u2"


def test_trim_never_leaves_an_orphan_tool_message():
    cm = ContextManager("sys", max_messages=3)
    call = ToolCall.from_raw("c1", "type_text", '{"text": "x"}')
    cm.add_user("u1")
    cm.add_response(ProviderResponse(tool_calls=(call,)))
    cm.add_tool_result("c1", "done")
    cm.add_user("u2")
    cm.add_response(ProviderResponse(content="a2"))
    assert roles(cm) == ["user", "assistant"]


def test_trim_by_characters():
    cm = ContextManager("sys", max_messages=100, max_chars=100)
    cm.add_user("x" * 60)
    cm.add_response(ProviderResponse(content="y" * 30))
    cm.add_user("z" * 60)
    assert len(cm) == 1
    assert cm.messages()[1].content == "z" * 60


def test_latest_user_message_is_kept_even_if_too_long():
    cm = ContextManager("sys", max_chars=10)
    cm.add_user("x" * 50)
    assert len(cm) == 1


def test_clear():
    cm = ContextManager("sys")
    cm.add_user("hi")
    cm.clear()
    assert len(cm) == 0


def test_rollback_only_removes_a_trailing_user_message():
    cm = ContextManager("sys")
    cm.add_user("hi")
    cm.rollback_last_user()
    assert len(cm) == 0
    cm.add_user("hi")
    cm.add_response(ProviderResponse(content="yo"))
    cm.rollback_last_user()
    assert len(cm) == 2