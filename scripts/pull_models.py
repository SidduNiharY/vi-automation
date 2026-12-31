#!/usr/bin/env python3
"""Zero-trust resumable model provisioner for vi-model-pull (U25, VSEC-19, VSEC-39).

Enforces:
- Pre-flight VSEC-39 commercial license validation on every catalog entry.
- >= 25 GB NVMe free-space hard stop (via check_disk_space) before downloading.
- VSEC-19 safe weight format gate: rejects .pkl/.pickle/.pt/.pth/.ckpt/.joblib;
  allows .onnx/.gguf/.safetensors/.json/.txt plus explicitly allowlisted
  voices-v1.0.bin (verified ZIP/NPZ magic header PK\\x03\\x04) and
  faster-whisper-small-en/model.bin (CTranslate2 binary, pickle headers rejected).
- HTTP Range resume via `.part` staging, SHA-256 verification, atomic os.replace,
  0444 read-only chmod, and JSON inventory export for Settings -> Models UI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import yaml

from vi_automation.compliance.licenses import BannedLicenseError, validate_model_license
from vi_automation.security.disk_guard import DEFAULT_MIN_FREE_DISK_GB, check_disk_space

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = REPO_ROOT / "config" / "model_catalog.yaml"
DEFAULT_MODELS_DIR = Path(os.environ.get("VI_MODELS_DIR", "/opt/models"))
DEFAULT_STATUS_DIR = Path(os.environ.get("VI_STATUS_DIR", "/data/status"))

APPROVED_FILE_EXTENSIONS: frozenset[str] = frozenset(
    {".onnx", ".gguf", ".safetensors", ".json", ".txt"}
)
FORBIDDEN_FILE_EXTENSIONS: frozenset[str] = frozenset(
    {".pkl", ".pickle", ".pt", ".pth", ".ckpt", ".joblib"}
)
ALLOWLISTED_BIN_FILES: dict[str, str] = {
    "kokoro-82m-v1.0-onnx/voices-v1.0.bin": "npz-bin",
    "faster-whisper-small-en/model.bin": "ct2-bin",
}
_NPZ_MAGIC = b"PK\x03\x04"
_PICKLE_MAGIC_PREFIXES: tuple[bytes, ...] = (b"\x80\x02", b"\x80\x03", b"\x80\x04", b"\x80\x05")
_CHUNK_SIZE = 1024 * 1024


class ModelProvisioningError(RuntimeError):
    """Raised when a model fails policy, format, hash, or download verification."""


@dataclass(frozen=True)
class ModelFileSpec:
    url: str
    rel_path: str
    sha256: str | None
    file_format: str


@dataclass(frozen=True)
class ModelCatalogEntry:
    model_id: str
    display_name: str
    role: str
    backend: str
    license_code: str
    size_gb: float
    vram_fit: str
    required: bool
    files: tuple[ModelFileSpec, ...]


def load_model_catalog(catalog_path: Path = DEFAULT_CATALOG) -> list[ModelCatalogEntry]:
    """Load and parse config/model_catalog.yaml."""
    raw = yaml.safe_load(catalog_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ModelProvisioningError(f"Catalog {catalog_path} must contain a YAML mapping")

    entries: list[ModelCatalogEntry] = []
    for item in raw.get("models", []):
        if not isinstance(item, dict):
            continue
        files: list[ModelFileSpec] = []
        for f in item.get("files", []) or []:
            files.append(
                ModelFileSpec(
                    url=str(f["url"]),
                    rel_path=str(f["rel_path"]),
                    sha256=(str(f["sha256"]).lower() if f.get("sha256") else None),
                    file_format=str(f.get("format", "")).lower(),
                )
            )
        entries.append(
            ModelCatalogEntry(
                model_id=str(item["id"]),
                display_name=str(item["display_name"]),
                role=str(item["role"]),
                backend=str(item["backend"]),
                license_code=str(item["license"]),
                size_gb=float(item.get("size_gb", 0.0)),
                vram_fit=str(item.get("vram_fit", "")),
                required=bool(item.get("required", False)),
                files=tuple(files),
            )
        )
    return entries


def validate_catalog_entry(entry: ModelCatalogEntry) -> None:
    """Validate VSEC-39 license and VSEC-19 file format safety for a catalog entry."""
    validate_model_license(entry.model_id, entry.license_code)
    for file_spec in entry.files:
        _validate_https_url(file_spec.url)
        _validate_safe_rel_path(file_spec.rel_path)
        _validate_file_format(file_spec.rel_path, file_spec.file_format)


def _validate_https_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ModelProvisioningError(f"Only HTTPS download URLs are permitted: {url!r}")


def _validate_safe_rel_path(rel_path: str) -> None:
    candidate = Path(rel_path)
    if candidate.is_absolute() or ".." in candidate.parts or not candidate.parts:
        raise ModelProvisioningError(f"Unsafe relative path in model catalog: {rel_path!r}")


def _validate_file_format(rel_path: str, file_format: str) -> None:
    normalized = rel_path.replace("\\", "/")
    path = Path(normalized)
    suffixes = [s.lower() for s in path.suffixes]
    for s in suffixes:
        if s in FORBIDDEN_FILE_EXTENSIONS:
            raise ModelProvisioningError(
                f"VSEC-19 rejected forbidden weight extension {s!r} in {rel_path!r}"
            )

    final_ext = path.suffix.lower()
    if final_ext == ".bin":
        expected_fmt = ALLOWLISTED_BIN_FILES.get(normalized)
        if expected_fmt is None:
            raise ModelProvisioningError(
                f"VSEC-19 rejected non-allowlisted .bin artifact: {rel_path!r}"
            )
        if file_format and file_format != expected_fmt:
            raise ModelProvisioningError(
                f"Unexpected format {file_format!r} for allowlisted {rel_path!r} "
                f"(expected {expected_fmt!r})"
            )
        return

    if final_ext not in APPROVED_FILE_EXTENSIONS:
        raise ModelProvisioningError(
            f"VSEC-19 rejected unapproved model file extension {final_ext!r} in {rel_path!r}"
        )


def verify_binary_magic(rel_path: str, file_path: Path) -> None:
    """Validate binary magic header for allowlisted .bin files (NPZ / non-pickle CT2)."""
    normalized = rel_path.replace("\\", "/")
    expected_fmt = ALLOWLISTED_BIN_FILES.get(normalized)
    if expected_fmt is None:
        return

    with file_path.open("rb") as fh:
        header = fh.read(8)

    if expected_fmt == "npz-bin":
        if not header.startswith(_NPZ_MAGIC):
            raise ModelProvisioningError(
                f"VSEC-19 NPZ magic check failed for {rel_path!r} "
                f"(expected PK\\x03\\x04, got {header[:4]!r})"
            )
        return

    if expected_fmt == "ct2-bin" and any(header.startswith(p) for p in _PICKLE_MAGIC_PREFIXES):
        raise ModelProvisioningError(f"VSEC-19 rejected pickle magic header inside {rel_path!r}")


def compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _download_file_resumable(
    client: httpx.Client,
    file_spec: ModelFileSpec,
    dest_path: Path,
) -> str:
    """Download *file_spec* with HTTP Range resume, verify magic + SHA-256, chmod 0444."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_name(f"{dest_path.name}.part")

    existing_bytes = part_path.stat().st_size if part_path.exists() else 0
    headers: dict[str, str] = {}
    if existing_bytes > 0:
        headers["Range"] = f"bytes={existing_bytes}-"

    with client.stream("GET", file_spec.url, headers=headers, follow_redirects=True) as resp:
        if resp.status_code == 206 and existing_bytes > 0:
            mode = "ab"
        elif resp.status_code == 200:
            mode = "wb"
        else:
            resp.raise_for_status()
            raise ModelProvisioningError(
                f"Unexpected HTTP status {resp.status_code} for {file_spec.url}"
            )

        with part_path.open(mode) as fh:
            for chunk in resp.iter_bytes(chunk_size=_CHUNK_SIZE):
                fh.write(chunk)
            fh.flush()
            os.fsync(fh.fileno())

    verify_binary_magic(file_spec.rel_path, part_path)
    actual_sha = compute_sha256(part_path)
    if file_spec.sha256 and actual_sha != file_spec.sha256:
        part_path.unlink(missing_ok=True)
        raise ModelProvisioningError(
            f"SHA-256 mismatch for {file_spec.rel_path}: "
            f"expected {file_spec.sha256}, got {actual_sha}"
        )

    os.chmod(part_path, 0o444)
    os.replace(part_path, dest_path)
    return actual_sha


