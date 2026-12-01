"""Validación ERC, DRC y comprobaciones DFM/PCBA para PCBWay."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .kicad_runner import KiCadRunner


@dataclass
class ValidationReport:
    erc_ok: bool
    drc_ok: bool
    erc_report_path: Path | None
    drc_report_path: Path | None
    summary: dict[str, Any]


class ProjectValidator:
    """Ejecuta ERC en esquemático y DRC en PCB usando kicad-cli."""

    def __init__(self, runner: KiCadRunner, pcbway_rules: dict[str, Any]) -> None:
        self.runner = runner
        self.pcbway_rules = pcbway_rules

    def run_erc(self, schematic_path: Path, output_json: Path) -> tuple[bool, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        res = self.runner.run(
            [
                "sch",
                "erc",
                "--format",
                "json",
                "--severity-all",
                "--output",
                str(output_json),
                str(schematic_path),
            ]
        )
        return res.ok, output_json

    def run_drc(self, pcb_path: Path, output_json: Path) -> tuple[bool, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        res = self.runner.run(
            [
                "pcb",
                "drc",
                "--format",
                "json",
                "--severity-all",
                "--schematic-parity",
                "--output",
                str(output_json),
                str(pcb_path),
            ]
        )
        return res.ok, output_json

    @staticmethod
    def summarize_json_report(report_path: Path) -> dict[str, Any]:
        if not report_path.exists():
            return {"exists": False, "violations": 0}
        data = json.loads(report_path.read_text(encoding="utf-8"))
        violations = data.get("violations", [])
        unconnected = data.get("unconnected_items", [])
        return {
            "exists": True,
            "violations": len(violations),
            "unconnected_items": len(unconnected),
        }
