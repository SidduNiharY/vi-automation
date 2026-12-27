"""Falco 30-vi-lists.yaml and 40-vi-rules.yaml validation and TechRadar non-overlap tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
LISTS_FILE = REPO_ROOT / "infra" / "falco" / "30-vi-lists.yaml"
RULES_FILE = REPO_ROOT / "infra" / "falco" / "40-vi-rules.yaml"
COMPOSE_FILE = REPO_ROOT / "compose.yaml"


def _load_list_yaml(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    return data


def test_falco_lists_cover_all_vi_services_without_techradar_overlap() -> None:
    lists_doc = _load_list_yaml(LISTS_FILE)
    compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))

    defined_lists = {item["list"]: item["items"] for item in lists_doc if "list" in item}
    defined_macros = {item["macro"]: item["condition"] for item in lists_doc if "macro" in item}

    assert "vi_app_container" in defined_macros
    assert 'container.name startswith "vi-"' in defined_macros["vi_app_container"]

    for name in defined_lists:
        assert name.startswith("vi_"), f"Falco list {name!r} must use vi_ prefix"
        assert "techradar" not in name.lower()
        assert not name.startswith("tr_")

    for svc_name in compose["services"]:
        if svc_name == "vi-egress-probe":
            continue
        expected_list = f"{svc_name.replace('-', '_')}_programs"
        assert expected_list in defined_lists, f"Missing Falco program list {expected_list}"
        assert len(defined_lists[expected_list]) >= 1


def test_falco_rules_ten_vi_rules_and_tight_egress_boundaries() -> None:
    rules_doc = _load_list_yaml(RULES_FILE)
    rules_by_name = {item["rule"]: item for item in rules_doc if "rule" in item}

    expected_vi_rules = {
        "VI shell or package manager in container",
        "VI network tool in container",
        "VI unexpected program",
        "VI connection from no-network service",
        "VI connection outside allowed peers",
        "VI outbound not via squid",
        "VI secret read by unexpected program",
        "VI write outside tmpfs or volumes",
        "VI new root process",
        "VI docker socket access",
    }
    assert expected_vi_rules.issubset(rules_by_name.keys())

    # Never define TR/TechRadar rules in vi drop-ins or embed '#' inside YAML folded conditions.
    for rule_name, rule_obj in rules_by_name.items():
        assert not rule_name.startswith("TR "), f"Clobbers TechRadar rule name: {rule_name}"
        assert "techradar" not in rule_name.lower()
        assert "#" not in str(rule_obj.get("condition", "")), (
            f"Embedded '#' inside YAML folded condition breaks Falco syntax in {rule_name!r}"
        )

    # Rule 6 (VI outbound not via squid) must pin vi-squid 10.250.20.2 and NOT allow 10.0.0.0/8
    # or LAN 192.168.0.0/16 (prevents reaching TechRadar's 10.250.10.2 or LAN devices).
    outbound_cond = rules_by_name["VI outbound not via squid"]["condition"]
    assert "10.250.20.2" in outbound_cond
    assert "10.0.0.0/8" not in outbound_cond
    assert "192.168.0.0/16" not in outbound_cond

    # Rule 5 (VI connection outside allowed peers) must NOT allow 10.0.0.0/8 or 192.168.0.0/16.
    peers_cond = rules_by_name["VI connection outside allowed peers"]["condition"]
    assert "10.250.20.0/24" in peers_cond
    assert "10.0.0.0/8" not in peers_cond
    assert "192.168.0.0/16" not in peers_cond


def test_falco_nvidia_cdi_override_is_append_only_and_narrow() -> None:
    rules_doc = _load_list_yaml(RULES_FILE)
    memfd_rules = [r for r in rules_doc if r.get("rule") == "Fileless execution via memfd_create"]
    assert len(memfd_rules) == 1
    override_rule = memfd_rules[0]

    assert override_rule.get("override") == {"condition": "append"}
    cond = override_rule["condition"]
    assert "proc.pexepath = /usr/bin/nvidia-cdi-hook" in cond
    assert 'proc.exepath = "memfd:runc_cloned:ldconfig"' in cond
    assert "techradar" not in cond.lower()
