"""ASGI entrypoint for `uvicorn vi_automation.api.main:app` (`vi-api`)."""

from __future__ import annotations

from vi_automation.api.app import create_api_app

app = create_api_app()
