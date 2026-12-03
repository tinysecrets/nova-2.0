"""Vercel-compatible NOVA application entrypoint."""
from nova.ui.web.server import app

__all__ = ["app"]
