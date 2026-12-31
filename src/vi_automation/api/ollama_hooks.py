"""Fail-soft local Ollama probe, dynamic hook generation, and model inventory (U29)."""

from __future__ import annotations

import asyncio
import http.client
import ipaddress
import json
import re
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import yaml

OLLAMA_HOOK_MODEL = "qwen3.5:4b"
OLLAMA_HOOK_MODEL_PREFERENCE: tuple[str, ...] = ("qwen3.5:9b", "qwen3.5:4b")
DEFAULT_OLLAMA_PROBE_TIMEOUT_S = 2.5
DEFAULT_OLLAMA_HOOKS_TIMEOUT_S = 25.0

_STYLE_HOOK_GUIDANCE: dict[str, str] = {
    "auto_mix": "High-contrast studio storytelling blending sharp stakes and visual curiosity.",
    "zack_3d": (
        "Zack D. Films 3D cause-and-effect style: immediate physical premise ('What happens "
        "if...'), crisp ominous clarity, zero fluff."
    ),
    "fern_mystery": (
        "Fern / LEMMiNO moody investigative style: anomalous clue or unexplained event that "
        "opens a compelling mystery loop."
    ),
    "kurzgesagt_visual": (
        "Kurzgesagt animated visual metaphor style: big existential or scale-shifting question "
        "that sparks wonder."
    ),
    "cinematic_thriller": (
        "Animated short film / thriller style: tense in-media-res opening line full of immediate "
        "dramatic stakes."
    ),
}

HOOK_ARCHETYPES: tuple[str, ...] = (
    "contrarian_stat",
    "mystery_reveal",
    "before_after_benchmark",
    "direct_challenge",
    "visual_paradox",
)

_LOCAL_HOSTNAMES: frozenset[str] = frozenset(
    {
        "127.0.0.1",
        "localhost",
        "::1",
        "host.docker.internal",
        "vi-ollama",
        "ollama-guard",
        "techradar-ollama-guard-1",
    }
)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class OllamaTransport(Protocol):
    """Minimal async JSON transport for local Ollama endpoints (test-injectable)."""

    async def get_json(self, path: str, *, timeout_s: float) -> dict[str, Any]: ...

    async def post_json(
        self, path: str, payload: dict[str, Any], *, timeout_s: float
    ) -> dict[str, Any]: ...


def _validate_local_ollama_url(base_url: str) -> tuple[str, str, int, str]:
    """Ensure Ollama base URL points strictly to loopback or internal container networks."""
    parsed = urlsplit(base_url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid Ollama base URL: {base_url!r}")

    host = parsed.hostname.lower()
    allowed = host in _LOCAL_HOSTNAMES
    if not allowed:
        try:
            ip = ipaddress.ip_address(host)
            allowed = ip.is_loopback or ip.is_private
        except ValueError:
            # Allow unqualified internal Docker service names (e.g. techradar-ollama-guard-1)
            allowed = "." not in host and bool(re.match(r"^[a-z0-9][a-z0-9_-]{0,62}$", host))

    if not allowed:
        raise ValueError(f"Refusing non-local Ollama endpoint host {host!r} (VSEC-05/VSEC-21).")

    port = parsed.port or (443 if scheme == "https" else 80)
    prefix = parsed.path.rstrip("/")
    return scheme, host, port, prefix


class StdlibOllamaClient:
    """Thread-offloaded stdlib HTTP client restricted to local/internal Ollama hosts."""

    def __init__(self, base_url: str) -> None:
        self._scheme, self._host, self._port, self._prefix = _validate_local_ollama_url(base_url)

    def _sync_request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None,
        timeout_s: float,
    ) -> dict[str, Any]:
        full_path = f"{self._prefix}{path}" if path.startswith("/") else f"{self._prefix}/{path}"
        conn: http.client.HTTPConnection
        if self._scheme == "https":
            conn = http.client.HTTPSConnection(self._host, self._port, timeout=timeout_s)
        else:
            conn = http.client.HTTPConnection(self._host, self._port, timeout=timeout_s)
        try:
            headers = {"Accept": "application/json"}
            # TechRadarBrain's ollama-guard enforces Host: 127.0.0.1:11435 (SEC-51) even over
            # the internal Docker bridge network techradar_edge_llm.
            if self._host == "techradar-ollama-guard-1":
                headers["Host"] = f"127.0.0.1:{self._port}"
            body: bytes | None = None
            if payload is not None:
                body = json.dumps(payload).encode("utf-8")
                headers["Content-Type"] = "application/json"
            conn.request(method, full_path, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read(2 * 1024 * 1024)
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(f"Ollama HTTP {response.status} on {full_path}")
            decoded = json.loads(raw.decode("utf-8"))
            if not isinstance(decoded, dict):
                raise RuntimeError("Ollama response was not a JSON object")
            return decoded
        finally:
            conn.close()

    async def get_json(self, path: str, *, timeout_s: float) -> dict[str, Any]:
        return await asyncio.to_thread(
            self._sync_request, "GET", path, payload=None, timeout_s=timeout_s
        )

    async def post_json(
        self, path: str, payload: dict[str, Any], *, timeout_s: float
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self._sync_request, "POST", path, payload=payload, timeout_s=timeout_s
        )


def _resolve_transport(
    base_url: str | None, client: OllamaTransport | None
) -> OllamaTransport | None:
    if client is not None:
        return client
    if not base_url or not base_url.strip():
        return None
    try:
        return StdlibOllamaClient(base_url)
    except ValueError:
        return None


async def probe_ollama_tags(
    base_url: str | None,
    *,
    timeout_s: float = DEFAULT_OLLAMA_PROBE_TIMEOUT_S,
    client: OllamaTransport | None = None,
) -> tuple[bool, set[str]]:
    """Fail-soft probe of `{VI_OLLAMA_BASE_URL}/api/tags` returning (connected, model_names)."""
    transport = _resolve_transport(base_url, client)
    if transport is None:
        return False, set()

    try:
        data = await asyncio.wait_for(
            transport.get_json("/api/tags", timeout_s=timeout_s),
            timeout=timeout_s + 0.5,
        )
    except Exception:
        return False, set()

    models_raw = data.get("models")
    if not isinstance(models_raw, list):
        return True, set()

    names: set[str] = set()
    for item in models_raw:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("model") or "").strip()
            if name:
                names.add(name)
    return True, names


