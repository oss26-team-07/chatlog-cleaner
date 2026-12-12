import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from chatlog_cleaner import _ai, _models, parse_messages, remove_system_messages


def test_examples_do_not_bypass_multiline_check(monkeypatch):
    def infer(url, source, context):
        return [(0, len(source), dict(time="", speaker="", text=source), "")]

    monkeypatch.setattr(_ai, "_infer_rows", infer)
    monkeypatch.setattr(_ai, "_continues", lambda *args: False)
    result = _ai.parse_batch("local", "one\ntwo", {"examples": [{}]})
    assert [(start, end) for start, end, _, _ in result] == [(0, 3), (4, 7)]


def test_changed_gap_keeps_identity_and_literal_body():
    from chatlog_cleaner._layout import infer_layout

    layout = infer_layout(["01:02 (Ara) hello", "01:03 (Ben) later", "01:04 (Ara) bye"])
    row = dict(time="01:05", speaker="", text="… listen")
    _ai._check_metadata("01:05 | (Ben) … listen", row, layout)
    assert row == dict(time="01:05", speaker="Ben", text="… listen")


def test_ai_mode_passes_original_lines_to_local_model(monkeypatch, tmp_path):
    weights = tmp_path / "model.gguf"
    executable = tmp_path / "llama-server"
    monkeypatch.setattr(_ai, "local_model_path", lambda: weights)
    monkeypatch.setattr(_ai, "llama_executable", lambda: executable)

    @contextmanager
    def server(path, model):
        assert (path, model) == (executable, weights)
        yield "http://127.0.0.1:1234"

    def complete(url, text, instructions=_ai.INSTRUCTIONS):
        assert url == "http://127.0.0.1:1234"
        source = "[01:31인사드립니다~\n[01:32] <민수> 안녕"
        data = json.loads(text)
        fields = [["01:31", "", "인사드립니다~"], ["01:32", "민수", "안녕"]]
        assert data["target"] == source
        assert instructions == _ai.INSTRUCTIONS
        return json.dumps(fields, ensure_ascii=False), False

    monkeypatch.setattr(_ai, "qwen_server", server)
    monkeypatch.setattr(_ai, "request_completion", complete)
    review = {}
    assert parse_messages(
        "[01:31인사드립니다~\r\n[01:32] <민수> 안녕", mode="ai", review=review
    ) == [
        {
            "time": "01:31",
            "speaker": "",
            "text": "인사드립니다~",
            "status": "无法确认",
            "source_lines": [1],
            "raw": "[01:31인사드립니다~",
        },
        {"time": "01:32", "speaker": "민수", "text": "안녕"},
    ]
    assert review["verified_count"] == 1
    assert review["unconfirmed_count"] == 1
    assert review["issues"][0]["source_lines"] == [1]


def test_empty_ai_input_needs_no_runtime(monkeypatch):
    monkeypatch.setattr(_ai, "llama_executable", lambda: pytest.fail("Unexpected runtime lookup"))
    assert parse_messages(["", " \t"], mode="ai") == []


def test_ai_splits_on_context_or_output_limit(monkeypatch):
    @contextmanager
    def server(*_):
        yield "local"

    calls = []

    def complete(url, text, instructions=_ai.INSTRUCTIONS):
        target = json.loads(text)["target"]
        calls.append(target)
        if "\n" in target:
            raise _ai.BatchSizeError("context exceeded")
        return "[]", target == "too long"

    monkeypatch.setattr(_ai, "qwen_server", server)
    monkeypatch.setattr(_ai, "llama_executable", lambda: None)
    monkeypatch.setattr(_ai, "local_model_path", lambda: None)
    monkeypatch.setattr(_ai, "request_completion", complete)
    review, milestones = {}, []
    result = parse_messages(
        ["first", "too long"],
        mode="ai",
        review=review,
        progress=lambda done, total: milestones.append((done, total)),
    )
    assert calls == ["first\ntoo long", "first", "too long", "too long"]
    assert [row["text"] for row in result] == ["first", "too long"]
    assert [row["source_lines"] for row in result] == [[1], [2]]
    assert review["issues"][-1]["source_lines"] == [2]
    assert "容量" in review["issues"][-1]["reason"]
    assert milestones == [(1, 2), (2, 2)]


def test_unsupported_mode_selection():
    with pytest.raises(ValueError, match="unsupported parsing mode"):
        parse_messages([], mode="other")


def test_install_ai_model_requests_one_pinned_file(monkeypatch, tmp_path):
    def download(**kwargs):
        assert kwargs == {
            "repo_id": _models.MODEL_REPO,
            "filename": _models.MODEL_FILE,
            "revision": _models.MODEL_REVISION,
            "local_dir": tmp_path,
            "token": False,
        }
        return str(tmp_path / _models.MODEL_FILE)

    monkeypatch.setattr(_models, "_hub", lambda: SimpleNamespace(hf_hub_download=download))
    assert _models.install_ai_model(tmp_path) == tmp_path / _models.MODEL_FILE


