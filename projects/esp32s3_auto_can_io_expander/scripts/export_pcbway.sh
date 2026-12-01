#!/usr/bin/env bash
set -euo pipefail

AGENT_ROOT="/home/zoid/Dev/kicad-pcbway-agent"
PROJ_DIR="${AGENT_ROOT}/projects/esp32s3_auto_can_io_expander"
KICAD_DIR="${PROJ_DIR}/hardware/kicad"
OUT_DIR="${PROJ_DIR}/manufacturing_pcbway"
REV="${1:-rev01}"

echo "=== 1. Validando ERC y DRC (KiCad CLI) ==="
PYTHONPATH="${AGENT_ROOT}/src" python3 -m kicad_pcbway_agent.cli validate "${KICAD_DIR}"

echo "=== 2. Exportando Gerbers (4 capas + Paste + Mask + Silk + Edge.Cuts), Drill, BOM y CPL ==="
PYTHONPATH="${AGENT_ROOT}/src" python3 -m kicad_pcbway_agent.cli export "${KICAD_DIR}" --rev "${REV}"

echo "=== 3. Copiando paquete final a manufacturing_pcbway/ ==="
REV_DIR="${AGENT_ROOT}/outputs/esp32s3_auto_can_io_expander/${REV}"
mkdir -p "${OUT_DIR}"
cp -f "${REV_DIR}/gerbers.zip" "${OUT_DIR}/gerbers.zip"
cp -f "${REV_DIR}/BOM_PCBWay.csv" "${OUT_DIR}/BOM_PCBWay.csv"
cp -f "${REV_DIR}/CPL_PCBWay.csv" "${OUT_DIR}/CPL_PCBWay.csv"
cp -f "${REV_DIR}/pcbway_manifest.json" "${OUT_DIR}/pcbway_manifest.json"

echo "=== Paquete PCBWay listo en ${OUT_DIR} ==="
ls -lh "${OUT_DIR}"
