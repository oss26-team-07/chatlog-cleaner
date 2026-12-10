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


def compat(lines):
    return parse_messages(lines, compatible=True)


def msg(time, speaker, text):
    return {"time": time, "speaker": speaker, "text": text}


# normal: the examples from the docstring
def test_parse_messages_docstring_examples():
    assert parse_messages([f"[{T}] 민수: 안녕"]) == [msg(T, "민수", "안녕")]
    assert parse_messages([f"[{T}] 민수: 안녕", "반가워"]) == [msg(T, "민수", "안녕\n반가워")]
    assert parse_messages(["[2026-11-09 14:06] 지은님이 들어왔습니다."]) == [
        msg("2026-11-09 14:06", "", "지은님이 들어왔습니다.")]
    assert compat(["2026년 11월 9일 일요일", "[민수] [오후 2:05] 안녕"]) == [
        msg("2026-11-09 오후 2:05", "민수", "안녕")]


# normal: the whole example file
def test_parse_messages_example_file():
    assert parse_messages(load_chat(EXAMPLE_CHAT)) == [
        msg("2026-11-09 14:05", "민수", "안녕하세요"),
        msg("2026-11-09 14:06", "", "지은님이 들어왔습니다."),
        msg("2026.11.9 오후 2:07", "지은", "Hi, nice to meet you!"),
        msg("2026-11-09 14:08", "민수", "연락처는 010-1234-5678이고\n메일은 minsu@example.com입니다."),
        msg("2026년 11월 9일 오후 2:06", "지은", "회의 시간: 3시"),
        msg("11/09/2026 2:10 PM", "민수", "OK, see you"),
    ]


# normal: every way of writing the colon after the speaker
@pytest.mark.parametrize("rest", ["민수: 안녕", "민수 : 안녕", "민수:안녕", "민수：안녕", "민수 ： 안녕"])
def test_parse_messages_speaker_colons(rest):
    assert compat([f"[{T}] {rest}"]) == [msg(T, "민수", "안녕")]


# normal: colons in the content and in the time stay where they are
def test_parse_messages_colons_in_content_and_time():
    assert compat([f"[{T}] 민수: 회의 시간: 3:00"]) == [msg(T, "민수", "회의 시간: 3:00")]
    assert compat(["[2026.11.9 오후 2:07] 지은: Hi"]) == [
        msg("2026.11.9 오후 2:07", "지은", "Hi")]


# normal: a colon of a URL or a clock time is not a speaker mark
def test_parse_messages_url_and_clock_are_not_speakers():
    for body in ("링크 http://example.com", "회의는 3:00에 시작"):
        raw = f"[{T}] {body}"
        assert compat([raw]) == [
            {**msg(T, "", body), "unparsed": [{"line_number": 1, "raw_line": raw}]}]


@pytest.mark.parametrize("line", [f"［{T}］ 민수: 안녕", f"【{T}】 민수: 안녕",
                                  f"〔{T}〕 민수: 안녕"])
def test_parse_messages_other_brackets(line):
    assert compat([line]) == [msg(T, "민수", "안녕")]


@pytest.mark.parametrize("body", ["안녕", "see [note]"])
def test_parse_messages_repairs_missing_close_before_clear_speaker(body):
    assert compat([f"[{T} 민수: {body}"]) == [msg(T, "민수", body)]


# normal: KakaoTalk PC, the date comes from the date line before it
def test_parse_messages_kakaotalk_pc():
    lines = ["--------------- 2026년 11월 9일 일요일 ---------------",
             "[민수] [오후 2:05] 안녕", "[지은] [오후 2:06] 반가워",
             "--------------- 2026년 11월 10일 월요일 ---------------",
             "[민수] [오전 9:00] 좋은 아침"]
    assert compat(lines) == [msg("2026-11-09 오후 2:05", "민수", "안녕"),
                                     msg("2026-11-09 오후 2:06", "지은", "반가워"),
                                     msg("2026-11-10 오전 9:00", "민수", "좋은 아침")]


# boundary: a time without a date and no date line before it is kept
def test_parse_messages_time_without_date_line():
    assert compat(["[민수] [오후 2:05] 안녕"]) == [msg("오후 2:05", "민수", "안녕")]


