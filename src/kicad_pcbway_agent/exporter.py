"""Exportación de artefactos de manufactura (4 capas Gerbers, Drill, BOM y CPL PCBWay)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .kicad_runner import CommandResult, KiCadRunner

DEFAULT_4LAYER_GERBERS = [
    "F.Cu",
    "In1.Cu",
    "In2.Cu",
    "B.Cu",
    "F.Paste",
    "B.Paste",
    "F.Silkscreen",
    "B.Silkscreen",
    "F.Mask",
    "B.Mask",
    "Edge.Cuts",
]


class ManufacturingExporter:
    """Invoca kicad-cli para exportar todos los archivos necesarios para PCB + PCBA."""

    def __init__(self, runner: KiCadRunner, pcbway_rules: dict[str, Any]) -> None:
        self.runner = runner
        self.pcbway_rules = pcbway_rules

    def export_gerbers(self, pcb_path: Path, output_dir: Path, layers: list[str] | None = None) -> CommandResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        gerber_cfg = self.pcbway_rules.get("gerber_export", {})
        selected_layers = layers or gerber_cfg.get("layers") or DEFAULT_4LAYER_GERBERS
        args = [
            "pcb",
            "export",
            "gerbers",
            "--output",
            str(output_dir),
            "--layers",
            ",".join(selected_layers),
            "--subtract-soldermask",
            "--use-drill-file-origin",
        ]
        if gerber_cfg.get("use_protel_extensions", True):
            args.append("--board-plot-params")
        args.append(str(pcb_path))
        return self.runner.run(args)

    def export_drill(self, pcb_path: Path, output_dir: Path) -> CommandResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        return self.runner.run(
            [
                "pcb",
                "export",
                "drill",
                "--output",
                str(output_dir) + "/",
                "--format",
                "excellon",
                "--drill-origin",
                "plot",
                "--excellon-units",
                "mm",
                "--generate-map",
                "--map-format",
                "gerberx2",
                str(pcb_path),
            ]
        )

    def export_cpl(self, pcb_path: Path, output_csv: Path) -> CommandResult:
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        args = [
            "pcb",
            "export",
            "pos",
            "--output",
            str(output_csv),
            "--format",
            "csv",
            "--units",
            "mm",
            "--side",
            "both",
            "--use-drill-file-origin",
        ]
        if self.pcbway_rules.get("pcba", {}).get("cpl", {}).get("exclude_dnp", True):
            args.append("--exclude-dnp")
        args.append(str(pcb_path))
        return self.runner.run(args)

    def export_bom(self, schematic_path: Path, output_csv: Path) -> CommandResult:
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        return self.runner.run(
            [
                "sch",
                "export",
                "bom",
                "--output",
                str(output_csv),
                "--fields",
                "Reference,${QUANTITY},Manufacturer,MPN,Value,Footprint,MountType,${DNP}",
                "--labels",
                "Designator,Qty,Manufacturer,Mfg Part #,Description / Value,Package / Footprint,Type (SMD/THT),DNP",
                "--group-by",
                "Value,Footprint,MPN",
                str(schematic_path),
            ]
        )
