"""CLI del agente KiCad -> PCBWay."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .coordinator import KiCadPCBWayCoordinator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kicad-pcbway",
        description="Agente coordinador KiCad -> PCBWay (PCB + PCBA)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check-env", help="Verifica KiCad CLI, rutas y configuración del agente")

    val_p = sub.add_parser("validate", help="Ejecuta ERC y DRC sobre un proyecto KiCad")
    val_p.add_argument("project_dir", type=Path, help="Carpeta que contiene el proyecto .kicad_pro")

    exp_p = sub.add_parser("export", help="Exporta Gerbers, Drill, BOM, CPL y genera el ZIP para PCBWay")
    exp_p.add_argument("project_dir", type=Path, help="Carpeta que contiene el proyecto .kicad_pro")
    exp_p.add_argument("--rev", default="rev01", help="Etiqueta de revisión de salida (default: rev01)")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    coordinator = KiCadPCBWayCoordinator()

    if args.command == "check-env":
        info = coordinator.check_environment()
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0

    if args.command == "validate":
        proj = coordinator.discover_project(args.project_dir)
        out_dir = coordinator.config.outputs_dir / proj.name / "reports"
        results = {}
        if proj.schematic_file:
            ok, path = coordinator.validator.run_erc(proj.schematic_file, out_dir / "erc.json")
            results["erc"] = {"ok": ok, "report": str(path)}
        if proj.pcb_file:
            ok, path = coordinator.validator.run_drc(proj.pcb_file, out_dir / "drc.json")
            results["drc"] = {"ok": ok, "report": str(path)}
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0

    if args.command == "export":
        proj = coordinator.discover_project(args.project_dir)
        out_dir = coordinator.config.outputs_dir / proj.name / args.rev
        gerber_dir = out_dir / "gerbers"
        artifacts: dict[str, str] = {}

        if proj.pcb_file:
            g_res = coordinator.exporter.export_gerbers(proj.pcb_file, gerber_dir)
            d_res = coordinator.exporter.export_drill(proj.pcb_file, gerber_dir)
            if not (g_res.ok and d_res.ok):
                print(json.dumps({"gerbers": g_res.stderr, "drill": d_res.stderr}, indent=2), file=sys.stderr)
                return 1
            zip_path = coordinator.packager.build_gerber_zip(gerber_dir, out_dir / "gerbers.zip")
            artifacts["gerbers_zip"] = str(zip_path)

            raw_cpl = out_dir / "_raw_cpl.csv"
            cpl_path = out_dir / "CPL_PCBWay.csv"
            c_res = coordinator.exporter.export_cpl(proj.pcb_file, raw_cpl)
            if c_res.ok and raw_cpl.exists():
                coordinator.packager.normalize_cpl_csv(raw_cpl, cpl_path)
                raw_cpl.unlink(missing_ok=True)
                artifacts["cpl_csv"] = str(cpl_path)

        if proj.schematic_file:
            raw_bom = out_dir / "_raw_bom.csv"
            bom_path = out_dir / "BOM_PCBWay.csv"
            b_res = coordinator.exporter.export_bom(proj.schematic_file, raw_bom)
            if b_res.ok and raw_bom.exists():
                coordinator.packager.normalize_bom_csv(raw_bom, bom_path)
                raw_bom.unlink(missing_ok=True)
                artifacts["bom_csv"] = str(bom_path)

        meta: dict[str, object] = {"revision": args.rev}
        if "bom_csv" in artifacts and "cpl_csv" in artifacts:
            meta["bom_cpl_crosscheck"] = coordinator.packager.cross_check_bom_cpl(
                Path(artifacts["bom_csv"]), Path(artifacts["cpl_csv"])
            )

        manifest = coordinator.packager.write_manifest(out_dir, proj.name, artifacts, meta)
        artifacts["manifest"] = str(manifest)
        print(json.dumps(artifacts, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
