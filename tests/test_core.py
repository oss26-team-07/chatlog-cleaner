from pathlib import Path

import pytest

from chatlog_cleaner import load_chat, mask_pii, sort_messages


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