def _match_ollama_tag(model_id: str, installed_tags: set[str]) -> str | None:
    """Match catalog Ollama model ID against `/api/tags` entries (handles `:latest`)."""
    target = model_id.strip().lower()
    base_target = target.removesuffix(":latest")
    for tag in sorted(installed_tags):
        lowered = tag.strip().lower()
        if lowered == target:
            return tag
        if lowered == f"{target}:latest" or lowered.removesuffix(":latest") == base_target:
            return tag
    return None


def build_deterministic_hook_candidates(
    concept_title: str,
    *,
    notes: str = "",
    target_format: str = "short_9x16",
    channel_profile_id: str = "tech_ai_explainers",
) -> list[dict[str, Any]]:
    """Generate 5 clean, topic-aware fallback opening hooks when Ollama is unavailable."""
    topic = concept_title.strip() or "this system"
    angle = notes.strip()
    angle_hint = f" ({angle[:90]})" if angle else ""
    format_noun = "60-second breakdown" if target_format == "short_9x16" else "deep-dive episode"
    profile_hint = (
        "worldbuilding reveal"
        if channel_profile_id == "scifi_original_shorts"
        else "verified mechanism"
    )

    return [
        {
            "index": 0,
            "archetype": "contrarian_stat",
            "hook_text": (
                f"Most people get {topic} backwards — here is the {profile_hint} in one "
                f"{format_noun}{angle_hint}."
            ),
            "judge_score": 9.1,
            "rationale": "Strong immediate stakes and concrete payoff within 1.5 seconds.",
        },
        {
            "index": 1,
            "archetype": "mystery_reveal",
            "hook_text": (
                f"One hidden detail inside {topic} decides whether it succeeds or silently breaks."
            ),
            "judge_score": 8.7,
            "rationale": "Curiosity gap calibrated for first-3-second retention hold.",
        },
        {
            "index": 2,
            "archetype": "before_after_benchmark",
            "hook_text": (
                f"Before this shift, {topic} hit a hard ceiling. Watch the exact mechanism that "
                "changed everything."
            ),
            "judge_score": 8.4,
            "rationale": "Clear before/after framing suited for visual state transitions.",
        },
        {
            "index": 3,
            "archetype": "direct_challenge",
            "hook_text": (
                f"Stop assuming {topic} works the way tutorials claim — look at what actually "
                "happens underneath."
            ),
            "judge_score": 8.2,
            "rationale": "Direct imperative opener with crisp spoken rhythm.",
        },
        {
            "index": 4,
            "archetype": "visual_paradox",
            "hook_text": (
                f"How does {topic} pull off more with a fraction of the usual complexity?"
            ),
            "judge_score": 8.6,
            "rationale": "Compact contrast question that encourages rewatches and saves.",
        },
    ]


