
import pytest

from chatlog_cleaner import mask_pii, normalize_time, remove_system_messages, sort_messages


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
