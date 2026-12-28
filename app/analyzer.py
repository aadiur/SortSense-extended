"""
Document analysis entry point, plus the optional Gemma (Ollama) adapter.

    NormalizedDocument -> safe_analyze_document() -> DocumentAnalysis

The deterministic engine in ``app/heuristics.py`` is the product. Everything about
Ollama in this module is opt-in: with ``settings.enable_ai`` off (the default) no connection is ever
attempted. Ollama is spoken to over its local HTTP interface, so no extra package is needed.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.request
from types import SimpleNamespace
from typing import TYPE_CHECKING

from pydantic import ValidationError

from app.analysis_models import DocumentAnalysis
from app.config import settings
from app.courses import broad_folder
from app.heuristics import deterministic_analyze_document
from app.naming import clean_filename

if TYPE_CHECKING:
    from app.document import NormalizedDocument

logger = logging.getLogger(__name__)

# The deterministic result is good enough not to ask the AI.
_SURE = 0.85

# Maximum number of characters of document text included in the prompt.
# Keeps context windows manageable for large files.
_MAX_TEXT_CHARS = 12_000

_SYSTEM_PROMPT = """\
You are SortSense's local document intelligence engine.

Analyze ONLY the supplied document text.
Return structured information matching the provided JSON schema exactly.

Rules:
- Do not invent facts not present in the document.
- Generate a clear, safe `new_filename`.
- `category` is one of: Education, Finance, Work, Personal, Medical, Travel. Use "General" when none fits.
- If a piece of information is unavailable, omit it rather than guessing.
- Confidence represents your confidence in the overall classification quality.
- Do not expose internal chain-of-thought. Only return the final JSON object.\
"""


class OllamaUnavailableError(RuntimeError):
    """Raised when the Ollama service cannot be reached."""


class AnalysisParseError(RuntimeError):
    """Raised when Gemma's response cannot be parsed into DocumentAnalysis."""


class OllamaServiceManager:
    """
    Manages and caches Ollama reachability and model availability status to avoid
    repeated health-check network delays during batch file processing.
    """
    _last_checked: float = 0.0
    _is_server_up: bool = False
    _is_model_ready: bool = False
    _available_models: list[str] = []
    _cooldown_seconds: float = 5.0  # Cache availability for 5 seconds
    _last_request_error: str | None = None  # set when a real Gemma request failed

    @classmethod
    def reset(cls) -> None:
        """Reset cached availability state (useful in test suites)."""
        cls._last_checked = 0.0
        cls._is_server_up = False
        cls._is_model_ready = False
        cls._available_models = []
        cls._last_request_error = None

    @classmethod
    def mark_request_failed(cls, error: str) -> None:
        """Remember that a real inference request failed (for honest status display)."""
        cls._last_request_error = error

    @classmethod
    def mark_request_ok(cls) -> None:
        cls._last_request_error = None

    @classmethod
    def mark_offline(cls) -> None:
        """Immediately record offline status to prevent timeout retries within the cooldown."""
        cls._is_server_up = False
        cls._is_model_ready = False
        cls._last_checked = time.time()

    @classmethod
    def check_service_status(
        cls, model_name: str | None = None, timeout: float = 0.5
    ) -> tuple[bool, bool, str]:
        """
        Check if Ollama service is reachable AND the configured model is installed.
        Returns (is_server_up, is_model_ready, status_message).
        """
        target_model = (model_name or settings.gemma_model).strip()
        now = time.time()

        if (now - cls._last_checked) < cls._cooldown_seconds and cls._last_checked > 0:
            target_clean = target_model.lower()
            model_found = any(
                target_clean == m.lower()
                or m.lower() == f"{target_clean}:latest"
                or m.lower().startswith(f"{target_clean}:")
                for m in cls._available_models
            )
            msg = (
                f"Model '{target_model}' ready."
                if (cls._is_server_up and model_found)
                else "Model missing or server offline."
            )
            return cls._is_server_up, (cls._is_server_up and model_found), msg

        cls._last_checked = now
        host = settings.ollama_host.rstrip("/")
        url = f"{host}/api/tags"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SortSense-HealthCheck"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    cls._is_server_up = True
                    data = json.loads(resp.read().decode("utf-8"))
                    model_list = data.get("models", [])
                    cls._available_models = [
                        m.get("name", "") for m in model_list if isinstance(m, dict)
                    ] + [
                        m.get("model", "") for m in model_list if isinstance(m, dict)
                    ]

                    target_clean = target_model.lower()
                    model_found = any(
                        target_clean == m.lower()
                        or m.lower() == f"{target_clean}:latest"
                        or m.lower().startswith(f"{target_clean}:")
                        for m in cls._available_models
                    )
                    cls._is_model_ready = model_found

                    if model_found:
                        return True, True, f"Model '{target_model}' is ready."
                    return True, False, f"Ollama is running, but '{target_model}' is not pulled."
        except Exception as exc:
            logger.debug("Ollama health check failed: %s", exc)

        cls._is_server_up = False
        cls._is_model_ready = False
        cls._available_models = []
        return False, False, f"Ollama service unreachable at {host}."

    @classmethod
    def engine_state(cls) -> tuple[str, str]:
        """
        Honest engine status as (key, human label). Keys:
        gemma_active | model_missing | ollama_unavailable | deterministic | request_failed
        Never reports gemma_active merely because a model name is configured.
        """
        if not settings.enable_ai:
            return "deterministic", "Offline Engine Ready"
        server_up, model_ready, _msg = cls.check_service_status()
        if not server_up:
            return "ollama_unavailable", "Ollama Unavailable - using the offline engine"
        if not model_ready:
            return "model_missing", f"Ollama Available / Model Missing ({settings.gemma_model})"
        if cls._last_request_error:
            return "request_failed", "Model Request Failed - using the offline engine"
        return "gemma_active", f"Gemma AI Active ({settings.gemma_model})"

    @classmethod
    def is_available(cls, timeout: float = 0.5) -> bool:
        """
        True when the user enabled AI, Ollama is reachable and the model is installed.
        Costs nothing when AI is disabled; otherwise uses the cached result within the cooldown.
        """
        if not settings.enable_ai:
            return False
        server_up, model_ready, _ = cls.check_service_status(timeout=timeout)
        return server_up and model_ready