def validate_and_normalize_hook_candidates(raw_payload: Any) -> list[dict[str, Any]] | None:
    """Strictly validate Ollama JSON output into 5 distinct archetype hooks."""
    parsed = raw_payload
    if isinstance(parsed, str):
        cleaned = _CODE_FENCE_RE.sub("", parsed.strip()).strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            return None

    items: Any = parsed
    if isinstance(parsed, dict):
        for key in ("hooks", "candidates", "hook_candidates", "items"):
            if isinstance(parsed.get(key), list):
                items = parsed[key]
                break

    if not isinstance(items, list) or len(items) < len(HOOK_ARCHETYPES):
        return None

    by_archetype: dict[str, dict[str, Any]] = {}
    for entry in items:
        if not isinstance(entry, dict):
            continue
        archetype = str(entry.get("archetype") or "").strip().lower()
        if archetype not in HOOK_ARCHETYPES or archetype in by_archetype:
            continue
        hook_text = str(entry.get("hook_text") or entry.get("text") or "").strip()
        if len(hook_text) < 8 or len(hook_text) > 360:
            continue
        rationale = str(entry.get("rationale") or "").strip()
        if not rationale:
            rationale = f"Tailored {archetype.replace('_', ' ')} opening hook."
        try:
            raw_score = float(entry.get("judge_score", 8.5))
        except (TypeError, ValueError):
            raw_score = 8.5
        score = round(max(1.0, min(10.0, raw_score)), 1)
        by_archetype[archetype] = {
            "archetype": archetype,
            "hook_text": hook_text,
            "judge_score": score,
            "rationale": rationale[:240],
        }

    if len(by_archetype) != len(HOOK_ARCHETYPES):
        return None

    ordered: list[dict[str, Any]] = []
    for idx, archetype in enumerate(HOOK_ARCHETYPES):
        item = by_archetype[archetype]
        ordered.append({"index": idx, **item})
    return ordered


