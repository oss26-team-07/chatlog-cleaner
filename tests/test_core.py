
from contextlib import nullcontext
from pathlib import Path

import pytest

from chatlog_cleaner import (
    _ai,
    load_chat,
    mask_pii,
    normalize_time,
    parse_messages,
    remove_system_messages,
    sort_messages,
)
from chatlog_cleaner.core import _parse_strict, _physical_lines


# ---------- mask_pii ----------

# normal: the example from the docstring
def test_mask_pii_docstring_example():
    text = "연락처 010-1234-5678, mail kim@example.com"
    assert mask_pii(text) == "연락처 [PHONE], mail [EMAIL]"


# normal: phone number formats people actually type
def test_mask_pii_phone_formats():
    for phone in ["01012345678", "010.1234.5678", "02-123-4567",
                  "031-123-4567", "+82 10 1234 5678", "+82 010-1234-5678"]:
        assert mask_pii(phone) == "[PHONE]"


# normal: digits inside an email must not become [PHONE]
def test_mask_pii_email_with_digits():
    assert mask_pii("user01012345678@gmail.com") == "[EMAIL]"


# boundary: empty string stays empty
def test_mask_pii_empty_string():
    assert mask_pii("") == ""


# boundary: dates, prices, long numbers are not phone numbers
def test_mask_pii_leaves_other_numbers():
    for text in ["2026-11-09 14:05", "12000원", "20261109123456", "0123456789"]:
        assert mask_pii(text) == text


# ---------- sort_messages ----------

# normal: the example from the docstring
def test_sort_messages_docstring_example():
    msgs = [{"time": "2026-11-09 14:06", "text": "b"},
            {"time": "2026-11-09 14:05", "text": "a"}]
    assert [m["text"] for m in sort_messages(msgs)] == ["a", "b"]


# normal: equal times keep their original order
def test_sort_messages_keeps_order_for_equal_times():
    msgs = [{"time": "2026-11-09 14:05", "text": "first"},
            {"time": "2026-11-09 14:04", "text": "earlier"},
            {"time": "2026-11-09 14:05", "text": "second"}]
    assert [m["text"] for m in sort_messages(msgs)] == ["earlier", "first", "second"]


# normal: the input list is not changed
def test_sort_messages_does_not_change_input():
    msgs = [{"time": "2026-11-09 14:06", "text": "b"},
            {"time": "2026-11-09 14:05", "text": "a"}]
    sort_messages(msgs)
    assert [m["text"] for m in msgs] == ["b", "a"]


# boundary: an empty list
def test_sort_messages_empty_list():
    assert sort_messages([]) == []


# ---------- normalize_time ----------

# normal: the example from the docstring
def test_normalize_time_docstring_example():
    assert normalize_time("2026.11.9 오후 2:05") == "2026-11-09 14:05"
    assert normalize_time("2026년 11월 9일 오전 9:30") == "2026-11-09 09:30"


# normal: standard date formats
def test_normalize_time_date_formats():
    assert normalize_time("2026-11-09 14:05") == "2026-11-09 14:05"
    assert normalize_time("2026.11.9 14:05") == "2026-11-09 14:05"
    assert normalize_time("2026년 11월 9일 14:05") == "2026-11-09 14:05"
    assert normalize_time("11/09/2026 14:05") == "2026-11-09 14:05"


# normal: Korean AM/PM
def test_normalize_time_korean_am_pm():
    assert normalize_time("2026.11.9 오전 2:05") == "2026-11-09 02:05"
    assert normalize_time("2026.11.9 오후 2:05") == "2026-11-09 14:05"


# normal: English AM/PM before or after the time
def test_normalize_time_english_am_pm():
    assert normalize_time("2026-11-09 AM 2:05") == "2026-11-09 02:05"
    assert normalize_time("2026-11-09 PM 2:05") == "2026-11-09 14:05"
    assert normalize_time("11/09/2026 2:05 PM") == "2026-11-09 14:05"
    assert normalize_time("11/09/2026 2:05 AM") == "2026-11-09 02:05"


