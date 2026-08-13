# filename: rendering/__init__.py

"""Markdown + JSON renderers for the final output artefacts."""

from .func_spec_renderer import render_functional_spec
from .metadata_sidecar import build_metadata_sidecar
from .tech_spec_renderer import render_technical_spec

__all__ = ["build_metadata_sidecar", "render_functional_spec", "render_technical_spec"]