def is_entry_installed(entry: ModelCatalogEntry, models_dir: Path) -> bool:
    """Return True if all local files for a downloadable entry exist on disk."""
    if entry.backend == "ollama":
        return False
    if not entry.files:
        return False
    return all((models_dir / f.rel_path).is_file() for f in entry.files)


def build_inventory(
    catalog: list[ModelCatalogEntry],
    models_dir: Path,
    *,
    recorded_hashes: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build JSON-serializable inventory payload matching Settings -> Models contract."""
    hashes = recorded_hashes or {}
    items: list[dict[str, Any]] = []
    for entry in catalog:
        file_states: list[dict[str, Any]] = []
        all_present = bool(entry.files)
        for f in entry.files:
            target = models_dir / f.rel_path
            present = target.is_file()
            if not present:
                all_present = False
            file_states.append(
                {
                    "rel_path": f.rel_path,
                    "format": f.file_format,
                    "present": present,
                    "size_bytes": target.stat().st_size if present else 0,
                    "sha256": hashes.get(f.rel_path) or f.sha256,
                }
            )
        items.append(
            {
                "id": entry.model_id,
                "display_name": entry.display_name,
                "role": entry.role,
                "backend": entry.backend,
                "license": entry.license_code,
                "size_gb": entry.size_gb,
                "vram_fit": entry.vram_fit,
                "required": entry.required,
                "installed": all_present if entry.backend != "ollama" else None,
                "files": file_states,
            }
        )
    return {
        "updated_at": datetime.now(tz=UTC).isoformat(),
        "models_dir": str(models_dir),
        "models": items,
    }


def write_inventory(inventory: dict[str, Any], status_dir: Path) -> Path:
    """Atomically write models_inventory.json into *status_dir*."""
    status_dir.mkdir(parents=True, exist_ok=True)
    target = status_dir / "models_inventory.json"
    fd, tmp_name = tempfile.mkstemp(dir=status_dir, prefix=".models_inventory.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(inventory, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, target)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target


def pull_model_entry(
    entry: ModelCatalogEntry,
    *,
    models_dir: Path,
    client: httpx.Client,
    min_free_disk_gb: int = DEFAULT_MIN_FREE_DISK_GB,
    disk_usage_fn: Any = None,
    dry_run: bool = False,
) -> dict[str, str]:
    """Validate and download all files for a single catalog entry."""
    validate_catalog_entry(entry)
    if entry.backend == "ollama":
        print(
            f"SKIP [{entry.model_id}]: backend=ollama (managed via Ollama pull profile, not HTTP)"
        )
        return {}

    if not dry_run:
        models_dir.mkdir(parents=True, exist_ok=True)
        check_disk_space(
            models_dir,
            min_free_gb=min_free_disk_gb,
            usage_fn=disk_usage_fn,
            raise_on_low=True,
        )

    hashes: dict[str, str] = {}
    for file_spec in entry.files:
        dest = models_dir / file_spec.rel_path
        if dest.is_file():
            existing_sha = compute_sha256(dest)
            if file_spec.sha256 and existing_sha != file_spec.sha256:
                raise ModelProvisioningError(
                    f"Existing file {dest} failed SHA-256 verification "
                    f"(expected {file_spec.sha256}, got {existing_sha})"
                )
            verify_binary_magic(file_spec.rel_path, dest)
            hashes[file_spec.rel_path] = existing_sha
            print(f"OK [cached]: {file_spec.rel_path} ({existing_sha[:12]}...)")
            continue

        if dry_run:
            print(f"DRY-RUN: would fetch {file_spec.url} -> {dest}")
            continue

        print(f"PULL: {file_spec.rel_path} <- {file_spec.url}")
        hashes[file_spec.rel_path] = _download_file_resumable(client, file_spec, dest)
        print(f"OK [verified]: {file_spec.rel_path} ({hashes[file_spec.rel_path][:12]}...)")
    return hashes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-trust resumable model provisioner (U25, VSEC-19, VSEC-39)"
    )
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    parser.add_argument("--status-dir", type=Path, default=DEFAULT_STATUS_DIR)
    parser.add_argument("--list", action="store_true", help="List catalog models")
    parser.add_argument("--status", action="store_true", help="Write & print inventory status")
    parser.add_argument("--model", action="append", default=[], help="Pull specific model ID(s)")
    parser.add_argument("--all-required", action="store_true", help="Pull all required non-Ollama")
    parser.add_argument("--dry-run", action="store_true", help="Validate without downloading")
    parser.add_argument("--min-free-gb", type=int, default=DEFAULT_MIN_FREE_DISK_GB)
    args = parser.parse_args(argv)

    catalog = load_model_catalog(args.catalog)
    by_id = {entry.model_id: entry for entry in catalog}

    if args.list:
        for entry in catalog:
            tag = "required" if entry.required else "optional"
            print(
                f"{entry.model_id} | {entry.backend} | {entry.license_code} | "
                f"{entry.size_gb:.2f} GB | {tag} | {entry.display_name}"
            )
        return 0

    if args.status and not args.model and not args.all_required:
        inventory = build_inventory(catalog, args.models_dir)
        out = write_inventory(inventory, args.status_dir)
        print(json.dumps(inventory, indent=2))
        print(f"Wrote inventory to {out}", file=sys.stderr)
        return 0

    targets: list[ModelCatalogEntry] = []
    if args.all_required:
        targets.extend(e for e in catalog if e.required and e.backend != "ollama")
    for model_id in args.model:
        if model_id not in by_id:
            print(f"ERROR: Unknown model id {model_id!r}", file=sys.stderr)
            return 1
        entry = by_id[model_id]
        if entry not in targets:
            targets.append(entry)

    if not targets:
        parser.print_help()
        return 0

    recorded_hashes: dict[str, str] = {}
    try:
        with httpx.Client(timeout=httpx.Timeout(60.0, read=600.0)) as client:
            for entry in targets:
                pulled = pull_model_entry(
                    entry,
                    models_dir=args.models_dir,
                    client=client,
                    min_free_disk_gb=args.min_free_gb,
                    dry_run=args.dry_run,
                )
                recorded_hashes.update(pulled)
    except (BannedLicenseError, ModelProvisioningError, httpx.HTTPError, RuntimeError) as exc:
        print(f"ERROR [MODEL-PULL]: {exc}", file=sys.stderr)
        return 1

    if not args.dry_run:
        inventory = build_inventory(catalog, args.models_dir, recorded_hashes=recorded_hashes)
        out = write_inventory(inventory, args.status_dir)
        print(f"Inventory updated: {out}")
    else:
        print("DRY-RUN complete (zero files written).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