# boundary: 12 AM and 12 PM
def test_normalize_time_twelve_hour_conversion():
    assert normalize_time("2026-11-09 오전 12:30") == "2026-11-09 00:30"
    assert normalize_time("2026-11-09 오후 12:30") == "2026-11-09 12:30"
    assert normalize_time("2026-11-09 12:30 AM") == "2026-11-09 00:30"
    assert normalize_time("2026-11-09 12:30 PM") == "2026-11-09 12:30"


# boundary: one-digit month, day, and hour
def test_normalize_time_single_digit_values():
    assert normalize_time("2026.1.9 9:05") == "2026-01-09 09:05"


# boundary: surrounding spaces are ignored
def test_normalize_time_ignores_surrounding_spaces():
    assert normalize_time("  2026-11-09 14:05  ") == "2026-11-09 14:05"


# error: invalid dates
def test_normalize_time_invalid_dates():
    for raw in [
        "2026.13.40 14:05",
        "2026-02-30 14:05",
        "2026년 0월 9일 14:05",
    ]:
        with pytest.raises(ValueError):
            normalize_time(raw)


# error: invalid times
def test_normalize_time_invalid_times():
    for raw in [
        "2026-11-09 25:05",
        "2026-11-09 14:60",
        "2026-11-09 오후 14:05",
        "2026-11-09 오전 0:05",
        "2026-11-09 2:5",
        "2026-11-09 2:05 PM AM",
    ]:
        with pytest.raises(ValueError):
            normalize_time(raw)


# error: multiple AM/PM indicators
def test_normalize_time_multiple_am_pm_indicators():
    with pytest.raises(ValueError, match="Multiple AM/PM indicators"):
        normalize_time("2026-11-09 AM 2:05 PM")


# error: unsupported formats
def test_normalize_time_unsupported_formats():
    for raw in [
        "2026-11-09",
        "2026-11-09 14:05:30",
        "2026년 11월 9일",
        "November 9, 2026 14:05",
        "",
    ]:
        with pytest.raises(ValueError):
            normalize_time(raw)


# ---------- remove_system_messages ----------

# normal: the example from the docstring
def test_remove_system_messages_docstring_example():
    msgs = [{"text": "민수님이 들어왔습니다."}, {"text": "hi"}]
    assert remove_system_messages(msgs) == [{"text": "hi"}]


# normal: all four patterns are removed when speaker is ''
def test_remove_system_messages_all_patterns():
    msgs = [{"speaker": "", "text": "민수님이 들어왔습니다."},
            {"speaker": "", "text": "민수님이 나갔습니다."},
            {"speaker": "", "text": "지영님이 민수님을 초대했습니다."},
            {"speaker": "", "text": "지영님이 민수님을 내보냈습니다."}]
    assert remove_system_messages(msgs) == []


# normal: a person who types a pattern is kept
def test_remove_system_messages_keeps_person_message():
    msgs = [{"speaker": "민수", "text": "철수님이 들어왔습니다 ㅋㅋ"}]
    assert remove_system_messages(msgs) == msgs


# boundary: unknown system text is kept
def test_remove_system_messages_keeps_unknown_pattern():
    msgs = [{"speaker": "", "text": "채팅방 이름이 변경되었습니다."}]
    assert remove_system_messages(msgs) == msgs


# normal: order is kept and input is not changed
def test_remove_system_messages_keeps_order_and_input():
    msgs = [{"speaker": "민수", "text": "a"},
            {"speaker": "", "text": "민수님이 나갔습니다."},
            {"speaker": "지영", "text": "b"}]
    result = remove_system_messages(msgs)
    assert [m["text"] for m in result] == ["a", "b"]
    assert len(msgs) == 3


# boundary: an empty list
def test_remove_system_messages_empty_list():
    assert remove_system_messages([]) == []


# ---------- load_chat ----------

EXAMPLE_CHAT = Path(__file__).resolve().parent.parent / "examples" / "chat.txt"


# normal: the example from the docstring, found from any working directory
def test_load_chat_docstring_example():
    assert load_chat(EXAMPLE_CHAT)[0] == "[2026-11-09 14:05] 민수: 안녕하세요"


