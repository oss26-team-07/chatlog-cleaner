from contextlib import nullcontext
from pathlib import Path

import pytest

from chatlog_cleaner import _ai, clean_chat, load_chat, mask_pii, normalize_time, parse_messages, remove_system_messages, sort_messages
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
    assert parse_messages([f"[{T}] 민수: 회의 시간: 3:00"]) == [msg(T, "민수", "회의 시간: 3:00")]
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
    assert legacy_project_parser([f"[{T}] Alice: Hi", prose]) == [msg(T, "Alice", f"Hi\n{prose}")]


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

# ---------- normalize_time ----------

# normal: the examples from the docstring
def test_normalize_time_docstring_examples():
    assert normalize_time("2026.11.9 오후 2:05") == "2026-11-09 14:05"
    assert normalize_time("2026년 11월 9일 오전 9:30") == "2026-11-09 09:30"


# normal: every supported date format with a 24-hour time
@pytest.mark.parametrize("raw", [
    "2026-11-09 14:05",
    "2026.11.9 14:05",
    "2026년 11월 9일 14:05",
    "11/09/2026 14:05",
])
def test_normalize_time_date_formats(raw):
    assert normalize_time(raw) == "2026-11-09 14:05"


# normal: 오전/오후 and AM/PM work in every date format
@pytest.mark.parametrize("date", ["2026-11-09", "2026.11.9", "2026년 11월 9일", "11/09/2026"])
@pytest.mark.parametrize("raw_time, expected", [
    ("오후 2:05", "14:05"),
    ("PM 2:05", "14:05"),
    ("2:05 PM", "14:05"),
    ("오전 9:30", "09:30"),
    ("AM 9:30", "09:30"),
    ("9:30 AM", "09:30"),
])
def test_normalize_time_am_pm_in_every_format(date, raw_time, expected):
    assert normalize_time(f"{date} {raw_time}") == f"2026-11-09 {expected}"


# normal: month, day and hour with one digit are padded to two digits
@pytest.mark.parametrize("raw", [
    "2026-1-5 9:07",
    "2026.1.5 9:07",
    "2026년 1월 5일 9:07",
    "1/5/2026 9:07",
])
def test_normalize_time_pads_single_digits(raw):
    assert normalize_time(raw) == "2026-01-05 09:07"


# normal: spaces at the start and end are ignored
def test_normalize_time_ignores_outer_spaces():
    assert normalize_time("  2026.11.9 오후 2:05  ") == "2026-11-09 14:05"
    assert normalize_time("\t2026-11-09 14:05\n") == "2026-11-09 14:05"


# boundary: 12 o'clock with 오전/오후 and AM/PM
@pytest.mark.parametrize("raw, expected", [
    ("2026-11-09 오전 12:30", "2026-11-09 00:30"),
    ("2026-11-09 오후 12:30", "2026-11-09 12:30"),
    ("2026-11-09 AM 12:00", "2026-11-09 00:00"),
    ("2026-11-09 12:00 PM", "2026-11-09 12:00"),
])
def test_normalize_time_twelve_o_clock(raw, expected):
    assert normalize_time(raw) == expected


# boundary: first and last hour of the 12-hour clock and the 24-hour clock
@pytest.mark.parametrize("raw, expected", [
    ("2026-11-09 오전 1:00", "2026-11-09 01:00"),
    ("2026-11-09 오후 11:59", "2026-11-09 23:59"),
    ("2026-11-09 00:00", "2026-11-09 00:00"),
    ("2026-11-09 12:00", "2026-11-09 12:00"),
    ("2026-11-09 23:59", "2026-11-09 23:59"),
])
def test_normalize_time_hour_limits(raw, expected):
    assert normalize_time(raw) == expected


# boundary: a leap day and the last minute of a year
def test_normalize_time_leap_day_and_year_end():
    assert normalize_time("2024.2.29 10:00") == "2024-02-29 10:00"
    assert normalize_time("2026-12-31 23:59") == "2026-12-31 23:59"


# error: with 오전/오후 or AM/PM the hour must be 1 to 12
@pytest.mark.parametrize("raw", [
    "2026-11-09 오후 14:05",
    "2026-11-09 오전 0:30",
    "2026-11-09 PM 13:00",
    "2026-11-09 14:05 PM",
])
def test_normalize_time_rejects_hour_outside_1_to_12_with_marker(raw):
    with pytest.raises(ValueError):
        normalize_time(raw)


# error: minutes must have two digits
@pytest.mark.parametrize("raw", ["2026.11.9 2:5", "2026.11.9 오후 2:5"])
def test_normalize_time_rejects_one_digit_minute(raw):
    with pytest.raises(ValueError):
        normalize_time(raw)


# error: seconds are not supported
@pytest.mark.parametrize("raw", ["2026-11-09 14:05:30", "2026-11-09 오후 2:05:30"])
def test_normalize_time_rejects_seconds(raw):
    with pytest.raises(ValueError):
        normalize_time(raw)


# error: a date or time that does not exist
@pytest.mark.parametrize("raw", [
    "2026.13.40 14:05",
    "2026.2.29 14:05",
    "2026.4.31 14:05",
    "2026-00-10 10:00",
    "2026-11-00 10:00",
    "2026-11-09 14:60",
    "2026-11-09 24:00",
    "25/12/2026 14:05",
])
def test_normalize_time_rejects_nonexistent_date_or_time(raw):
    with pytest.raises(ValueError):
        normalize_time(raw)