# normal: KakaoTalk mobile, with a system message
def test_parse_messages_kakaotalk_mobile():
    lines = ["2026년 11월 9일 일요일",
             "2026년 11월 9일 오후 2:05, 민수 : 안녕",
             "2026년 11월 9일 오후 2:06, 지은님이 들어왔습니다."]
    assert compat(lines) == [
        msg("2026년 11월 9일 오후 2:05", "민수", "안녕"),
        msg("2026년 11월 9일 오후 2:06", "", "지은님이 들어왔습니다.")]


# normal: date and time with no brackets need a speaker
def test_parse_messages_no_brackets():
    assert compat([f"{T} 민수: 안녕"]) == [msg(T, "민수", "안녕")]
    assert compat([f"[{T}] 민수: 내일", "2026-11-10 14:00에 만나요"]) == [
        msg(T, "민수", "내일\n2026-11-10 14:00에 만나요")]


# normal: date lines in many forms are skipped
@pytest.mark.parametrize("date_line", [
    "2026년 11월 9일 일요일", "--------------- 2026년 11월 9일 일요일 ---------------",
    "2026-11-09", "2026. 11. 9. (일)", "2026/11/09 Sun", "11/09/2026",
    "2026年11月9日 星期日", "Sunday, November 9, 2026", "9 Nov 2026", "=== Nov 9th, 2026 ===",
])
def test_parse_messages_date_lines(date_line):
    assert compat([date_line]) == []
    assert compat([date_line, "[오후 2:05] 민수: 안녕"]) == [
        msg("2026-11-09 오후 2:05", "민수", "안녕")]


# normal: IRC logs: <nick>, mode signs, colons in the text, actions, notices
def test_parse_messages_irc():
    lines = ["[01:34] <yemharc> bundo, 안녕하세요 :)",
             "[01:35] <@bundo> 시간: 8시",
             "=== bundo is now known as bundo_away",
             "[06:24]  * angrystar slaps bundo around a bit"]
    assert compat(lines) == [msg("01:34", "yemharc", "bundo, 안녕하세요 :)"),
                                     msg("01:35", "bundo", "시간: 8시"),
                                     msg("01:35", "", "=== bundo is now known as bundo_away"),
                                     msg("06:24", "angrystar", "slaps bundo around a bit")]


# boundary: an IRC notice before the first message is skipped
def test_parse_messages_irc_notice_first():
    notice = "=== a is now known as b"
    assert compat([notice, "[01:34] <a> hi"]) == [
        {**msg("", "", notice), "unparsed": [{"line_number": 1, "raw_line": notice}]},
        msg("01:34", "a", "hi"),
    ]


# boundary: a date that does not exist is content, not a date line
def test_parse_messages_impossible_date_is_content():
    assert compat([f"[{T}] 민수: 날짜", "2026년 13월 40일"]) == [
        msg(T, "민수", "날짜\n2026년 13월 40일")]


# boundary: text in brackets that is not a time stays in the message
def test_parse_messages_bracket_without_time_is_next_line():
    raw = "[참고] 내일"
    assert compat([f"[{T}] 민수: 안녕", raw]) == [
        {**msg(T, "민수", f"안녕\n{raw}"),
         "unparsed": [{"line_number": 2, "raw_line": raw}]}]


def test_strict_skips_empty_and_leading_lines():
    space = chr(0x3000)
    lines = ["대화 내용 저장", "", f"[{T}] 민수: 안녕", "   ", space, "반가워", ""]
    assert parse_messages(lines) == [msg(T, "민수", "안녕\n반가워")]


# boundary: the indent of a next line is kept, both ends are stripped
def test_parse_messages_keeps_inner_spaces():
    assert compat([f"[{T}]   민수  :   안녕  ", "    들여쓰기  "]) == [
        msg(T, "민수", "안녕  \n    들여쓰기")]


# boundary: BOM and zero-width space at the start of a line
def test_parse_messages_invisible_characters():
    bom, zwsp = chr(0xFEFF), chr(0x200B)
    assert compat([bom + zwsp + f"[{T}] 민수: 안녕" + zwsp]) == [msg(T, "민수", "안녕")]


