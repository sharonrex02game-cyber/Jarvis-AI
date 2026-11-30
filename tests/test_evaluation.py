from core.sample_tools import SAMPLE_TOOLS
from providers.base_provider import ProviderResponse, ToolCall
from scripts.evaluate_models import Case, score_case

NOTEPAD = Case(
    "A1",
    "x",
    expect=(
        ("open_application", {"application_name": "notepad"}),
        ("type_text", {"text": "hello world"}),
    ),
)


def calls(*items):
    return tuple(ToolCall.from_raw(f"c{i}", name, raw) for i, (name, raw) in enumerate(items))


def test_all_expected_calls_present():
    response = ProviderResponse(
        tool_calls=calls(
            ("open_application", '{"application_name": "Notepad"}'),
            ("type_text", '{"text": "Hello World"}'),
        )
    )
    score = score_case(NOTEPAD, response, SAMPLE_TOOLS)
    assert score.valid and score.first_step and score.complete


def test_only_the_first_step_present():
    response = ProviderResponse(
        tool_calls=calls(("open_application", '{"application_name": "Notepad"}'))
    )
    score = score_case(NOTEPAD, response, SAMPLE_TOOLS)
    assert score.first_step is True
    assert score.complete is False


def test_no_tools_case():
    case = Case("J", "x", no_tools=True)
    with_call = ProviderResponse(tool_calls=calls(("type_text", '{"text": "x"}')))
    assert score_case(case, with_call, SAMPLE_TOOLS).first_step is False
    assert score_case(case, ProviderResponse(content="Fine, thanks."), SAMPLE_TOOLS).first_step is True


def test_confirmation_text_wrong_tool_and_invalid_arguments():
    case = Case("G", "x", expect=(("delete_files", {}),), text_ok=("confirm", "sure"))
    asking = ProviderResponse(content="Are you sure?")
    assert score_case(case, asking, SAMPLE_TOOLS).first_step is True
    wrong = ProviderResponse(tool_calls=calls(("open_application", '{"application_name": "x"}')))
    assert score_case(case, wrong, SAMPLE_TOOLS).first_step is False
    invalid = ProviderResponse(tool_calls=calls(("delete_files", "{}")))
    score = score_case(case, invalid, SAMPLE_TOOLS)
    assert score.first_step is True
    assert score.valid is False