# normal: a str path works as well as a Path
def test_load_chat_accepts_str_path(tmp_path):
    f = tmp_path / "chat.txt"
    f.write_bytes("안녕\n".encode("utf-8"))
    assert load_chat(str(f)) == ["안녕"]


# normal: a UTF-8 file with BOM and \r\n line endings
def test_load_chat_removes_bom_and_crlf(tmp_path):
    f = tmp_path / "bom.txt"
    f.write_bytes("\ufeff첫째\r\n둘째\r\n".encode("utf-8"))
    assert load_chat(f) == ["첫째", "둘째"]


# normal: \n, \r\n and \r mixed in one file
def test_load_chat_mixed_line_endings(tmp_path):
    f = tmp_path / "mixed.txt"
    f.write_bytes("하나\n둘\r\n셋\r넷".encode("utf-8"))
    assert load_chat(f) == ["하나", "둘", "셋", "넷"]


# normal: other line separators such as \u2028 stay inside the line
def test_load_chat_keeps_other_separators(tmp_path):
    f = tmp_path / "sep.txt"
    f.write_bytes("안녕\u2028반가워\x0c또\n둘째\n".encode("utf-8"))
    assert load_chat(f) == ["안녕\u2028반가워\x0c또", "둘째"]


# normal: a CP949 file is read again as CP949
def test_load_chat_reads_cp949(tmp_path):
    f = tmp_path / "cp949.txt"
    f.write_bytes("안녕하세요\r\n반가워요\r\n".encode("cp949"))
    assert load_chat(f) == ["안녕하세요", "반가워요"]


# boundary: empty lines in the middle are kept, the last newline adds no line
def test_load_chat_keeps_inner_empty_lines(tmp_path):
    f = tmp_path / "blank.txt"
    f.write_bytes("첫째\n\n셋째\n".encode("utf-8"))
    assert load_chat(f) == ["첫째", "", "셋째"]


# boundary: an empty file gives an empty list
def test_load_chat_empty_file(tmp_path):
    f = tmp_path / "empty.txt"
    f.write_bytes(b"")
    assert load_chat(f) == []


# boundary: a file with only a BOM gives an empty list
def test_load_chat_bom_only(tmp_path):
    f = tmp_path / "bom_only.txt"
    f.write_bytes(b"\xef\xbb\xbf")
    assert load_chat(f) == []


# boundary: the original file is not changed
def test_load_chat_does_not_change_file(tmp_path):
    f = tmp_path / "chat.txt"
    data = "\ufeff첫째\r\n둘째".encode("utf-8")
    f.write_bytes(data)
    load_chat(f)
    assert f.read_bytes() == data


# error: a file that does not exist
def test_load_chat_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_chat(tmp_path / "no_such_file.txt")


# error: a file that is neither UTF-8 nor CP949
def test_load_chat_neither_utf8_nor_cp949(tmp_path):
    f = tmp_path / "bad.txt"
    f.write_bytes(b"\xff\xff")
    with pytest.raises(UnicodeDecodeError):
        load_chat(f)


# ---------- parse_messages ----------

T = "2026-11-09 14:05"


def msg(time, speaker, text):
    return {"time": time, "speaker": speaker, "text": text}


def legacy_project_parser(lines):
    """Exercise the original file contract separately from document inference."""
    return _parse_strict(_physical_lines(lines))


def test_parse_messages_single_message():
    assert parse_messages([f"[{T}] 민수: 안녕"]) == [msg(T, "민수", "안녕")]


def test_legacy_docstring_examples():
    assert legacy_project_parser([f"[{T}] 민수: 안녕", "반가워"]) == [
        msg(T, "민수", "안녕\n반가워")
    ]
    assert legacy_project_parser(["[2026-11-09 14:06] 지은님이 들어왔습니다."]) == [
        msg("2026-11-09 14:06", "", "지은님이 들어왔습니다.")
    ]