def test_existing_weights_need_no_hugging_face(monkeypatch, tmp_path):
    file = tmp_path / "existing.gguf"
    file.touch()
    monkeypatch.setenv("CHATLOG_CLEANER_MODEL", str(file))
    monkeypatch.setattr(_models, "_hub", lambda: pytest.fail("Unexpected Hugging Face import"))
    assert _models.local_model_path().samefile(file)


def test_normalized_input_skips_model_lookup(monkeypatch):
    monkeypatch.setattr(_ai, "llama_executable", lambda: pytest.fail("Unexpected runtime lookup"))
    review = {}
    rows = parse_messages(["[10:00] A: hello", "", "[10:01] B: bye"], review=review)
    assert [r["text"] for r in rows] == ["hello", "bye"]
    assert review["normalized_count"] == 2
    assert review["ai_line_count"] == 0


def test_default_routes_only_unresolved_span(monkeypatch):
    @contextmanager
    def server(*args):
        yield "local"

    def batch(url, source, context):
        assert source == "unresolved"
        assert context == {"before": first, "after": last}
        return [(0, len(source), None, "uncertain")]

    first, last = "[10:00] A: hello", "[10:01] B: bye"
    monkeypatch.setattr(_ai, "llama_executable", lambda: None)
    monkeypatch.setattr(_ai, "local_model_path", lambda: None)
    monkeypatch.setattr(_ai, "qwen_server", server)
    monkeypatch.setattr(_ai, "parse_batch", batch)
    review = {}
    rows = parse_messages([first, "unresolved", last], review=review)
    assert [row["text"] for row in rows] == ["hello", "unresolved", "bye"]
    assert rows[1]["source_lines"] == [2]
    assert rows[1]["status"] == "无法确认"
    assert review["normalized_count"] == 2
    assert review["ai_line_count"] == 1
    assert [s["route"] for s in review["sources"]] == ["normalized", "ai", "normalized"]


@pytest.mark.parametrize("mode", ["default", "normalized"])
@pytest.mark.parametrize("missing", ["runtime", "weights", "dependency"])
def test_missing_local_ai_preserves_only_unresolved_lines(monkeypatch, tmp_path, mode, missing):
    monkeypatch.setenv("CHATLOG_CLEANER_LLAMA", str(tmp_path / "missing"))
    if missing != "runtime":
        monkeypatch.setattr(_ai, "llama_executable", lambda: None)
        monkeypatch.setenv("CHATLOG_CLEANER_MODEL", str(tmp_path / "missing.gguf"))
    if missing == "dependency":
        monkeypatch.delenv("CHATLOG_CLEANER_MODEL")

        def unavailable():
            raise _models.ModelUnavailable("missing hub")

        monkeypatch.setattr(_models, "_hub", unavailable)

    quote = "  “지은님이 들어왔습니다”라는 알림을 봤어요.  "
    lines = ["[10:01] A: hi", quote, "", "[10:02] B: hello", "[10:03] A: bye", "???"]
    review, progress = {}, []
    rows = parse_messages(lines, mode=mode, review=review,
                          progress=lambda done, total: progress.append((done, total)))
    assert [r["text"] for r in rows] == ["hi", quote, "hello", "bye", "???"]
    assert rows[1]["raw"] == quote
    assert rows[1]["status"] == "无法确认"
    assert [row["source_lines"] for row in rows if "status" in row] == [[2], [6]]
    assert review["fallback_count"] == review["unconfirmed_count"] == 2
    assert review["normalized_count"] == review["verified_count"] == 3
    assert review["ai_line_count"] == review["batches"] == 0
    assert progress[-1] == (6, 6)
    assert remove_system_messages(rows) == rows
    with pytest.raises((FileNotFoundError, _models.ModelUnavailable)):
        parse_messages(lines, mode="ai")


def test_notice_decision_uses_original_text_and_requires_agreement(monkeypatch):
    from contextlib import nullcontext

    notice = "[14:06] 지은님이 들어왔습니다."
    quote = "“지은님이 들어왔습니다”라는 알림을 봤어요."
    lines = [notice, quote, "안녕하세요"]
    monkeypatch.setattr(_ai, "llama_executable", lambda: None)
    monkeypatch.setattr(_ai, "local_model_path", lambda: None)
    monkeypatch.setattr(_ai, "qwen_server", lambda *_: nullcontext("local"))
    monkeypatch.setattr(_ai, "parse_batch", lambda _, s, c: [(0, len(s), None, "uncertain")])

    def judge(url, data, prompt):
        assert data["target"] in (notice, quote)
        if prompt == _ai.CHECK_AUTHOR and data["target"] == quote:
            return ["no"]
        return ["yes"]

    monkeypatch.setattr(_ai, "_ask", judge)
    rows = parse_messages(lines)
    assert rows[0]["is_system"] is True
    assert rows[1]["is_system"] is False
    assert remove_system_messages(rows) == rows[1:]
    assert rows[1]["raw"] == quote and rows[1]["source_lines"] == [2]


