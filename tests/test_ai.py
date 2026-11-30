from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from owvn_core import ai
from owvn_core.rpc import RpcError, RpcServer
from owvn_core.validation import validate_bundle


class FakeAIHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    response_text = '{"title":"Lanterns","summary":"A quiet test.","beats":[{"speaker":"mara","text":"Hello there."},{"speaker":"narrator","text":"The rain answered."}]}'
    models = ["test/model"]
    last_auth = None
    last_payload = None
    calls = 0
    responses: list[str] = []
    fail_status = 0
    fail_body = ""

    def log_message(self, format, *args):
        return

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        FakeAIHandler.last_auth = self.headers.get("Authorization")
        if self.path.endswith("/models"):
            self._send(200, {"data": [{"id": name} for name in FakeAIHandler.models]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        FakeAIHandler.calls += 1
        FakeAIHandler.last_auth = self.headers.get("Authorization")
        length = int(self.headers.get("Content-Length", "0"))
        FakeAIHandler.last_payload = json.loads(self.rfile.read(length))
        if not self.path.endswith("/chat/completions"):
            self._send(404, {"error": "not found"})
            return
        if FakeAIHandler.fail_status:
            body = {"error": FakeAIHandler.fail_body}
            self._send(FakeAIHandler.fail_status, body)
            return
        content = FakeAIHandler.responses.pop(0) if FakeAIHandler.responses else FakeAIHandler.response_text
        self._send(
            200,
            {
                "model": "test/model",
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            },
        )


@pytest.fixture()
def fake_ai():
    FakeAIHandler.response_text = '{"title":"Lanterns","summary":"A quiet test.","beats":[{"speaker":"mara","text":"Hello there."},{"speaker":"narrator","text":"The rain answered."}]}'
    FakeAIHandler.models = ["test/model"]
    FakeAIHandler.last_auth = None
    FakeAIHandler.last_payload = None
    FakeAIHandler.calls = 0
    FakeAIHandler.responses = []
    FakeAIHandler.fail_status = 0
    FakeAIHandler.fail_body = ""
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAIHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "baseUrl": f"http://127.0.0.1:{server.server_port}/v1",
            "server": server,
            "handler": FakeAIHandler,
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture()
def server(tmp_path: Path, fake_ai) -> RpcServer:
    rpc = RpcServer()
    rpc.handle("project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    return rpc


def provider(fake_ai, **extra):
    return {"baseUrl": fake_ai["baseUrl"], "model": "test/model", "timeout": 10, **extra}


def test_provider_urls_allow_loopback_and_require_https_for_remote() -> None:
    assert ai.normalize_base_url("http://127.0.0.1:5001") == "http://127.0.0.1:5001/v1"
    assert ai.normalize_base_url("http://localhost:5001/v1/") == "http://localhost:5001/v1"
    assert ai.normalize_base_url("https://models.example.com/v1") == "https://models.example.com/v1"
    with pytest.raises(ai.AIInputError):
        ai.normalize_base_url("http://models.example.com/v1")
    with pytest.raises(ai.AIInputError):
        ai.normalize_base_url("https://user:secret@models.example.com/v1")
    with pytest.raises(ai.AIInputError):
        ai.normalize_base_url("https://models.example.com/v1?key=secret")
    with pytest.raises(ai.AIInputError):
        ai.normalize_base_url("http://127.0.0.1:99999/v1")
    with pytest.raises(ai.AIInputError):
        ai.normalize_base_url("http://[::1/v1")


def test_provider_error_body_redacts_credentials() -> None:
    text = ai._safe_error_body("bad secret-key; Authorization: Bearer abcdefghijkl", "secret-key")
    assert "secret-key" not in text
    assert "abcdefghijkl" not in text
    assert "[redacted]" in text


def test_provider_http_error_does_not_echo_key(server: RpcServer, fake_ai) -> None:
    fake_ai["handler"].fail_status = 401
    fake_ai["handler"].fail_body = "bad token Bearer secret-key"
    with pytest.raises(RpcError) as caught:
        server.handle(
            "ai.propose",
            {"operation": "dialogue.draft", "prompt": "Rain.", "provider": provider(fake_ai, apiKey="secret-key")},
        )
    assert caught.value.code == -32010
    assert "secret-key" not in caught.value.message
    assert "[redacted]" in caught.value.message


def test_status_lists_models_without_exposing_key(server: RpcServer, fake_ai) -> None:
    result = server.handle("ai.status", {"provider": provider(fake_ai, apiKey="secret-key")})
    assert result["ok"] is True
    assert result["models"] == ["test/model"]
    assert result["model"] == "test/model"
    assert "secret-key" not in json.dumps(result)
    assert fake_ai["handler"].last_auth == "Bearer secret-key"


def test_status_reports_unreachable_endpoint(server: RpcServer) -> None:
    result = server.handle("ai.status", {"provider": {"baseUrl": "http://127.0.0.1:9/v1", "timeout": 5}})
    assert result["ok"] is False
    assert "Could not reach" in result["error"]


def test_propose_stages_valid_dialogue_without_writing(server: RpcServer, fake_ai) -> None:
    before = len(server.store.bundle.dialogues)
    proposal = server.handle(
        "ai.propose",
        {
            "operation": "dialogue.draft",
            "prompt": "Mara waits with a lantern.",
            "title": "Lanterns",
            "provider": provider(fake_ai),
        },
    )
    assert proposal["token"].startswith("ai_")
    assert proposal["targetId"] == "lanterns"
    assert proposal["record"]["id"] == "lanterns"
    assert proposal["record"]["nodes"][0]["speaker"] == "mara"
    assert proposal["record"]["nodes"][0]["next"] == "n2"
    assert proposal["record"]["nodes"][2]["type"] == "end"
    assert proposal["record"]["nodes"][1].get("speaker") is None
    assert len(server.store.bundle.dialogues) == before
    assert not (server.store.content_dir / "dialogues" / "lanterns.json").exists()


def test_apply_writes_once_and_consumes_token(server: RpcServer, fake_ai) -> None:
    before = len(server.store.bundle.dialogues)
    proposal = server.handle(
        "ai.propose",
        {"operation": "dialogue.draft", "prompt": "Lanterns.", "provider": provider(fake_ai)},
    )
    applied = server.handle("ai.apply", {"token": proposal["token"]})
    assert applied["ok"] is True
    assert applied["targetId"] == "lanterns"
    assert len(server.store.bundle.dialogues) == before + 1
    assert (server.store.content_dir / "dialogues" / "lanterns.json").is_file()
    assert applied["snapshot"]["summary"]["counts"]["dialogues"] == before + 1
    issues = validate_bundle(server.store.project, server.store.bundle)
    assert not any(issue.code == "dialogue.no_end" for issue in issues)
    with pytest.raises(RpcError) as caught:
        server.handle("ai.apply", {"token": proposal["token"]})
    assert caught.value.code == -32011


def test_apply_rejects_stale_proposal(server: RpcServer, fake_ai) -> None:
    proposal = server.handle(
        "ai.propose",
        {"operation": "dialogue.draft", "prompt": "Lanterns.", "provider": provider(fake_ai)},
    )
    character = server.store.bundle.characters[0]
    changed = character.model_copy(update={"description": "Changed while drafting."})
    with server.store.lock():
        server.store.save_record("characters", changed)
    with pytest.raises(RpcError) as caught:
        server.handle("ai.apply", {"token": proposal["token"]})
    assert caught.value.code == -32012
    assert not (server.store.content_dir / "dialogues" / "lanterns.json").exists()


def test_discard_and_unknown_token(server: RpcServer, fake_ai) -> None:
    proposal = server.handle(
        "ai.propose",
        {"operation": "dialogue.draft", "prompt": "Lanterns.", "provider": provider(fake_ai)},
    )
    assert server.handle("ai.discard", {"token": proposal["token"]}) == {"discarded": True}
    assert server.handle("ai.discard", {"token": proposal["token"]}) == {"discarded": False}
    with pytest.raises(RpcError) as caught:
        server.handle("ai.apply", {"token": proposal["token"]})
    assert caught.value.code == -32011


def test_unknown_speaker_falls_back_to_narrator(server: RpcServer, fake_ai) -> None:
    fake_ai["handler"].response_text = json.dumps(
        {
            "title": "Rain",
            "summary": "A test.",
            "beats": [
                {"speaker": "ren", "text": "Who is there?"},
                {"speaker": "Mara", "text": "Only the rain."},
            ],
        }
    )
    proposal = server.handle(
        "ai.propose",
        {"operation": "dialogue.draft", "prompt": "Rain.", "provider": provider(fake_ai)},
    )
    assert proposal["record"]["nodes"][0].get("speaker") is None
    assert proposal["record"]["nodes"][1]["speaker"] == "mara"
    assert proposal["warnings"] == ["Unknown speaker 'ren' was rendered as narrator."]


def test_invalid_model_json_is_rejected(server: RpcServer, fake_ai) -> None:
    fake_ai["handler"].response_text = "not json at all"
    with pytest.raises(RpcError) as caught:
        server.handle(
            "ai.propose",
            {"operation": "dialogue.draft", "prompt": "Rain.", "provider": provider(fake_ai)},
        )
    assert caught.value.code == -32010
    assert "JSON" in caught.value.message


def test_invalid_json_is_retried_once(server: RpcServer, fake_ai) -> None:
    fake_ai["handler"].responses = [
        "{\"title\": \"Broken\", \"beats\": [}",
        json.dumps({"title": "Recovered", "beats": [{"speaker": "mara", "text": "Again."}]}),
    ]
    proposal = server.handle(
        "ai.propose",
        {"operation": "dialogue.draft", "prompt": "Rain.", "provider": provider(fake_ai)},
    )
    assert proposal["targetId"] == "recovered"
    assert fake_ai["handler"].calls == 2
    assert "previous attempt" in fake_ai["handler"].last_payload["messages"][-1]["content"]
    assert len(fake_ai["handler"].last_payload["messages"]) == 3


def test_prompt_limit_and_unknown_operation(server: RpcServer, fake_ai) -> None:
    with pytest.raises(RpcError) as caught:
        server.handle(
            "ai.propose",
            {"operation": "dialogue.draft", "prompt": "x" * 4001, "provider": provider(fake_ai)},
        )
    assert caught.value.code == -32602
    with pytest.raises(RpcError) as caught:
        server.handle(
            "ai.propose",
            {"operation": "scene.generate", "prompt": "x", "provider": provider(fake_ai)},
        )
    assert caught.value.code == -32602


def test_markdown_fence_is_tolerated(server: RpcServer, fake_ai) -> None:
    fake_ai["handler"].response_text = "```json\n" + json.dumps(
        {"title": "Fenced", "summary": "A test.", "beats": [{"speaker": "mara", "text": "Yes."}]}
    ) + "\n```"
    proposal = server.handle(
        "ai.propose",
        {"operation": "dialogue.draft", "prompt": "Fenced.", "provider": provider(fake_ai)},
    )
    assert proposal["targetId"] == "fenced"
    assert proposal["record"]["nodes"][0]["text"] == "Yes."
