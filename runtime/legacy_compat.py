"""Compatibility-only helpers explicitly excluded from the canonical runtime path."""

from __future__ import annotations

LEGACY_COMPATIBILITY_NOTICE = (
    "This module exists only for migration-time compatibility. Canonical skill-first execution "
    "must not route through legacy CLI dispatch, provider-config AI helpers, or argparse reconstruction."
)

