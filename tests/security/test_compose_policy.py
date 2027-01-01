"""Compose, Dockerfile, Squid allowlist, and coexistence policy tests (VSEC-01..VSEC-40)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE_FILE = REPO_ROOT / "compose.yaml"
COMPOSE_DEV_FILE = REPO_ROOT / "compose.dev.yaml"
EXCEPTIONS_FILE = REPO_ROOT / "infra" / "policy" / "compose_exceptions.yaml"
SQUID_CONF = REPO_ROOT / "infra" / "squid" / "squid.conf"
SQUID_DIR = REPO_ROOT / "infra" / "squid"

TECHRADAR_PORTS = {3000, 3001, 7860, 8384, 11434, 11435, 55432}
REQUIRED_NO_NETWORK_SERVICES = {"vi-clamav", "vi-intake-parser", "vi-renderer", "vi-blender"}
SHA256_DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")
PUBLISHED_PORT_RE = re.compile(r"^127\.0\.0\.1:(\d+):(\d+)(?:/(?:tcp|udp))?$")


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _load_exceptions_by_service() -> dict[str, list[dict[str, Any]]]:
    data = _load_yaml(EXCEPTIONS_FILE)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in data.get("exceptions", []):
        assert len(str(entry.get("justification", "")).strip()) >= 20, (
            f"Exception for {entry.get('service')} must have >=20-char justification."
        )
        grouped.setdefault(entry["service"], []).append(entry)
    return grouped


def test_compose_project_identity_and_disjoint_subnet() -> None:
    compose = _load_yaml(COMPOSE_FILE)
    assert compose["name"] == "vi"

    networks = compose["networks"]
    egress = networks["vi_egress_internal"]
    assert egress.get("internal") is True
    ipam_cfg = egress["ipam"]["config"][0]
    assert ipam_cfg["subnet"] == "10.250.20.0/24"
    assert ipam_cfg["ip_range"] == "10.250.20.128/25"
    assert ipam_cfg["subnet"] != "10.250.10.0/24"

    edge = networks["vi_edge"]
    assert edge["driver_opts"]["com.docker.network.bridge.enable_ip_masquerade"] == "false"


def test_compose_ports_loopback_only_and_disjoint_range() -> None:
    for path in (COMPOSE_FILE, COMPOSE_DEV_FILE):
        compose = _load_yaml(path)
        for svc_name, svc in compose.get("services", {}).items():
            for raw_port in svc.get("ports", []):
                port_str = str(raw_port)
                wildcard = ".".join(["0", "0", "0", "0"])
                assert not port_str.startswith(wildcard), f"{svc_name} binds wildcard: {port_str}"
                match = PUBLISHED_PORT_RE.match(port_str)
                assert match, f"{path.name}:{svc_name} port must bind 127.0.0.1:<port>: {port_str}"
                host_port = int(match.group(1))
                assert 18000 <= host_port <= 18999, (
                    f"{path.name}:{svc_name} port {host_port} outside 18000-18999"
                )
                assert host_port not in TECHRADAR_PORTS


def test_compose_baseline_hardening_and_exceptions() -> None:
    compose = _load_yaml(COMPOSE_FILE)
    exceptions = _load_exceptions_by_service()

    for svc_name, svc in compose["services"].items():
        assert svc.get("privileged") is not True, f"{svc_name} must never be privileged"
        assert svc.get("network_mode") != "host", f"{svc_name} must never use host network_mode"
        assert "ALL" in svc.get("cap_drop", []), f"{svc_name} missing cap_drop: ALL"
        assert "no-new-privileges:true" in svc.get("security_opt", []), (
            f"{svc_name} missing no-new-privileges:true"
        )
        assert svc.get("mem_limit"), f"{svc_name} missing mem_limit"
        assert svc.get("cpus"), f"{svc_name} missing cpus"
        assert svc.get("pids_limit"), f"{svc_name} missing pids_limit"

        # No container may mount the host Docker socket or root/home directories.
        for vol in svc.get("volumes", []):
            vol_str = str(vol)
            assert "/var/run/docker.sock" not in vol_str, f"{svc_name} mounts docker.sock!"
            assert not vol_str.startswith("/:/"), f"{svc_name} mounts host root /!"
            assert not vol_str.startswith("/home:"), f"{svc_name} mounts /home!"

        # Check exec-form healthchecks.
        hc = svc.get("healthcheck")
        assert isinstance(hc, dict), f"{svc_name} missing healthcheck"
        test_cmd = hc.get("test")
        assert isinstance(test_cmd, list) and test_cmd[0] == "CMD", (
            f"{svc_name} healthcheck must be exec-form ['CMD', ...]"
        )

        # Check non-root user & cap_add against compose_exceptions.yaml.
        svc_exc = exceptions.get(svc_name, [])
        allows_root = any(e.get("runs_as_root_entrypoint") is True for e in svc_exc)
        allowed_users = {str(e["allowed_user"]) for e in svc_exc if "allowed_user" in e}
        allowed_users.add("1000:1000")
        if not allows_root:
            assert str(svc.get("user")) in allowed_users, (
                f"{svc_name} user={svc.get('user')!r} not in {allowed_users}"
            )

        allowed_caps = {cap for e in svc_exc for cap in e.get("allowed_caps", [])}
        for cap in svc.get("cap_add", []):
            assert cap in allowed_caps, f"{svc_name} cap_add {cap!r} not in compose_exceptions.yaml"

        # Check read_only: true unless service has an explicit read_only: false exception.
        if svc.get("read_only") is not True:
            assert any(e.get("read_only") is False for e in svc_exc), (
                f"{svc_name} has read_only={svc.get('read_only')!r} without documented exception"
            )


def test_no_network_sandboxes_and_postgres_pg_isready() -> None:
    compose = _load_yaml(COMPOSE_FILE)
    svcs = compose["services"]

    for svc_name in REQUIRED_NO_NETWORK_SERVICES:
        assert svcs[svc_name].get("network_mode") == "none", (
            f"{svc_name} MUST run with network_mode: none"
        )
        assert "networks" not in svcs[svc_name]

    pg_hc = svcs["vi-postgres"]["healthcheck"]["test"]
    assert pg_hc[1] == "/usr/lib/postgresql/18/bin/pg_isready", (
        "vi-postgres must call /usr/lib/postgresql/18/bin/pg_isready directly"
    )


def test_publisher_outbox_isolation_and_readonly_exports() -> None:
    compose = _load_yaml(COMPOSE_FILE)
    pub = compose["services"]["vi-publisher"]

    vols = [str(v) for v in pub.get("volumes", [])]
    assert "./data/approved-exports:/data/approved-exports:ro" in vols
    for forbidden in ("raw-stories", "raw-media", "clean", "render-bundles", "mac-uploads"):
        assert all(forbidden not in v for v in vols), f"vi-publisher must not mount {forbidden}"

    # OAuth tokens must be mounted ONLY in vi-publisher.
    oauth_secrets = {"yt_oauth_client", "yt_refresh_token", "ig_access_token"}
    for svc_name, svc in compose["services"].items():
        mounted = set(svc.get("secrets", []))
        if svc_name == "vi-publisher":
            assert oauth_secrets.issubset(mounted)
        else:
            assert mounted.isdisjoint(oauth_secrets), (
                f"{svc_name} must never mount publisher OAuth secrets: {mounted & oauth_secrets}"
            )


def test_all_images_and_dockerfiles_pinned_with_sha256() -> None:
    compose = _load_yaml(COMPOSE_FILE)
    for svc_name, svc in compose["services"].items():
        if "image" in svc:
            assert SHA256_DIGEST_RE.search(svc["image"]), (
                f"{svc_name} image missing @sha256 digest: {svc['image']}"
            )

    dockerfiles = sorted((REPO_ROOT / "infra").rglob("Dockerfile*"))
    assert len(dockerfiles) >= 5
    for df in dockerfiles:
        stages: set[str] = set()
        for line in df.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^\s*FROM\s+(\S+)(?:\s+AS\s+(\S+))?", line, re.IGNORECASE)
            if not match:
                continue
            image_ref, alias = match.group(1), match.group(2)
            if image_ref not in stages:
                assert SHA256_DIGEST_RE.search(image_ref), f"{df}: unpinned FROM {image_ref}"
            if alias:
                stages.add(alias)


def test_squid_config_and_allowlists_fail_closed() -> None:
    squid_text = SQUID_CONF.read_text(encoding="utf-8")
    for required in (
        "acl SSL_ports port 443",
        "acl blocked_dst dst",
        "100.64.0.0/10",
        "169.254.0.0/16",
        "http_access deny blocked_dst",
        "http_access deny !CONNECT",
        "http_access deny CONNECT !SSL_ports",
        "http_access deny all",
        "read_timeout 30 minutes",
        "request_body_max_size 0 KB",
        "pinger_enable off",
        "10.250.20.10",
        "10.250.20.11",
        "10.250.20.12",
        "10.250.20.13",
        "10.250.20.14",
        "10.250.20.15",
        "10.250.20.16",
        "allow_models.txt",
        "src_model_pull",
    ):
        assert required in squid_text, f"squid.conf missing required directive: {required}"

    # VSEC-28: allow_cloud_ai.txt MUST ship comments-only by default.
    cloud_active = [
        line.strip()
        for line in (SQUID_DIR / "allow_cloud_ai.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert cloud_active == [], f"allow_cloud_ai.txt must be empty by default: {cloud_active}"

    # VSEC-39: permanently banned domains never appear in any active allowlist.
    banned_domains = ("reddit.com", "gutenberg.org", "bit.ly", "t.co", "tinyurl.com")
    for allow_file in sorted(SQUID_DIR.glob("allow_*.txt")):
        active_domains = [
            line.strip().lower()
            for line in allow_file.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        for domain in active_domains:
            norm_domain = domain.lstrip(".")
            assert "pixabay" not in norm_domain, f"Banned domain {domain!r} in {allow_file.name}"
            for banned in banned_domains:
                assert not (norm_domain == banned or norm_domain.endswith("." + banned)), (
                    f"Banned domain {domain!r} in {allow_file.name}"
                )


def test_model_pull_profile_and_jarvis_ollama_override() -> None:
    compose = _load_yaml(COMPOSE_FILE)
    mp = compose["services"]["vi-model-pull"]
    assert mp["profiles"] == ["model-pull"]
    assert mp["restart"] == "no"
    assert mp["networks"]["vi_egress_internal"]["ipv4_address"] == "10.250.20.16"
    assert mp["environment"]["HF_HUB_OFFLINE"] == "0"
    assert mp["environment"]["HTTPS_PROXY"] == "http://vi-squid:3128"
    assert mp["read_only"] is True
    assert str(mp["user"]) == "1000:1000"

    # Runtime containers MUST stay HF_HUB_OFFLINE=1.
    for rt_svc in ("vi-worker", "vi-voice", "vi-intake-parser", "vi-comfyui"):
        assert compose["services"][rt_svc]["environment"]["HF_HUB_OFFLINE"] == "1"

    allow_models = [
        line.strip()
        for line in (SQUID_DIR / "allow_models.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    for needed in (
        "huggingface.co",
        ".xethub.hf.co",
        "registry.ollama.ai",
        ".r2.cloudflarestorage.com",
    ):
        assert needed in allow_models

    jarvis_override = _load_yaml(REPO_ROOT / "compose.jarvis.yaml")
    assert set(jarvis_override["services"].keys()) == {"vi-worker", "vi-api", "vi-blender"}
    assert jarvis_override["networks"]["techradar_edge_llm"]["external"] is True
    for svc_name in ("vi-worker", "vi-api"):
        assert (
            jarvis_override["services"][svc_name]["environment"]["VI_OLLAMA_BASE_URL"]
            == "http://techradar-ollama-guard-1:11435"
        )
    vi_api_env = jarvis_override["services"]["vi-api"]["environment"]
    assert vi_api_env["VI_TECHRADAR_VAULT_DIR"] == "/data/techradar-vault"
    vi_api_volumes = jarvis_override["services"]["vi-api"].get("volumes", [])
    assert any(
        isinstance(vol, str) and vol.endswith(":/data/techradar-vault:ro") for vol in vi_api_volumes
    )
    blender = compose["services"]["vi-blender"]
    assert blender["network_mode"] == "none"
    assert blender["read_only"] is True
    assert str(blender["user"]) == "1000:1000"
    assert "ALL" in blender["cap_drop"]
    assert blender["healthcheck"]["test"] == ["CMD", "blender", "--version"]

    # Phase 14: Headless NVIDIA EGL env on jarvis override + pinned Blender 4.5.18 / Rhubarb 1.14.0
    blender_env = jarvis_override["services"]["vi-blender"]["environment"]
    assert blender_env["NVIDIA_VISIBLE_DEVICES"] == "all"
    assert blender_env["NVIDIA_DRIVER_CAPABILITIES"] == "compute,utility,graphics,video"
    assert blender_env["DISPLAY"] == ""
    assert blender_env["EGL_PLATFORM"] == "surfaceless"
    assert blender_env["__EGL_VENDOR_LIBRARY_DIRS"] == "/usr/share/glvnd/egl_vendor.d"
    assert "networks" not in jarvis_override["services"]["vi-blender"]

    blender_df = (REPO_ROOT / "infra" / "docker" / "Dockerfile.blender").read_text(encoding="utf-8")
    assert "blender-4.5.18-linux-x64.tar.xz" in blender_df
    assert "1109ac2261edee8d1074283ddefc6f150a7590e1d6c73ac00144ce64cc81ffad" in blender_df
    assert "Rhubarb-Lip-Sync-1.14.0-Linux.zip" in blender_df
    assert "a9a9074862cff47b2d59b8bf399a678a3b0b74f9452ad6ad94cb292913dd8667" in blender_df
    assert "371de58a09cde25469771796e8d7fdd49d81d902bd8c722ec7bf110aa2abb4ef" in blender_df
    blender_df_active = "\n".join(
        line for line in blender_df.splitlines() if not line.lstrip().startswith("#")
    )
    assert "xvfb" not in blender_df_active.lower()
    assert "COPY --chown=1000:1000 scripts/blender_*.py /app/scripts/" in blender_df
    assert "COPY --chown=1000:1000 scripts/build_3d_*.py /app/scripts/" in blender_df

    renderer_df = (REPO_ROOT / "infra" / "docker" / "Dockerfile.renderer").read_text(
        encoding="utf-8"
    )
    assert "Montserrat-ExtraBold.ttf" in renderer_df
    assert "d3ac6a843d3ba6d5cafd44cf39e437055c8aed7e261010f595f57d3c7b3e2c1b" in renderer_df
    assert "Rubik-ExtraBold.ttf" in renderer_df
    assert "b20d92699fb99df86b2271e956f2119d62c89fc0f479641cec980cdd293ea23d" in renderer_df
    assert "fc-cache -f" in renderer_df
    assert compose["services"]["vi-renderer"]["network_mode"] == "none"
