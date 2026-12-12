from pathlib import Path

import pytest

from chatlog_cleaner import load_chat, mask_pii, parse_messages, sort_messages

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


# normal: the examples from the docstring
def test_parse_messages_docstring_examples():
    assert parse_messages([f"[{T}] 민수: 안녕"]) == [msg(T, "민수", "안녕")]
    assert parse_messages([f"[{T}] 민수: 안녕", "반가워"], mode="normalized") == [
        msg(T, "민수", "안녕\n반가워")
    ]
    assert parse_messages(["[2026-11-09 14:06] 지은님이 들어왔습니다."], mode="normalized") == [
        msg("2026-11-09 14:06", "", "지은님이 들어왔습니다.")
    ]


# normal: the whole example file
def test_parse_messages_example_file():
    assert parse_messages(load_chat(EXAMPLE_CHAT), mode="normalized") == [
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


def test_strict_skips_empty_and_leading_lines():
    space = chr(0x3000)
    lines = ["대화 내용 저장", "", f"[{T}] 민수: 안녕", "   ", space, "반가워", ""]
    assert parse_messages(lines, mode="normalized") == [msg(T, "민수", "안녕\n반가워")]


# boundary: the indent of a next line is kept, both ends are stripped
def test_parse_messages_keeps_inner_spaces():
    assert parse_messages([f"[{T}]   민수  :   안녕  ", "    들여쓰기  "], mode="normalized") == [
        msg(T, "민수", "안녕  \n    들여쓰기")
    ]


# boundary: one string with line breaks, lines from readlines(), a generator
def test_parse_messages_other_inputs():
    want = [msg(T, "민수", "안녕\n반가워")]
    assert parse_messages(f"[{T}] 민수: 안녕\r\n반가워\r\n", mode="normalized") == want
    assert parse_messages([f"[{T}] 민수: 안녕\n", "반가워\n"], mode="normalized") == want
    assert parse_messages((x for x in [f"[{T}] 민수: 안녕", "반가워"]), mode="normalized") == want


# boundary: empty input and the input list is not changed
def test_parse_messages_empty_and_input_unchanged():
    assert parse_messages([]) == []
    assert parse_messages("") == []
    lines = [f"[{T}] 민수: 안녕", "반가워"]
    parse_messages(lines, mode="normalized")
    assert lines == [f"[{T}] 민수: 안녕", "반가워"]


# error: an item that is not a string
@pytest.mark.parametrize("bad", [b"[2026-11-09 14:05] a: b", None, 1])
def test_parse_messages_rejects_non_str(bad):
    with pytest.raises(TypeError):
        parse_messages([bad])


@pytest.mark.parametrize("line", ["Monkeys 2026-11-09", "Novice 9, 2026", "ſep 9, 2026"])
def test_date_like_prose_remains_in_message(line):
    lines = [f"[{T}] Alice: Hello", line, "[15:00] Bob: next"]
    assert parse_messages(lines, mode="normalized") == [
        msg(T, "Alice", f"Hello\n{line}"),
        msg("15:00", "Bob", "next"),
    ]


def test_digit_ending_nickname_followed_by_numeric_body():
    raw = f"[{T}] User42:123"
    assert parse_messages([raw], mode="normalized") == [msg(T, "", "User42:123")]


def test_normalized_bracketed_eta_starts_a_message():
    raw = "[ETA 3:00] confirmed  "
    report = f"[{T}] Alice: Status\r\n\r\n{raw}\n"
    assert parse_messages(report, mode="normalized") == [
        msg(T, "Alice", "Status"),
        msg("ETA 3:00", "", "confirmed"),
    ]


def test_normalized_keeps_bracket_field_raw_and_ignores_date_context():
    lines = [
        "--------------- 2026년 11월 9일 일요일 ---------------",
        "[  14:05  ] Alice: Hi",
        "[참고] 내일",
    ]
    assert parse_messages(lines, mode="normalized") == [
        msg("  14:05  ", "Alice", "Hi"),
        msg("참고", "", "내일"),
    ]


def test_date_prefix_with_many_spaces_remains_continuation():
    prose = "2026-11-09" + " " * 20_000 + "x"
    assert parse_messages([f"[{T}] Alice: Hi", prose], mode="normalized") == [
        msg(T, "Alice", f"Hi\n{prose}")
    ]


def test_many_continuations():
    parts = ["續行" * 32] * 16_000
    assert parse_messages([f"[{T}] Alice: Hi", *parts], mode="normalized") == [
        msg(T, "Alice", "\n".join(["Hi", *parts])),
    ]