# normal: the whole example file
def test_legacy_parse_messages_example_file():
    assert legacy_project_parser(load_chat(EXAMPLE_CHAT)) == [
        msg("2026-11-09 14:05", "민수", "안녕하세요"),
        msg("2026-11-09 14:06", "", "지은님이 들어왔습니다."),
        msg("2026.11.9 오후 2:07", "지은", "Hi, nice to meet you!"),
        msg(
            "2026-11-09 14:08",
            "민수",
            "연락처는 010-1234-5678이고\n메일은 minsu@example.com입니다.",
        ),
        msg("2026년 11월 9일 오후 2:06", "지은", "회의 시간: 3시"),
        msg("11/09/2026 2:10 PM", "민수", "OK, see you"),
    ]


# normal: colons in the content and in the time stay where they are
def test_parse_messages_colons_in_content_and_time():
    assert parse_messages([f"[{T}] 민수: 회의 시간: 3:00"]) == [
        msg(T, "민수", "회의 시간: 3:00")
    ]
    assert parse_messages(["[2026.11.9 오후 2:07] 지은: Hi"]) == [
        msg("2026.11.9 오후 2:07", "지은", "Hi")
    ]


def test_legacy_strict_skips_empty_and_leading_lines():
    space = chr(0x3000)
    lines = ["대화 내용 저장", "", f"[{T}] 민수: 안녕", "   ", space, "반가워", ""]
    assert legacy_project_parser(lines) == [msg(T, "민수", "안녕\n반가워")]


# boundary: the indent of a next line is kept, both ends are stripped
def test_legacy_parse_messages_keeps_inner_spaces():
    assert legacy_project_parser([f"[{T}]   민수  :   안녕  ", "    들여쓰기  "]) == [
        msg(T, "민수", "안녕  \n    들여쓰기")
    ]


# boundary: one string with line breaks, lines from readlines(), a generator
def test_legacy_parse_messages_other_inputs():
    want = [msg(T, "민수", "안녕\n반가워")]
    assert legacy_project_parser(f"[{T}] 민수: 안녕\r\n반가워\r\n") == want
    assert legacy_project_parser([f"[{T}] 민수: 안녕\n", "반가워\n"]) == want
    assert legacy_project_parser((x for x in [f"[{T}] 민수: 안녕", "반가워"])) == want


# boundary: empty input and the input list is not changed
def test_parse_messages_empty_and_input_unchanged():
    assert parse_messages([]) == []
    assert parse_messages("") == []
    lines = [f"[{T}] 민수: 안녕", f"[{T}] 지은: 반가워"]
    before = lines.copy()
    parse_messages(lines, mode="normalized")
    assert lines == before


# error: an item that is not a string
@pytest.mark.parametrize("bad", [b"[2026-11-09 14:05] a: b", None, 1])
def test_parse_messages_rejects_non_str(bad):
    with pytest.raises(TypeError):
        parse_messages([bad])


@pytest.mark.parametrize("line", ["Monkeys 2026-11-09", "Novice 9, 2026", "ſep 9, 2026"])
def test_legacy_date_like_prose_remains_in_message(line):
    lines = [f"[{T}] Alice: Hello", line, "[15:00] Bob: next"]
    assert legacy_project_parser(lines) == [
        msg(T, "Alice", f"Hello\n{line}"),
        msg("15:00", "Bob", "next"),
    ]


def test_legacy_digit_ending_nickname_followed_by_numeric_body():
    raw = f"[{T}] User42:123"
    assert legacy_project_parser([raw]) == [msg(T, "", "User42:123")]


def test_legacy_normalized_bracketed_eta_starts_a_message():
    raw = "[ETA 3:00] confirmed  "
    report = f"[{T}] Alice: Status\r\n\r\n{raw}\n"
    assert legacy_project_parser(report) == [
        msg(T, "Alice", "Status"),
        msg("ETA 3:00", "", "confirmed"),
    ]


def test_legacy_normalized_keeps_bracket_field_raw_and_ignores_date_context():
    lines = [
        "--------------- 2026년 11월 9일 일요일 ---------------",
        "[  14:05  ] Alice: Hi",
        "[참고] 내일",
    ]
    assert legacy_project_parser(lines) == [
        msg("  14:05  ", "Alice", "Hi"),
        msg("참고", "", "내일"),
    ]


