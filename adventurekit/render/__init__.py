"""adventurekit.render — backends, and the seam they sit behind."""

from . import base  # noqa: F401  (re-exported so callers can reach `render.base`)
from .base import RenderResult, Renderer, get, listing

__all__ = ["base", "RenderResult", "Renderer", "get", "listing"]
