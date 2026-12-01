"""Carga de configuración del agente y reglas de PCBWay."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AGENT_CONFIG = PROJECT_ROOT / "config" / "agent_config.yaml"
DEFAULT_PCBWAY_RULES = PROJECT_ROOT / "config" / "pcbway_rules.yaml"


@dataclass
class AgentConfig:
    root: Path
    kicad_mode: str
    flatpak_app_id: str
    cli_binary: str
    projects_dir: Path
    outputs_dir: Path
    pcbway_rules_path: Path
    target_vendor: str
    scope: str
    default_layers: int
    units: str
    raw: dict[str, Any]


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_agent_config(config_path: Path | None = None) -> AgentConfig:
    cfg_path = config_path or DEFAULT_AGENT_CONFIG
    data = load_yaml(cfg_path)
    root = cfg_path.resolve().parents[1]

    kicad_cfg = data.get("kicad", {})
    paths_cfg = data.get("paths", {})
    mfg_cfg = data.get("manufacturing", {})

    return AgentConfig(
        root=root,
        kicad_mode=kicad_cfg.get("mode", "auto"),
        flatpak_app_id=kicad_cfg.get("flatpak_app_id", "org.kicad.KiCad"),
        cli_binary=kicad_cfg.get("cli_binary", "kicad-cli"),
        projects_dir=(root / paths_cfg.get("projects_dir", "projects")).resolve(),
        outputs_dir=(root / paths_cfg.get("outputs_dir", "outputs")).resolve(),
        pcbway_rules_path=(root / paths_cfg.get("pcbway_rules", "config/pcbway_rules.yaml")).resolve(),
        target_vendor=mfg_cfg.get("target_vendor", "pcbway"),
        scope=mfg_cfg.get("scope", "pcba"),
        default_layers=int(mfg_cfg.get("default_layers", 2)),
        units=mfg_cfg.get("units", "mm"),
        raw=data,
    )


def load_pcbway_rules(rules_path: Path | None = None) -> dict[str, Any]:
    return load_yaml(rules_path or DEFAULT_PCBWAY_RULES)