def _build_user_prompt(document: "NormalizedDocument") -> str:
    text = document.text[:_MAX_TEXT_CHARS]
    truncated = len(document.text) > _MAX_TEXT_CHARS
    truncation_note = (
        f"\n[Note: document text was truncated to {_MAX_TEXT_CHARS} characters.]"
        if truncated
        else ""
    )
    return (
        f"File name: {document.file_name}\n"
        f"Detected type: {document.content_type}\n"
        f"{truncation_note}\n"
        f"--- DOCUMENT TEXT START ---\n"
        f"{text}\n"
        f"--- DOCUMENT TEXT END ---\n\n"
        f"Analyze the document above and return a JSON object matching the schema."
    )


class _OllamaClient:
    """The one call SortSense makes to Ollama: a chat that answers in a given JSON shape."""

    def __init__(self, host: str, timeout: float) -> None:
        self.url, self.timeout = f"{host.rstrip('/')}/api/chat", timeout

    def chat(self, **request) -> SimpleNamespace:
        call = urllib.request.Request(self.url, json.dumps(request).encode("utf-8"),
                                      {"Content-Type": "application/json", "User-Agent": "SortSense"})
        with urllib.request.urlopen(call, timeout=self.timeout) as answer:
            message = json.loads(answer.read().decode("utf-8")).get("message") or {}
        return SimpleNamespace(message=SimpleNamespace(content=message.get("content")))


def _make_client() -> _OllamaClient:
    return _OllamaClient(settings.ollama_host, settings.ollama_timeout)


def safe_analyze_document(document: "NormalizedDocument") -> DocumentAnalysis:
    """
    Analyze a document. The deterministic engine always runs and normally decides alone.

    Gemma is consulted only when the user enabled it, Ollama is ready, and the
    deterministic result is uncertain. Its answer counts only when it is at least as sure.
    Any Gemma failure keeps the deterministic result.
    """
    analysis = deterministic_analyze_document(document)
    if (analysis.confidence >= _SURE or not document.text.strip()
            or not OllamaServiceManager.is_available()):
        return analysis
    try:
        second = analyze_document(document)
        if second.confidence < analysis.confidence:
            return analysis
        if broad_folder(analysis.category, bool(analysis.subject)) == second.category:
            # Both mean the same: keep the type and subject that the user's rules are matched against
            second = second.model_copy(update={"document_type": analysis.document_type,
                                               "subject": analysis.subject or second.subject})
        return second
    except Exception as exc:  # any Gemma failure must degrade to deterministic, never crash
        logger.warning("Gemma failed for '%s' (%s); keeping the deterministic result", document.file_name, exc)
        OllamaServiceManager.mark_offline()
        return analysis


def analyze_document(
    document: "NormalizedDocument",
    fallback_on_error: bool = False,
) -> DocumentAnalysis:
    """
    Send *document* to Gemma and return a structured DocumentAnalysis.

    If fallback_on_error is True and Ollama is unreachable, returns
    deterministic_analyze_document(document) instead of raising.

    Raises:
        OllamaUnavailableError: if the Ollama service cannot be contacted.
        AnalysisParseError: if the model response cannot be validated.
    """
    if fallback_on_error and not OllamaServiceManager.is_available():
        return deterministic_analyze_document(document)

    client = _make_client()
    schema = DocumentAnalysis.model_json_schema()

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user",   "content": _build_user_prompt(document)},
    ]

    logger.info(
        "Sending '%s' to %s/%s",
        document.file_name,
        settings.ollama_host,
        settings.gemma_model,
    )

    try:
        response = client.chat(
            model=settings.gemma_model,
            messages=messages,
            stream=False,
            format=schema,
            options={"temperature": 0},
        )
    except Exception as exc:
        OllamaServiceManager.mark_offline()
        OllamaServiceManager.mark_request_failed(str(exc))
        if fallback_on_error:
            logger.info("Ollama failed; using deterministic fallback for '%s': %s", document.file_name, exc)
            return deterministic_analyze_document(document)
        raise OllamaUnavailableError(f"Could not reach Ollama at {settings.ollama_host}: {exc}") from exc

    raw_content: str = response.message.content or ""

    if not raw_content.strip():
        OllamaServiceManager.mark_request_failed("empty response")
        if fallback_on_error:
            return deterministic_analyze_document(document)
        raise AnalysisParseError("Gemma returned an empty response.")

    try:
        analysis = DocumentAnalysis.model_validate_json(raw_content)
    except ValidationError as exc:
        OllamaServiceManager.mark_request_failed("invalid response")
        if fallback_on_error:
            return deterministic_analyze_document(document)
        raise AnalysisParseError(
            f"Gemma response failed schema validation:\n{exc}"
        ) from exc

    OllamaServiceManager.mark_request_ok()
    normalized_name = clean_filename(analysis.new_filename, document.file_name)
    analysis = analysis.model_copy(update={"source": "gemma", "new_filename": normalized_name})
    logger.info(
        "Analysis complete — type=%s confidence=%.2f",
        analysis.document_type,
        analysis.confidence,
    )
    return analysis
