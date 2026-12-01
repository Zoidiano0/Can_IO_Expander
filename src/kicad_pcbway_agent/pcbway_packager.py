"""Empaquetado final para subida directa a PCBWay (gerbers.zip, BOM_PCBWay.csv, CPL_PCBWay.csv)."""

from __future__ import annotations

import csv
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class PCBWayPackager:
    """Construye gerbers.zip, normaliza BOM/CPL a columnas PCBWay y valida cruce BOM <-> CPL."""

    def build_gerber_zip(self, gerber_dir: Path, zip_path: Path) -> Path:
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_path in sorted(gerber_dir.rglob("*")):
                if file_path.is_file():
                    zf.write(file_path, arcname=file_path.relative_to(gerber_dir))
        return zip_path

    def normalize_bom_csv(self, raw_bom_csv: Path, output_csv: Path) -> Path:
        """Agrega columna 'Item #' y filtra filas DNP para generar BOM_PCBWay.csv."""
        rows: list[dict[str, str]] = []
        with raw_bom_csv.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                if (row.get("DNP") or "").strip().lower() in ("dnp", "true", "1", "yes"):
                    continue
                rows.append(
                    {
                        "Item #": str(idx),
                        "Designator": row.get("Designator", "").strip(),
                        "Qty": row.get("Qty", "").strip(),
                        "Manufacturer": row.get("Manufacturer", "").strip(),
                        "Mfg Part #": row.get("Mfg Part #", "").strip(),
                        "Description / Value": row.get("Description / Value", "").strip(),
                        "Package / Footprint": row.get("Package / Footprint", "").strip(),
                        "Type (SMD/THT)": row.get("Type (SMD/THT)", "SMD").strip() or "SMD",
                    }
                )

        fieldnames = [
            "Item #",
            "Designator",
            "Qty",
            "Manufacturer",
            "Mfg Part #",
            "Description / Value",
            "Package / Footprint",
            "Type (SMD/THT)",
        ]
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        with output_csv.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return output_csv

    def normalize_cpl_csv(self, raw_cpl_csv: Path, output_csv: Path) -> Path:
        """Normaliza columnas del archivo POS de KiCad al estándar CPL_PCBWay.csv."""
        rows: list[dict[str, str]] = []
        with raw_cpl_csv.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                side = (row.get("Side") or row.get("Layer") or "top").strip().lower()
                layer = "Top" if side in ("top", "f.cu", "front") else "Bottom"
                rows.append(
                    {
                        "Designator": (row.get("Ref") or row.get("Designator") or "").strip(),
                        "Mid X": (row.get("PosX") or row.get("Mid X") or "").strip(),
                        "Mid Y": (row.get("PosY") or row.get("Mid Y") or "").strip(),
                        "Layer": layer,
                        "Rotation": (row.get("Rot") or row.get("Rotation") or "0").strip(),
                    }
                )

        fieldnames = ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        with output_csv.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return output_csv

    @staticmethod
    def _expand_designators(raw: str) -> list[str]:
        import re

        out: list[str] = []
        for token in raw.split(","):
            tok = token.strip()
            if not tok:
                continue
            m = re.fullmatch(r"([A-Za-z_]+?)(\d+)-\1(\d+)", tok)
            if m:
                prefix, start, end = m.group(1), int(m.group(2)), int(m.group(3))
                out.extend(f"{prefix}{n}" for n in range(start, end + 1))
            else:
                out.append(tok)
        return out

    def cross_check_bom_cpl(self, bom_csv: Path, cpl_csv: Path) -> dict[str, Any]:
        """Verifica que todos los designadores SMD del BOM existan en CPL y tengan MPN."""
        bom_smd_refs: set[str] = set()
        missing_mpn: list[str] = []
        with bom_csv.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                refs = self._expand_designators(row.get("Designator", ""))
                if not row.get("Mfg Part #", "").strip():
                    missing_mpn.extend(refs)
                if row.get("Type (SMD/THT)", "SMD").strip().upper() == "SMD":
                    bom_smd_refs.update(refs)

        cpl_refs: set[str] = set()
        with cpl_csv.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                ref = row.get("Designator", "").strip()
                if ref:
                    cpl_refs.add(ref)

        missing_in_cpl = sorted(bom_smd_refs - cpl_refs)
        return {
            "ok": not missing_mpn and not missing_in_cpl,
            "smd_bom_count": len(bom_smd_refs),
            "cpl_count": len(cpl_refs),
            "missing_mpn": sorted(set(missing_mpn)),
            "missing_in_cpl": missing_in_cpl,
        }

    def write_manifest(
        self,
        output_dir: Path,
        project_name: str,
        artifacts: dict[str, str],
        metadata: dict[str, Any] | None = None,
    ) -> Path:
        manifest_path = output_dir / "pcbway_manifest.json"
        payload = {
            "project": project_name,
            "vendor": "PCBWay",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "artifacts": artifacts,
            "metadata": metadata or {},
        }
        manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return manifest_path