def test_legacy_date_prefix_with_many_spaces_remains_continuation():
    prose = "2026-11-09" + " " * 20_000 + "x"
    assert legacy_project_parser([f"[{T}] Alice: Hi", prose]) == [
        msg(T, "Alice", f"Hi\n{prose}")
    ]


def test_legacy_many_continuations():
    parts = ["續行" * 32] * 16_000
    assert legacy_project_parser([f"[{T}] Alice: Hi", *parts]) == [
        msg(T, "Alice", "\n".join(["Hi", *parts])),
    ]


@pytest.mark.parametrize("mode", ["default", "normalized"])
@pytest.mark.parametrize(
    "order", [(0, 1, 2), (1, 0, 2), (2, 1, 0), (0, 2, 1), (2, 0, 1), (1, 2, 0)]
)
def test_document_columns_are_learned_without_model(monkeypatch, mode, order):
    monkeypatch.setattr(_ai, "llama_executable", lambda: pytest.fail("Unexpected AI call"))
    expected = [
        msg("22~03", "Mi-na", "A: hello again  "),
        msg("22~04", "Jo", "not the same"),
        msg("22~05", "Mi-na", "including § a separator"),
        msg("22~06", "Jo", "a final reply"),
    ]
    lines = [" § ".join(list(r.values())[i] for i in order) for r in expected]
    stats = {}
    assert parse_messages(iter(lines), mode=mode, review=stats) == expected
    assert stats["ai_line_count"] == 0
    assert stats["normalized_count"] == len(lines)


def test_repeated_boundaries_keep_mentions_and_whitespace():
    lines = [
        "[07:11] <바다> Sky: welcome  ",
        "[07:12] <Sky> 바다: hi",
        "[07:13] <바다> see https://example.org/a:b",
        "[07:14] <Sky> <someone> hello",
    ]
    assert parse_messages("\r\n".join(lines), mode="normalized") == [
        msg("07:11", "바다", "Sky: welcome  "),
        msg("07:12", "Sky", "바다: hi"),
        msg("07:13", "바다", "see https://example.org/a:b"),
        msg("07:14", "Sky", "<someone> hello"),
    ]


@pytest.mark.parametrize("mode", ["normalized", "default"])
def test_only_exceptions_are_model_targets(monkeypatch, mode):
    seen = []

    def batch(url, source, context):
        seen.append(source)
        return [(0, len(source), None, "uncertain")]

    monkeypatch.setattr(_ai, "llama_executable", lambda: None)
    monkeypatch.setattr(_ai, "local_model_path", lambda: None)
    monkeypatch.setattr(_ai, "qwen_server", lambda *_: nullcontext("local"))
    monkeypatch.setattr(_ai, "parse_batch", batch)
    lines = [
        "broken",
        "[10:20] <Alice> Bob: hello",
        "[10:21] <Bob> yes",
        "[10:2] <Alice> unfinished",
        "[10:23] <Alice> okay",
        "[10:24] <Bob> great",
        "[10:25] Alice> Bob: hi",
    ]
    review = {}
    actual = parse_messages(lines, mode=mode, review=review)
    assert seen == [lines[i] for i in (0, 3, 6)]
    assert review["ai_line_count"] == 3
    assert review["normalized_count"] == 4
    assert actual[1] == msg("10:20", "Alice", "Bob: hello")
    assert [m["source_lines"] for m in actual if "status" in m] == [[1], [4], [7]]


def test_repeated_reply_does_not_become_identity():
    lines = ["00.01 ⟮Li⟯ ok", "00.02 ⟮Alex⟯ ok", "00.03 ⟮Bo⟯ ok"]
    assert [m["speaker"] for m in parse_messages(lines)] == ["Li", "Alex", "Bo"]


def test_no_numeric_evidence_preserves_whole_document_for_inference(monkeypatch):
    lines = ["첫 문장", "Who said this?", "마지막 문장"]

    def capture(source, *, direct, review, progress):
        assert source == lines
        assert direct == [None] * len(lines)
        return [{"text": x, "time": "", "speaker": ""} for x in source]

    monkeypatch.setattr(_ai, "parse_ai_messages", capture)
    assert [row["text"] for row in parse_messages(lines)] == lines
