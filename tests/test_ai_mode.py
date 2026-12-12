import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from chatlog_cleaner import _ai, _models, parse_messages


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
        quotes = source.split("\n")
        data = json.loads(text)
        fields = [["01:31", "", "인사드립니다~"], ["01:32", "민수", "안녕"]]
        if instructions == _ai.INSTRUCTIONS:
            assert data["target"] == quotes
            rows = fields
        else:
            assert data["target"] == source
            if instructions == _ai.OBSERVE:
                return "Two messages", False
            if instructions == _ai.BOUNDARIES:
                rows = quotes
            else:
                assert instructions == _ai.RECHECK_INSTRUCTIONS
                assert "observations" not in data
                rows = [[q, *f] for q, f in zip(quotes, fields)]
        return json.dumps(rows, ensure_ascii=False), False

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
        if instructions == _ai.OBSERVE:
            calls.append(target)
            if "\n" in target:
                raise _ai.BatchSizeError("context exceeded")
            return "Notes", False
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
