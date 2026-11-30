"""Local-first AI writing support with a strict, reviewable output boundary.

The module talks to any OpenAI-compatible chat endpoint. It never edits a
project directly: callers receive a validated dialogue draft, stage it, and
apply it only after an explicit approval.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import time
import unicodedata
from dataclasses import dataclass
from typing import Any
from urllib import error, request
from urllib.parse import urlsplit, urlunsplit

from pydantic import ValidationError as PydanticValidationError

from .models import Dialogue, dump
from .store import ProjectStore

DEFAULT_AI_BASE_URL = "http://127.0.0.1:5001/v1"
AI_REQUEST_LIMIT = 2_000_000
AI_ERROR_LIMIT = 600
AI_PROMPT_LIMIT = 4_000
AI_BEAT_LIMIT = 16


class AIError(Exception):
    """Base class for safe, user-facing AI failures."""


class AIInputError(AIError):
    """A provider or prompt parameter is invalid."""


class AIUnavailable(AIError):
    """The endpoint could not be reached or returned an unusable response."""


@dataclass(slots=True)
class AIProvider:
    base_url: str
    model: str
    api_key: str
    temperature: float
    max_tokens: int
    timeout: float

    def safe(self) -> dict[str, Any]:
        return {
            "baseUrl": self.base_url,
            "model": self.model,
            "temperature": self.temperature,
            "maxTokens": self.max_tokens,
        }


@dataclass(slots=True)
class AIResponse:
    content: str
    model: str
    usage: dict[str, Any] | None
    elapsed_ms: int


def _as_float(value: Any, default: float, *, minimum: float, maximum: float, label: str) -> float:
    if value is None or value == "":
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise AIInputError(f"{label} must be a number") from exc
    if parsed < minimum or parsed > maximum:
        raise AIInputError(f"{label} must be between {minimum:g} and {maximum:g}")
    return parsed


def _as_int(value: Any, default: int, *, minimum: int, maximum: int, label: str) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise AIInputError(f"{label} must be a whole number")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise AIInputError(f"{label} must be a whole number") from exc
    if parsed < minimum or parsed > maximum:
        raise AIInputError(f"{label} must be between {minimum} and {maximum}")
    return parsed


def _local_host(host: str | None) -> bool:
    if not host:
        return False
    name = host.strip("[]").lower()
    if name == "localhost" or name.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def normalize_base_url(value: Any) -> str:
    raw = str(value or DEFAULT_AI_BASE_URL).strip()
    if len(raw) > 500:
        raise AIInputError("AI endpoint is too long")
    try:
        parts = urlsplit(raw)
        host = parts.hostname
        parts.port  # validate the port range before building a request
    except ValueError as exc:
        raise AIInputError("AI endpoint is not a valid URL") from exc
    if parts.scheme not in {"http", "https"} or not host:
        raise AIInputError("AI endpoint must be an http:// or https:// URL")
    if parts.username or parts.password:
        raise AIInputError("AI endpoint must not contain embedded credentials")
    if parts.query or parts.fragment:
        raise AIInputError("AI endpoint must not contain a query or fragment")
    if parts.scheme == "http" and not _local_host(host):
        raise AIInputError("Remote AI endpoints must use HTTPS")
    path = parts.path.rstrip("/")
    marker = "/chat/completions"
    if path.endswith(marker):
        path = path[: -len(marker)]
    if not path.endswith("/v1"):
        path = path + "/v1"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def provider_from_params(raw: Any) -> AIProvider:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise AIInputError("provider must be an object")
    base_url = normalize_base_url(raw.get("baseUrl"))
    model = str(raw.get("model") or "").strip()
    if len(model) > 200:
        raise AIInputError("AI model name is too long")
    api_key = str(raw.get("apiKey") or os.environ.get("OWVN_AI_API_KEY") or "").strip()
    if len(api_key) > 1_000:
        raise AIInputError("AI API key is too long")
    temperature = _as_float(raw.get("temperature"), 0.7, minimum=0.0, maximum=2.0, label="Temperature")
    max_tokens = _as_int(raw.get("maxTokens"), 800, minimum=64, maximum=2_048, label="Maximum tokens")
    timeout = _as_float(raw.get("timeout"), 120.0, minimum=5.0, maximum=300.0, label="Timeout")
    return AIProvider(
        base_url=base_url,
        model=model,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = request.build_opener(_NoRedirect())


def _safe_error_body(body: str, secret: str = "") -> str:
    text = " ".join(body.split())
    if secret:
        text = text.replace(secret, "[redacted]")
    text = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}", "Bearer [redacted]", text)
    if len(text) > AI_ERROR_LIMIT:
        text = text[:AI_ERROR_LIMIT] + "..."
    return text


def _request_json(
    provider: AIProvider,
    method: str,
    suffix: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = provider.base_url + suffix
    data = None
    headers = {
        "Accept": "application/json",
        "User-Agent": "OWVN-Studio/0.1",
    }
    if provider.api_key:
        headers["Authorization"] = "Bearer " + provider.api_key
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = request.Request(url, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(req, timeout=provider.timeout) as response:
            raw = response.read(AI_REQUEST_LIMIT + 1)
    except error.HTTPError as exc:
        try:
            detail = _safe_error_body(exc.read(AI_ERROR_LIMIT * 2).decode("utf-8", "replace"), provider.api_key)
        except Exception:
            detail = ""
        message = f"AI endpoint returned HTTP {exc.code}"
        if detail:
            message += ": " + detail
        raise AIUnavailable(message) from exc
    except (error.URLError, TimeoutError, socket.timeout, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise AIUnavailable(f"Could not reach the AI endpoint at {provider.base_url}: {reason}") from exc
    if len(raw) > AI_REQUEST_LIMIT:
        raise AIUnavailable("AI endpoint response is larger than the 2 MB limit")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AIUnavailable("AI endpoint returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise AIUnavailable("AI endpoint returned an unexpected response")
    return value


def list_models(provider: AIProvider) -> list[str]:
    payload = _request_json(provider, "GET", "/models")
    entries = payload.get("data")
    models: list[str] = []
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict):
                name = entry.get("id")
                if isinstance(name, str) and name.strip() and name.strip() not in models:
                    models.append(name.strip())
    return models


def status(provider: AIProvider) -> dict[str, Any]:
    started = time.monotonic()
    models = list_models(provider)
    selected = provider.model or (models[0] if models else "")
    return {
        "ok": True,
        "baseUrl": provider.base_url,
        "model": selected,
        "models": models,
        "latencyMs": int((time.monotonic() - started) * 1000),
    }


def _content_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


def chat(
    provider: AIProvider,
    messages: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> AIResponse:
    model = provider.model
    if not model:
        models = list_models(provider)
        if not models:
            raise AIUnavailable("The AI endpoint did not report a loaded model")
        model = models[0]
    payload = {
        "model": model,
        "messages": messages,
        "temperature": provider.temperature if temperature is None else temperature,
        "max_tokens": min(max_tokens or provider.max_tokens, 2_048),
        "stream": False,
    }
    started = time.monotonic()
    response = _request_json(provider, "POST", "/chat/completions", payload)
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise AIUnavailable("AI endpoint returned no completion choices")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise AIUnavailable("AI endpoint returned no assistant message")
    content = _content_text(message.get("content"))
    if not content.strip():
        raise AIUnavailable("AI endpoint returned an empty completion")
    usage = response.get("usage")
    if not isinstance(usage, dict):
        usage = None
    return AIResponse(
        content=content,
        model=model,
        usage=usage,
        elapsed_ms=int((time.monotonic() - started) * 1000),
    )


def _clip(value: Any, limit: int, fallback: str = "") -> str:
    text = str(value or "").strip()
    if not text:
        text = fallback
    return text if len(text) <= limit else text[:limit].rstrip() + "..."


def project_context(store: ProjectStore) -> str:
    bundle = store.bundle
    project = store.project
    lines = [
        f"Project: {project.name}",
        f"Start scene: {project.start_scene or '(none)'}; start location: {project.start_location or '(none)'}",
        "Characters (use the id exactly):",
    ]
    for character in sorted(bundle.characters, key=lambda item: item.id)[:40]:
        title = f", {character.title}" if character.title else ""
        description = _clip(character.description, 180)
        lines.append(f"- {character.id}: {character.name}{title}" + (f" - {description}" if description else ""))
    lines.append("Locations:")
    for location in sorted(bundle.locations, key=lambda item: item.id)[:30]:
        region = f", region {location.region}" if location.region else ""
        lines.append(f"- {location.id}: {location.name}{region}")
    if bundle.variables:
        lines.append("Variables:")
        lines.append("- " + ", ".join(f"{item.id} ({item.var_type})" for item in sorted(bundle.variables, key=lambda item: item.id)[:30]))
    lines.append("Existing dialogue ids (do not reuse):")
    lines.append("- " + ", ".join(item.id for item in sorted(bundle.dialogues, key=lambda item: item.id)[:60]))
    return "\n".join(lines)


def _system_prompt() -> str:
    return (
        "You are a restrained visual-novel dialogue writer working inside a schema-driven builder. "
        "Return one JSON object only. Do not use markdown fences, prefaces, afterwords, or comments. "
        "Write concise, playable prose. Every beat is one spoken or narrated line. "
        "Only use character ids listed in the project context; use narrator for narration. "
        "If the instruction names someone who is not in the project, write that beat as narration instead. "
        "Use only single quotation marks inside beat text; never include unescaped double quotes."
    )


def _user_prompt(store: ProjectStore, prompt: str, title: str | None) -> str:
    requested = f"Requested title: {_clip(title, 120)}\n" if title else ""
    return (
        "TASK: Draft a short linear dialogue for this project.\n\n"
        + project_context(store)
        + "\n\n"
        + requested
        + "Instruction:\n"
        + prompt.strip()
        + "\n\n"
        + "Return JSON with exactly this shape:\n"
        + '{"title":"a short title","summary":"one sentence","beats":[{"speaker":"character_id_or_narrator","text":"one line"}]}\n'
        + f"Use 3 to 12 beats. Keep each beat under 500 characters. Do not add choices, effects, or node ids; the builder creates those. "
        + "Inside beat text, use single quotes only."
    )


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
        if cleaned.rstrip().endswith("```"):
            cleaned = cleaned.rstrip()[:-3].rstrip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        preview = _safe_error_body(cleaned)
        detail = f": {preview[:240]}" if preview else ""
        raise AIUnavailable("The model did not return a JSON object" + detail)
    try:
        value = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AIUnavailable(f"The model returned invalid JSON: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise AIUnavailable("The model did not return a JSON object")
    return value


def _slug(value: str, fallback: str = "ai_dialogue") -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = "ai_" + cleaned
    cleaned = cleaned[:60].strip("_")
    return cleaned if len(cleaned) >= 2 else fallback


def _unique_id(base: str, known: set[str]) -> str:
    candidate = base
    counter = 2
    while candidate in known:
        suffix = f"_{counter}"
        candidate = base[: 64 - len(suffix)].rstrip("_") + suffix
        counter += 1
    return candidate


def _speaker_id(value: Any, known: dict[str, str], aliases: dict[str, str], warnings: list[str]) -> str | None:
    raw = str(value or "narrator").strip()
    key = raw.lower()
    if key in {"narrator", "narration", "none", ""}:
        return None
    if key in known:
        return known[key]
    if key in aliases:
        return aliases[key]
    warning = f"Unknown speaker {_clip(raw, 80)!r} was rendered as narrator."
    if warning not in warnings:
        warnings.append(warning)
    return None


def _parse_draft(content: str) -> tuple[str, str, list[dict[str, str]]]:
    payload = _extract_json(content)
    title = _clip(payload.get("title"), 120, "AI dialogue draft")
    summary = _clip(payload.get("summary"), 2_000)
    raw_beats = payload.get("beats")
    if not isinstance(raw_beats, list) or not raw_beats:
        raise AIUnavailable("The model response has no beats array")
    beats: list[dict[str, str]] = []
    for item in raw_beats[:AI_BEAT_LIMIT]:
        if not isinstance(item, dict):
            continue
        text = _clip(item.get("text") or item.get("line"), 8_000)
        if not text:
            continue
        speaker = str(item.get("speaker") or item.get("character") or "narrator").strip()
        beats.append({"speaker": speaker, "text": text})
    if not beats:
        raise AIUnavailable("The model response has no usable beats")
    return title, summary, beats


def draft_dialogue(
    store: ProjectStore,
    *,
    prompt: str,
    title: str | None = None,
    provider: AIProvider,
) -> dict[str, Any]:
    clean_prompt = str(prompt or "").strip()
    if not clean_prompt:
        raise AIInputError("Describe the dialogue you want to draft")
    if len(clean_prompt) > AI_PROMPT_LIMIT:
        raise AIInputError(f"Prompt must be at most {AI_PROMPT_LIMIT} characters")
    if title is not None and len(str(title)) > 120:
        raise AIInputError("Title must be at most 120 characters")
    base_messages = [
        {"role": "system", "content": _system_prompt()},
        {"role": "user", "content": _user_prompt(store, clean_prompt, title)},
    ]
    messages = base_messages
    response: AIResponse | None = None
    for attempt in range(2):
        try:
            response = chat(
                provider,
                messages,
                max_tokens=min(provider.max_tokens + (200 if attempt else 0), 2_048),
                temperature=provider.temperature if attempt == 0 else min(provider.temperature, 0.2),
            )
            output_title, summary, raw_beats = _parse_draft(response.content)
            break
        except AIUnavailable as exc:
            retryable = "JSON" in str(exc) or "beats" in str(exc) or "JSON object" in str(exc)
            if attempt or not retryable or response is None:
                raise
            messages = base_messages + [
                {
                    "role": "user",
                    "content": (
                        "The previous attempt did not contain a valid dialogue draft. "
                        "Return the complete JSON object now. No markdown, no commentary. "
                        "Inside beat text use only single quotation marks."
                    ),
                },
            ]
    if response is None:
        raise AIUnavailable("The AI endpoint returned no draft")
    known = {item.id: item.id for item in store.bundle.characters}
    aliases = {item.name.lower(): item.id for item in store.bundle.characters}
    warnings: list[str] = []
    beats: list[dict[str, str | None]] = []
    for beat in raw_beats:
        speaker = _speaker_id(beat["speaker"], known, aliases, warnings)
        beats.append({"speaker": speaker, "text": beat["text"]})
    dialogue_id = _unique_id(_slug(title or output_title), {item.id for item in store.bundle.dialogues})
    nodes: list[dict[str, Any]] = []
    for index, beat in enumerate(beats, start=1):
        node: dict[str, Any] = {"id": f"n{index}", "type": "say", "text": beat["text"]}
        if beat["speaker"]:
            node["speaker"] = beat["speaker"]
        node["next"] = f"n{index + 1}"
        nodes.append(node)
    nodes.append({"id": f"n{len(beats) + 1}", "type": "end"})
    record = {
        "id": dialogue_id,
        "name": _clip(title or output_title, 200, "AI dialogue draft"),
        "description": summary,
        "tags": ["ai-draft"],
        "entry": "n1",
        "nodes": nodes,
    }
    try:
        model = Dialogue.model_validate(record)
    except PydanticValidationError as exc:
        detail = "; ".join(item["msg"] for item in exc.errors()[:4])
        raise AIUnavailable(f"The model draft did not form a valid dialogue: {detail}") from exc
    canonical = dump(model)
    return {
        "kind": "dialogues",
        "action": "create",
        "targetId": dialogue_id,
        "record": canonical,
        "summary": summary or f"Drafted {len(beats)} dialogue beats.",
        "outline": [{"speaker": beat["speaker"], "text": beat["text"]} for beat in beats],
        "warnings": warnings,
        "provider": {**provider.safe(), "model": response.model},
        "usage": response.usage,
        "elapsedMs": response.elapsed_ms,
    }


def status_payload(provider: AIProvider) -> dict[str, Any]:
    try:
        return {**status(provider), "provider": provider.safe()}
    except AIError as exc:
        return {
            "ok": False,
            "baseUrl": provider.base_url,
            "model": provider.model,
            "models": [],
            "error": str(exc),
            "provider": provider.safe(),
        }