# error: formats that are not supported are not guessed
@pytest.mark.parametrize("raw", [
    "",
    "   ",
    "14:05",
    "2026-11-09",
    "2026-11-09T14:05",
    "2026/11/09 14:05",
    "11/09/26 14:05",
    "Nov 9, 2026 2:05 PM",
    "2026-11-09 14시 05분",
    "내일 오후 2:05",
])
def test_normalize_time_rejects_unsupported_formats(raw):
    with pytest.raises(ValueError):
        normalize_time(raw)


# error: two AM/PM markers, and 오전/오후 after the time
@pytest.mark.parametrize("raw", [
    "2026-11-09 오후 2:05 PM",
    "2026-11-09 PM 2:05 AM",
    "2026-11-09 2:05 오후",
])
def test_normalize_time_rejects_wrong_marker_use(raw):
    with pytest.raises(ValueError):
        normalize_time(raw)


# ---------- clean_chat ----------

def write_chat(path, lines):
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")


# normal: sorted by time, phone and email masked, input format kept
def test_clean_chat_runs_all_steps(tmp_path):
    src, dst = tmp_path / "chat.txt", tmp_path / "clean.txt"
    write_chat(src, [
        "[2026-11-09 14:07] 민수: 내 번호 010-1234-5678",
        "[2026-11-09 14:05] 지은: 안녕",
        "[2026-11-09 14:08] 민수: mail kim@example.com",
    ])
    assert clean_chat(src, dst) == dst
    assert dst.read_text(encoding="utf-8") == (
        "[2026-11-09 14:05] 지은: 안녕\n"
        "[2026-11-09 14:07] 민수: 내 번호 [PHONE]\n"
        "[2026-11-09 14:08] 민수: mail [EMAIL]\n"
    )


# normal: the original file is not changed
def test_clean_chat_keeps_src(tmp_path):
    src = tmp_path / "chat.txt"
    write_chat(src, ["[2026-11-09 14:05] 민수: kim@example.com",
                     "[2026-11-09 14:06] 지은: 010-1234-5678"])
    before = src.read_bytes()
    clean_chat(src, tmp_path / "clean.txt")
    assert src.read_bytes() == before


# wrong input: a time normalize_time rejects skips only that message
def test_clean_chat_skips_bad_time_with_warning(tmp_path):
    src, dst = tmp_path / "chat.txt", tmp_path / "clean.txt"
    write_chat(src, [
        "[2026-11-09 14:05] 민수: 남기기",
        "[2026-11-09 25:00] 지은: 건너뛰기",
        "[2026-11-09 14:06] 민수: 남기기2",
    ])
    with pytest.warns(UserWarning, match="25:00"):
        clean_chat(src, dst)
    assert dst.read_text(encoding="utf-8") == (
        "[2026-11-09 14:05] 민수: 남기기\n"
        "[2026-11-09 14:06] 민수: 남기기2\n"
    )


# boundary: the warning does not print the text, so no personal data leaks
def test_clean_chat_warning_hides_text(tmp_path):
    src = tmp_path / "chat.txt"
    write_chat(src, ["[2026-11-09 14:05] 민수: 안녕",
                     "[2026-11-09 25:00] 지은: 010-1234-5678"])
    with pytest.warns(UserWarning) as record:
        clean_chat(src, tmp_path / "clean.txt")
    assert all("010-1234-5678" not in str(w.message) for w in record)


# boundary: an empty file gives an empty file
def test_clean_chat_empty_file(tmp_path):
    src, dst = tmp_path / "chat.txt", tmp_path / "clean.txt"
    src.write_text("", encoding="utf-8")
    clean_chat(src, dst)
    assert dst.read_text(encoding="utf-8") == ""


# wrong input: dst must differ from src, so the original is never overwritten
def test_clean_chat_refuses_same_file(tmp_path):
    src = tmp_path / "chat.txt"
    write_chat(src, ["[2026-11-09 14:05] 민수: 안녕"])
    with pytest.raises(ValueError):
        clean_chat(src, src)
    assert src.read_text(encoding="utf-8") == "[2026-11-09 14:05] 민수: 안녕\n"


# wrong input: a file that does not exist
def test_clean_chat_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        clean_chat(tmp_path / "no_such_file.txt", tmp_path / "clean.txt")


# normal: the project's example file, with mixed time formats, a system
# message and a message with two lines, is cleaned without an AI model
def test_clean_chat_example_file(tmp_path):
    dst = tmp_path / "clean.txt"
    clean_chat(EXAMPLE_CHAT, dst)
    assert dst.read_text(encoding="utf-8") == (
        "[2026-11-09 14:05] 민수: 안녕하세요\n"
        "[2026-11-09 14:06] 지은: 회의 시간: 3시\n"
        "[2026-11-09 14:07] 지은: Hi, nice to meet you!\n"
        "[2026-11-09 14:08] 민수: 연락처는 [PHONE]이고\n"
        "메일은 [EMAIL]입니다.\n"
        "[2026-11-09 14:10] 민수: OK, see you\n"
    )
