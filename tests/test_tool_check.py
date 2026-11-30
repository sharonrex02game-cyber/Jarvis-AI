from core.sample_tools import SAMPLE_TOOLS
from core.tool_check import check_tool_call
from providers.base_provider import ToolCall


def call(name, raw):
    return ToolCall.from_raw("c1", name, raw)


def test_valid_call_has_no_problems():
    assert check_tool_call(call("open_application", '{"application_name": "Notepad"}'), SAMPLE_TOOLS) == []


def test_unknown_tool():
    problems = check_tool_call(call("launch_rockets", "{}"), SAMPLE_TOOLS)
    assert "Unknown tool" in problems[0]


def test_missing_required_argument():
    problems = check_tool_call(call("open_application", "{}"), SAMPLE_TOOLS)
    assert "Missing required argument 'application_name'" in problems[0]


def test_wrong_type():
    problems = check_tool_call(call("type_text", '{"text": 5}'), SAMPLE_TOOLS)
    assert "should be string" in problems[0]


def test_unexpected_argument():
    problems = check_tool_call(
        call("open_application", '{"application_name": "x", "speed": "fast"}'), SAMPLE_TOOLS
    )
    assert any("Unexpected argument" in p for p in problems)


def test_enum_violation():
    problems = check_tool_call(call("get_system_info", '{"kind": "gpu"}'), SAMPLE_TOOLS)
    assert "must be one of" in problems[0]


def test_parse_error_is_reported():
    bad = call("type_text", '{"text": ')
    assert check_tool_call(bad, SAMPLE_TOOLS) == [bad.parse_error]


def test_array_item_type():
    problems = check_tool_call(call("press_keys", '{"keys": ["ctrl", 5]}'), SAMPLE_TOOLS)
    assert "keys[1]" in problems[0]


def test_sample_tools_are_well_formed():
    names = [t.name for t in SAMPLE_TOOLS]
    assert len(names) == len(set(names))
    assert all(t.parameters["type"] == "object" for t in SAMPLE_TOOLS)