# boundary: one string with line breaks, lines from readlines(), a generator
def test_parse_messages_other_inputs():
    want = [msg(T, "민수", "안녕\n반가워")]
    assert compat(f"[{T}] 민수: 안녕\r\n반가워\r\n") == want
    assert compat([f"[{T}] 민수: 안녕\n", "반가워\n"]) == want
    assert compat(x for x in [f"[{T}] 민수: 안녕", "반가워"]) == want


# boundary: empty input and the input list is not changed
def test_parse_messages_empty_and_input_unchanged():
    assert compat([]) == []
    assert compat("") == []
    lines = [f"[{T}] 민수: 안녕", "반가워"]
    compat(lines)
    assert lines == [f"[{T}] 민수: 안녕", "반가워"]


# error: an item that is not a string
@pytest.mark.parametrize("bad", [b"[2026-11-09 14:05] a: b", None, 1])
def test_parse_messages_rejects_non_str(bad):
    with pytest.raises(TypeError):
        compat([bad])


@pytest.mark.parametrize("line", ["Monkeys 2026-11-09", "Novice 9, 2026", "ſep 9, 2026"])
@pytest.mark.parametrize("compatible", [False, True])
def test_date_like_prose_remains_in_message(line, compatible):
    lines = [f"[{T}] Alice: Hello", line, "[15:00] Bob: next"]
    assert parse_messages(lines, compatible=compatible) == [
        msg(T, "Alice", f"Hello\n{line}"), msg("15:00", "Bob", "next"),
    ]


def test_digit_ending_nickname_followed_by_numeric_body():
    raw = f"[{T}] User42:123"
    assert parse_messages([raw]) == [msg(T, "", "User42:123")]
    assert compat([raw]) == [msg(T, "User42", "123")]


def test_bracketed_eta_has_mode_specific_behavior():
    raw = "[ETA 3:00] confirmed  "
    report = f"[{T}] Alice: Status\r\n\r\n{raw}\n"
    assert parse_messages(report) == [
        msg(T, "Alice", "Status"), msg("ETA 3:00", "", "confirmed"),
    ]
    assert compat(report) == [
        {**msg(T, "Alice", "Status\n[ETA 3:00] confirmed"),
         "unparsed": [{"line_number": 3, "raw_line": raw}]},
    ]


@pytest.mark.parametrize("header", [f"[{T} Alice:hello", f"{T}] Alice: hello", f"[{T}］ Alice: hello"])
def test_ambiguous_header_starts_no_timed_message(header):
    raw = f"  {header}  "
    assert compat(["", raw]) == [
        {**msg("", "", raw.strip()), "unparsed": [{"line_number": 2, "raw_line": raw}]},
    ]


def test_default_keeps_bracket_field_raw_and_ignores_date_context():
    lines = ["--------------- 2026년 11월 9일 일요일 ---------------",
             "[  14:05  ] Alice: Hi", "[참고] 내일"]
    assert parse_messages(lines) == [
        msg("  14:05  ", "Alice", "Hi"), msg("참고", "", "내일"),
    ]


def test_separator_closes_previous_buffer_in_compatible_mode():
    lines = ["[12:34] Alice: Hi", "November 9, 2026", "orphan", "[15:00] Bob: next"]
    assert compat(lines) == [
        msg("12:34", "Alice", "Hi"),
        {**msg("", "", "orphan"), "unparsed": [{"line_number": 3, "raw_line": "orphan"}]},
        msg("2026-11-09 15:00", "Bob", "next"),
    ]


def test_date_prefix_with_many_spaces_remains_continuation():
    prose = "2026-11-09" + " " * 20_000 + "x"
    assert compat([f"[{T}] Alice: Hi", prose]) == [msg(T, "Alice", f"Hi\n{prose}")]


@pytest.mark.parametrize("compatible", [False, True])
def test_many_continuations(compatible):
    parts = ["續行" * 32] * 16_000
    assert parse_messages([f"[{T}] Alice: Hi", *parts], compatible=compatible) == [
        msg(T, "Alice", "\n".join(["Hi", *parts])),
    ]
