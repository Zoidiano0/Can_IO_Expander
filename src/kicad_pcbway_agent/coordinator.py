"""Coordinador principal del flujo KiCad -> PCBWay."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import AgentConfig, load_agent_config, load_pcbway_rules
from .exporter import ManufacturingExporter
from .kicad_runner import KiCadRunner
from .pcbway_packager import PCBWayPackager
from .validator import ProjectValidator


@dataclass
class KiCadProjectFiles:
    name: str
    root: Path
    project_file: Path
    schematic_file: Path | None
    pcb_file: Path | None


class KiCadPCBWayCoordinator:
    """Orquesta verificación de entorno, validación, exportación y empaquetado PCBWay."""

    def __init__(self, config: AgentConfig | None = None) -> None:
        self.config = config or load_agent_config()
        self.rules = load_pcbway_rules(self.config.pcbway_rules_path)
        self.runner = KiCadRunner(
            mode=self.config.kicad_mode,
            cli_binary=self.config.cli_binary,
            flatpak_app_id=self.config.flatpak_app_id,
        )
        self.validator = ProjectValidator(self.runner, self.rules)
        self.exporter = ManufacturingExporter(self.runner, self.rules)
        self.packager = PCBWayPackager()

    def discover_project(self, project_dir: Path) -> KiCadProjectFiles:
        project_dir = project_dir.resolve()
        pro_files = list(project_dir.glob("*.kicad_pro"))
        if not pro_files:
            raise FileNotFoundError(f"No se encontró ningún archivo .kicad_pro en {project_dir}")
        pro = pro_files[0]
        stem = pro.stem
        sch = project_dir / f"{stem}.kicad_sch"
        pcb = project_dir / f"{stem}.kicad_pcb"
        return KiCadProjectFiles(
            name=stem,
            root=project_dir,
            project_file=pro,
            schematic_file=sch if sch.exists() else None,
            pcb_file=pcb if pcb.exists() else None,
        )

    def check_environment(self) -> dict[str, str]:
        return {
            "kicad_version": self.runner.version(),
            "kicad_command": " ".join(self.runner.base_command),
            "projects_dir": str(self.config.projects_dir),
            "outputs_dir": str(self.config.outputs_dir),
            "scope": self.config.scope,
            "target_vendor": self.config.target_vendor,
        }
