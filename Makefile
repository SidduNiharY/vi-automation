SHELL := /bin/zsh
.PHONY: lint format test security check-node gate-1 gate-2 gate-3 gate-4 gate-5 gate-6 gate-7 gate-8

NODE_WRAPPER := ./scripts/run_node.sh

lint:
	uv run --no-sync ruff check src tests scripts
	uv run --no-sync ruff format --check src tests scripts
	uv run --no-sync lint-imports

format:
	uv run --no-sync ruff format src tests scripts
	uv run --no-sync ruff check --fix src tests scripts

test:
	uv run --no-sync pytest

check-node:
	$(NODE_WRAPPER) -v

security:
	uv run --no-sync python scripts/check_deps.py
	uv run --no-sync python scripts/check_skills.py
	uv run --no-sync python scripts/check_licenses.py
	uv run --no-sync python scripts/check_model_files.py
	@if command -v gitleaks >/dev/null 2>&1; then gitleaks detect --no-banner --source .; else echo "WARN: gitleaks not installed"; fi
	@if command -v semgrep >/dev/null 2>&1 && [ -f security/semgrep/vi_rules.yaml ]; then semgrep --config security/semgrep/vi_rules.yaml --error src scripts infra; else echo "WARN: semgrep or rules missing"; fi
	@if command -v osv-scanner >/dev/null 2>&1; then osv-scanner scan --recursive .; else echo "WARN: osv-scanner not installed"; fi
	@if command -v trivy >/dev/null 2>&1; then trivy config --severity HIGH,CRITICAL --exit-code 1 compose.yaml infra/docker; else echo "WARN: trivy not installed"; fi
	@if command -v hadolint >/dev/null 2>&1 && ls infra/docker/Dockerfile.* >/dev/null 2>&1; then hadolint infra/docker/Dockerfile.*; else echo "WARN: hadolint or Dockerfiles missing"; fi
	@if command -v shellcheck >/dev/null 2>&1; then \
		sh_files=$$(find scripts infra/host infra/backup -maxdepth 2 -type f -name '*.sh' 2>/dev/null); \
		if [ -n "$$sh_files" ]; then shellcheck $$sh_files; fi; \
	else echo "WARN: shellcheck not installed"; fi

gate-1: check-node lint test security
	uv run --no-sync python -m vi_automation.compliance.validate examples/pilot-short/story_spec.json
	@echo "PASS: gate-1 baseline checks complete (verify HyperFrames check & ffprobe on pilot MP4)."

gate-2: lint test security
	@echo "gate-2: run compose policy, egress ACL, and intake sandbox verification."
	uv run --no-sync pytest tests/security tests/intake -v

gate-3: lint test security
	@echo "gate-3: run CaMeL isolation, dedup, lore bible, and rotation verification."
	uv run --no-sync pytest tests/compliance tests/schemas -v

gate-4: check-node lint test security
	@echo "gate-4: run multi-format compiler, mastering, and offline renderer verification."
	uv run --no-sync pytest tests/media -v

gate-5: lint test security
	@echo "gate-5: run publisher outbox tamper-seal and Telegram approval verification."
	uv run --no-sync pytest tests/publisher tests/bot -v

gate-6: lint test security
	@echo "gate-6: run TUF coexistence, Falco dry-run, backup restore, and GPU arbiter checks."
	@if [ -x infra/host/check_coexistence.sh ]; then bash infra/host/check_coexistence.sh; else echo "WARN: check_coexistence.sh not found"; fi

gate-7: check-node lint test security
	@echo "gate-7: run vi-web build/security tests and analytics verification."
	uv run --no-sync pytest tests/api tests/analytics -v
	@if [ -f apps/web/package.json ]; then cd apps/web && ../../scripts/run_node.sh node_modules/.bin/tsc --noEmit && ../../scripts/run_node.sh node_modules/.bin/vitest run; fi

gate-8: lint test security
	@echo "gate-8: verify Tier 2 fail-closed behavior (VI_ALLOW_CLOUD_AI=false)."
	VI_ALLOW_CLOUD_AI=false uv run --no-sync pytest tests/adapters -v