def test_unconfirmed_and_explicit_non_system_rows_are_protected():
    notice = {"speaker": "", "text": "지은님이 들어왔습니다."}
    unknown = dict(notice, status="无法确认")
    person = dict(notice, is_system=False)
    assert remove_system_messages([unknown, notice, person]) == [unknown, person]


def test_inference_failure_is_not_a_missing_model(monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(_ai, "llama_executable", lambda: None)
    monkeypatch.setattr(_ai, "local_model_path", lambda: None)
    monkeypatch.setattr(_ai, "qwen_server", lambda *_: nullcontext("local"))

    def fail(*args):
        raise _ai.ModelError("connection lost")

    monkeypatch.setattr(_ai, "parse_batch", fail)
    with pytest.raises(_ai.ModelError, match="connection lost"):
        parse_messages(["unresolved"])


def test_direct_request_requires_nonempty_rows_without_thinking(monkeypatch):
    from io import BytesIO

    def inspect_request(request, timeout):
        data = json.loads(request.data)
        assert data["chat_template_kwargs"]["enable_thinking"] is False
        assert data["messages"][-1] == {"role": "user", "content": "unknown"}
        assert 'ws message (' in data["grammar"].splitlines()[0]
        answer = {"message": {"content": '[["","","unknown"]]'}, "finish_reason": "stop"}
        return BytesIO(json.dumps({"choices": [answer]}).encode())

    monkeypatch.setattr(_ai.LOCAL_HTTP, "open", inspect_request)
    rows = _ai.parse_batch("http://localhost", "unknown", {})
    assert rows[0][2] == {"time": "", "speaker": "", "text": "unknown"}


def test_auto_routes_broken_metadata_and_keeps_delimiter_out_of_sender(monkeypatch):
    from contextlib import nullcontext

    lines = [
        "[12:00] Lee: first message",
        "[12:01] Mei: second message",
        "[12:02] someone entered the chat",
        "[12:03 Mei: enclosed body",
        "[12:04] Lee: message 4",
        "[12:05] Mei: message 5",
    ]
    seen = []
    monkeypatch.setattr(_ai, "llama_executable", lambda: None)
    monkeypatch.setattr(_ai, "local_model_path", lambda: None)
    monkeypatch.setattr(_ai, "qwen_server", lambda *_: nullcontext("local"))

    def complete(url, data, instruction):
        seen.append(data["target"])
        return [["12:02", "", "someone entered the chat"], ["12:03", "Mei", "enclosed body"]]

    monkeypatch.setattr(_ai, "_ask", complete)
    review = {}
    result = parse_messages(lines, review=review)
    assert seen == ["\n".join(lines[2:4])]
    assert [r["speaker"] for r in result] == ["Lee", "Mei", "", "Mei", "Lee", "Mei"]
    assert review["ai_line_count"] == 2
    assert result[3]["text"] == "enclosed body"


def test_invalid_ai_quote_does_not_hide_later_rows(monkeypatch):
    answers = [["", "", "invented"], ["12:10", "Bo", "actual"]]
    monkeypatch.setattr(_ai, "_ask", lambda *args: answers)
    rows = _ai.parse_batch("local", "lost\n12:10 Bo actual", {})
    assert rows[0][2] is None and rows[0][:2] == (0, len("lost"))
    assert rows[1][2] == {"time": "12:10", "speaker": "Bo", "text": "actual"}


def test_retry_targets_only_unmatched_source(monkeypatch):
    calls = []

    def answer(url, data, instruction):
        calls.append(data["target"])
        if len(calls) == 1:
            return [["10:00", "A", "hello"], ["10:02", "B", "bye"]]
        return [["10:01", "B", "hi"]]

    monkeypatch.setattr(_ai, "_ask", answer)
    source = "10:00 A hello\n10:01 B hi\n10:02 B bye"
    results = _ai.parse_batch("local", source, {})
    assert calls == [source, "10:01 B hi"]
    assert [row["text"] for _, _, row, _ in results] == ["hello", "hi", "bye"]
    assert [source[lo:hi] for lo, hi, _, _ in results] == source.splitlines()