async def generate_ollama_hooks(
    *,
    base_url: str | None,
    concept_title: str,
    notes: str = "",
    target_format: str = "short_9x16",
    channel_profile_id: str = "tech_ai_explainers",
    studio_style: str = "auto_mix",
    model: str | None = None,
    timeout_s: float = DEFAULT_OLLAMA_HOOKS_TIMEOUT_S,
    client: OllamaTransport | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Generate 5 tailored hooks via local Ollama (`keep_alive: 0`) with deterministic fallback.

    Prefers `qwen3.5:9b` when present in `/api/tags`, falling back to `qwen3.5:4b`.
    """
    fallback = build_deterministic_hook_candidates(
        concept_title,
        notes=notes,
        target_format=target_format,
        channel_profile_id=channel_profile_id,
    )
    transport = _resolve_transport(base_url, client)
    if transport is None:
        return fallback, "deterministic_fallback"

    selected_model = model
    if not selected_model:
        connected, tags = await probe_ollama_tags(
            base_url,
            timeout_s=DEFAULT_OLLAMA_PROBE_TIMEOUT_S,
            client=transport,
        )
        selected_model = OLLAMA_HOOK_MODEL
        if connected and tags:
            for preferred in OLLAMA_HOOK_MODEL_PREFERENCE:
                matched = _match_ollama_tag(preferred, tags)
                if matched is not None:
                    selected_model = matched
                    break

    normalized_style = (studio_style or "auto_mix").strip().lower()
    style_hint = _STYLE_HOOK_GUIDANCE.get(normalized_style, _STYLE_HOOK_GUIDANCE["auto_mix"])

    system_prompt = (
        "You are a high-retention video hook director. Return ONLY valid JSON with key "
        '"hooks" containing exactly 5 objects, one for each archetype in this exact list: '
        "contrarian_stat, mystery_reveal, before_after_benchmark, direct_challenge, "
        "visual_paradox. Each object must have keys: archetype, hook_text (<= 22 words, "
        "spoken natural English, zero greetings like 'hey guys', zero hashtags/emojis), "
        "judge_score (number 7.0-9.9), rationale (one short sentence)."
    )
    user_prompt = (
        f"Channel profile: {channel_profile_id}\n"
        f"Studio visual style: {normalized_style} — {style_hint}\n"
        f"Target format: {target_format}\n"
        f"Topic title: {concept_title.strip()}\n"
        f"Creator notes: {notes.strip() or 'None'}\n"
        "Write 5 distinct, high-retention opening hooks tailored strictly to this topic and style."
    )
    payload: dict[str, Any] = {
        "model": selected_model,
        "stream": False,
        "format": "json",
        "think": False,
        "keep_alive": 0,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    try:
        resp = await asyncio.wait_for(
            transport.post_json("/api/chat", payload, timeout_s=timeout_s),
            timeout=timeout_s + 1.0,
        )
    except Exception:
        return fallback, "deterministic_fallback"

    raw_content: Any = None
    message_obj = resp.get("message")
    if isinstance(message_obj, dict):
        raw_content = message_obj.get("content")
    if raw_content is None:
        raw_content = resp.get("response")

    validated = validate_and_normalize_hook_candidates(raw_content)
    if validated is None:
        return fallback, "deterministic_fallback"
    return validated, f"ollama:{selected_model}"


def _read_catalog_entries(catalog_path: Path) -> list[dict[str, Any]]:
    if not catalog_path.exists() or catalog_path.is_symlink() or not catalog_path.is_file():
        return []
    try:
        raw = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return []
    if isinstance(raw, dict) and isinstance(raw.get("models"), list):
        return [item for item in raw["models"] if isinstance(item, dict)]
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def _read_inventory_map(status_dir: Path) -> dict[str, dict[str, Any]]:
    inv_path = status_dir / "models_inventory.json"
    if not inv_path.exists() or inv_path.is_symlink() or not inv_path.is_file():
        return {}
    try:
        raw = json.loads(inv_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict) or not isinstance(raw.get("models"), list):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for item in raw["models"]:
        if isinstance(item, dict) and item.get("id"):
            result[str(item["id"])] = item
    return result


async def load_models_inventory(
    *,
    catalog_path: Path,
    status_dir: Path,
    ollama_base_url: str | None,
    ollama_client: OllamaTransport | None = None,
    probe_timeout_s: float = DEFAULT_OLLAMA_PROBE_TIMEOUT_S,
) -> dict[str, Any]:
    """Merge config/model_catalog.yaml, models_inventory.json, and live Ollama /api/tags."""
    catalog_entries = _read_catalog_entries(catalog_path)
    inventory_by_id = _read_inventory_map(status_dir)
    ollama_url_configured = bool(ollama_base_url and ollama_base_url.strip())
    ollama_connected, ollama_tags = await probe_ollama_tags(
        ollama_base_url,
        timeout_s=probe_timeout_s,
        client=ollama_client,
    )

    models_out: list[dict[str, Any]] = []
    for entry in catalog_entries:
        model_id = str(entry.get("id") or "").strip()
        if not model_id:
            continue
        backend = str(entry.get("backend") or "unknown").strip().lower()
        inv_item = inventory_by_id.get(model_id)

        if backend == "ollama":
            matched_tag = _match_ollama_tag(model_id, ollama_tags) if ollama_connected else None
            if matched_tag is not None:
                installed = True
                model_status = "available_in_ollama"
                detail = f"Available in local Ollama ({matched_tag})"
            elif ollama_connected:
                installed = False
                model_status = "not_installed"
                detail = f"Not pulled in Ollama yet (ollama pull {model_id})"
            elif ollama_url_configured:
                installed = False
                model_status = "not_installed"
                detail = "Ollama unreachable (timeout or offline)"
            else:
                installed = False
                model_status = "not_installed"
                detail = "VI_OLLAMA_BASE_URL not configured"
        else:
            files_list = inv_item.get("files") if isinstance(inv_item, dict) else None
            if isinstance(inv_item, dict) and inv_item.get("installed") is True:
                installed = True
                model_status = "installed"
                if isinstance(files_list, list) and files_list:
                    present = sum(
                        1 for f in files_list if isinstance(f, dict) and f.get("present") is True
                    )
                    detail = f"{present}/{len(files_list)} verified local files ready"
                else:
                    detail = "Installed locally in /opt/models"
            else:
                installed = False
                model_status = "not_installed"
                if isinstance(files_list, list) and files_list:
                    present = sum(
                        1 for f in files_list if isinstance(f, dict) and f.get("present") is True
                    )
                    detail = f"{present}/{len(files_list)} files installed — run pull_models.py"
                else:
                    detail = "Not installed yet — run pull_models.py"

        models_out.append(
            {
                "id": model_id,
                "display_name": str(entry.get("display_name") or model_id),
                "role": str(entry.get("role") or ""),
                "backend": backend,
                "license": str(entry.get("license") or ""),
                "size_gb": float(entry.get("size_gb", 0.0)),
                "vram_fit": str(entry.get("vram_fit") or ""),
                "storage_tier": str(entry.get("storage_tier") or "internal_nvme"),
                "required": bool(entry.get("required", False)),
                "installed": installed,
                "status": model_status,
                "detail": detail,
            }
        )

    return {
        "ollama_connected": ollama_connected,
        "ollama_url_configured": ollama_url_configured,
        "models": models_out,
    }


def count_allow_cloud_ai_domains(path: Path) -> int:
    """Count active non-comment domain entries in infra/squid/allow_cloud_ai.txt."""
    if not path.exists() or path.is_symlink() or not path.is_file():
        return 0
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0
    return sum(1 for raw in lines if raw.strip() and not raw.strip().startswith("#"))
