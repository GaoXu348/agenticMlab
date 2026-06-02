"""Scenario registry.

The backend has one top-level simulation unit: a scenario. A scenario owns its
initial world, entities, schedule, observation hooks, and action handlers.
"""
from __future__ import annotations

import importlib
import logging
import pkgutil
from typing import Any

from app.scenarios.base import ScenarioManifest

log = logging.getLogger(__name__)

SCENARIO_REGISTRY: dict[str, ScenarioManifest] = {}


def discover_scenarios() -> None:
    package = importlib.import_module("app.scenarios")
    for _importer, modname, ispkg in pkgutil.iter_modules(package.__path__):
        if not ispkg or modname.startswith("_"):
            continue
        try:
            mod = importlib.import_module(f"app.scenarios.{modname}.scenario")
        except Exception:
            log.exception("failed to import scenario %s", modname)
            continue
        manifest = getattr(mod, "manifest", None)
        if isinstance(manifest, ScenarioManifest):
            SCENARIO_REGISTRY[manifest.id] = manifest
            log.info("registered scenario: %s (%s)", manifest.id, manifest.label)


def get_scenario(scenario_id: str) -> ScenarioManifest:
    if not SCENARIO_REGISTRY:
        discover_scenarios()
    try:
        return SCENARIO_REGISTRY[scenario_id]
    except KeyError as exc:
        raise ValueError(f"unknown scenario: {scenario_id!r}") from exc


def list_scenarios() -> list[dict[str, Any]]:
    if not SCENARIO_REGISTRY:
        discover_scenarios()
    return [
        {
            "id": m.id,
            "label": m.label,
            "mapKind": m.map_kind,
            "defaultTask": m.default_task,
            "carryingColors": m.carrying_colors,
            "agentProfiles": {pid: p.to_display_dict() for pid, p in m.agent_profiles.items()},
        }
        for m in SCENARIO_REGISTRY.values()
    ]
