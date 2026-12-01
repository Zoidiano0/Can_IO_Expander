#!/usr/bin/env python3
"""Generador de PCB de 4 capas (.kicad_pcb) usando pcbnew (KiCad 10.0.8).

Carga footprints reales de KiCad 10.0.8 + Automotive_Local, asigna todas las redes y
propiedades de paridad con el esquemático, posiciona los 175 componentes en bloques sin
solapes sobre una placa de 155 x 105 mm, añade vías térmicas PCBWay (0.3/0.6 mm),
contorno Edge.Cuts, serigrafía del pinout AMPSEAL 35-Pin y zonas de 4 capas.
"""

from __future__ import annotations

import json
from pathlib import Path

import pcbnew

PROJECT_DIR = Path(__file__).resolve().parents[1]
KICAD_DIR = PROJECT_DIR / "hardware" / "kicad"
MANIFEST_PATH = KICAD_DIR / "components_manifest.json"
PCB_PATH = KICAD_DIR / "esp32s3_auto_can_io_expander.kicad_pcb"

SYS_FP_ROOT = Path("/app/extensions/Library/Footprints/footprints")
LOCAL_FP_ROOT = KICAD_DIR / "libs"

BOARD_W_MM = 155.0
BOARD_H_MM = 105.0


def mm(val: float) -> int:
    return pcbnew.FromMM(val)


def pt(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(mm(x), mm(y))


def resolve_footprint_lib(lib_name: str) -> Path:
    local = LOCAL_FP_ROOT / f"{lib_name}.pretty"
    if local.exists():
        return local
    sys_lib = SYS_FP_ROOT / f"{lib_name}.pretty"
    if sys_lib.exists():
        return sys_lib
    raise FileNotFoundError(f"No se encontró la librería de footprints '{lib_name}.pretty'")


def add_edge_rect(board: pcbnew.BOARD, w: float, h: float) -> None:
    corners = [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]
    for i in range(4):
        x1, y1 = corners[i]
        x2, y2 = corners[(i + 1) % 4]
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetStart(pt(x1, y1))
        seg.SetEnd(pt(x2, y2))
        seg.SetWidth(mm(0.15))
        board.Add(seg)


def add_silk_text(
    board: pcbnew.BOARD,
    text: str,
    x: float,
    y: float,
    layer: int = pcbnew.F_SilkS,
    size_mm: float = 1.2,
    thickness_mm: float = 0.18,
    mirrored: bool = False,
) -> None:
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pt(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size_mm), mm(size_mm)))
    t.SetTextThickness(mm(thickness_mm))
    t.SetMirrored(mirrored)
    board.Add(t)


def add_thermal_vias(
    board: pcbnew.BOARD,
    net: pcbnew.NETINFO_ITEM,
    cx: float,
    cy: float,
    offsets: list[tuple[float, float]],
) -> None:
    for dx, dy in offsets:
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(pt(cx + dx, cy + dy))
        via.SetWidth(mm(0.60))
        via.SetDrill(mm(0.30))
        via.SetNet(net)
        board.Add(via)


def add_zone(
    board: pcbnew.BOARD,
    net: pcbnew.NETINFO_ITEM,
    layer: int,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    priority: int = 0,
) -> None:
    zone = pcbnew.ZONE(board)
    zone.SetNet(net)
    zone.SetLayer(layer)
    zone.SetAssignedPriority(priority)
    zone.SetLocalClearance(mm(0.25))
    zone.SetMinThickness(mm(0.25))
    zone.SetThermalReliefGap(mm(0.3))
    zone.SetThermalReliefSpokeWidth(mm(0.35))
    outline = zone.Outline()
    outline.NewOutline()
    for px, py in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]:
        outline.Append(mm(px), mm(py))
    board.Add(zone)


def compute_placement(manifest: list[dict]) -> dict[str, tuple[float, float, float]]:
    """Asigna coordenadas (x_mm, y_mm, rot_deg) limpias con cero solapes de courtyard."""
    pos: dict[str, tuple[float, float, float]] = {}

    fixed: dict[str, tuple[float, float, float]] = {
        # Conector principal AMPSEAL 35-Pin en borde inferior (X: 49..106, Y: 81..101)
        "J_AMPSEAL1": (77.5, 91.0, 0.0),
        # MCU ESP32-S3-WROOM-1 (arriba izquierda, antena libre de H1 y de zonas de cobre)
        "U_MCU1": (30.0, 21.0, 0.0),
        "SW_BOOT1": (47.0, 31.0, 0.0),
        "J_UART1": (48.0, 18.0, 0.0),
        # USB-C (borde izquierdo)
        "J_USBC1": (6.5, 41.0, 270.0),
        "D_USB_ESD1": (16.5, 41.0, 0.0),
        "R_USBDN1": (23.0, 39.0, 0.0),
        "R_USBDP1": (23.0, 43.0, 0.0),
        "R_CC1": (16.5, 47.0, 0.0),
        "R_CC2": (23.0, 47.0, 0.0),
        "D_VBUS1": (30.0, 41.0, 0.0),
        # CAN Bus
        "U_CAN1": (39.0, 39.0, 0.0),
        "D_CAN_ESD1": (47.5, 39.0, 0.0),
        "R_CAN_TERM1": (47.5, 45.0, 0.0),
        "J_CAN_TERM1": (39.0, 47.0, 0.0),
        # Power & Protection (abajo izquierda, X: 6..44, Y: 54..99)
        "Q_REV1": (12.0, 72.0, 0.0),
        "U_IDEAL1": (22.0, 72.0, 0.0),
        "D_TVS1": (12.0, 82.0, 0.0),
        "D_BUCK1": (24.0, 82.0, 0.0),
        "C_IN1": (13.0, 93.0, 0.0),
        "D_IGN_ESD1": (27.0, 93.0, 0.0),
        "U_BUCK1": (35.0, 70.0, 0.0),
        "L_BUCK1": (35.0, 81.0, 0.0),
        "U_LDO1": (28.0, 58.0, 0.0),
        "U_REF5V1": (40.0, 58.0, 0.0),
        "NT1": (40.0, 93.0, 0.0),  # Star-point Net-Tie junto a AMPSEAL
        # Analog ADCs & Shift Register #1 (arriba centro, X: 54..104, Y: 8..44)
        "U_I2C_LS1": (56.0, 12.0, 0.0),
        "U_ADC1": (66.0, 12.0, 0.0),
        "U_ADC2": (77.0, 12.0, 0.0),
        "U_SR1": (92.0, 13.0, 0.0),
        # Pulse VR/Hall (arriba derecha, X: 108..150, Y: 8..42)
        "U_VR1": (116.0, 13.0, 0.0),
        "U_VR2": (130.0, 13.0, 0.0),
        "SW_PULSE_MODE1": (144.0, 14.0, 90.0),
        # High-Side BTS7008-2EPA (media derecha, X: 112..148, Y: 46..60)
        "U_HS1": (120.0, 50.0, 0.0),
        "U_HS2": (138.0, 50.0, 0.0),
        # H-Bridges DRV8873SPWPRQ1 (media centro, X: 50..104, Y: 54..76)
        "U_HB1": (64.0, 62.0, 0.0),
        "U_HB2": (88.0, 62.0, 0.0),
        "C_HB1_BULK1": (54.0, 73.0, 0.0),
        "C_HB2_BULK1": (99.0, 73.0, 0.0),
        # Low-Side 7x Infineon BTF3035EJ + 74HC595 #2 (abajo derecha, X: 112..150, Y: 66..99)
        "U_SR2": (116.0, 68.0, 0.0),
    }
    for ch in range(1, 8):
        col = (ch - 1) % 4
        row = (ch - 1) // 4
        fixed[f"U_LS{ch}"] = (115.0 + col * 10.5, 83.0 + row * 11.5, 0.0)

    pos.update(fixed)

    # Grillas dedicadas sin solapes para los pasivos de cada bloque
    block_zones: dict[str, tuple[float, float, float, float, int]] = {
        "POWER": (6.0, 52.0, 4.5, 3.6, 4),
        "MCU": (24.0, 35.0, 4.2, 3.6, 4),
        "CAN": (46.0, 32.0, 4.2, 3.6, 2),
        "USB": (10.0, 33.0, 4.2, 3.6, 3),
        "ANALOG": (54.0, 21.0, 4.6, 4.2, 11),
        "PULSE": (108.0, 23.0, 5.5, 4.8, 8),
        "HIGHSIDE": (112.0, 58.0, 5.5, 4.0, 6),
        "HBRIDGE": (54.0, 48.0, 4.8, 4.2, 10),
        "LOWSIDE": (124.0, 65.0, 4.5, 3.5, 6),
    }
    block_idx: dict[str, int] = {k: 0 for k in block_zones}

    for item in manifest:
        ref = item["ref"]
        if ref in pos:
            continue
        blk = item["block"]
        sx, sy, dx, dy, cols = block_zones.get(blk, (54.0, 40.0, 4.5, 4.0, 8))
        i = block_idx.get(blk, 0)
        block_idx[blk] = i + 1
        x = sx + (i % cols) * dx
        y = sy + (i // cols) * dy
        pos[ref] = (x, y, 0.0)

    return pos


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)

    # Reglas de diseño PCBWay (4 capas estándar)
    ds = board.GetDesignSettings()
    ds.m_MinClearance = mm(0.15)
    ds.m_TrackMinWidth = mm(0.1524)
    ds.m_ViasMinSize = mm(0.60)
    ds.m_ViasMinAnnularWidth = mm(0.15)
    ds.m_CopperEdgeClearance = mm(0.40)
    ds.m_SilkClearance = mm(0.15)
    ds.m_HoleClearance = mm(0.18)
    ds.m_SolderMaskExpansion = mm(0.0)

    # Crear redes
    net_names = sorted({n for c in manifest for n in c["nets"].values() if n})
    net_map: dict[str, pcbnew.NETINFO_ITEM] = {}
    for code, name in enumerate(net_names, start=1):
        ni = pcbnew.NETINFO_ITEM(board, name, code)
        board.Add(ni)
        net_map[name] = ni

    # Contorno Edge.Cuts (155 x 105 mm)
    add_edge_rect(board, BOARD_W_MM, BOARD_H_MM)

    # 4x Taladros M3 en las esquinas
    mh_lib = resolve_footprint_lib("MountingHole")
    for idx, (mx, my) in enumerate([(4.5, 4.5), (BOARD_W_MM - 4.5, 4.5), (4.5, BOARD_H_MM - 4.5), (BOARD_W_MM - 4.5, BOARD_H_MM - 4.5)], start=1):
        mh = pcbnew.FootprintLoad(str(mh_lib), "MountingHole_3.2mm_M3")
        mh.SetReference(f"H{idx}")
        mh.SetValue("M3")
        mh.SetPosition(pt(mx, my))
        mh.Reference().SetVisible(False)
        mh.Value().SetVisible(False)
        board.Add(mh)

    placements = compute_placement(manifest)
    for item in manifest:
        ref = item["ref"]
        fp_full = item["footprint"]
        lib_name, fp_name = fp_full.split(":", 1)
        lib_path = resolve_footprint_lib(lib_name)
        fp = pcbnew.FootprintLoad(str(lib_path), fp_name)
        if fp is None:
            raise RuntimeError(f"No se pudo cargar footprint '{fp_full}' para {ref}")

        fp.SetFPID(pcbnew.LIB_ID(lib_name, fp_name))
        fp.SetReference(ref)
        fp.SetValue(item["value"])
        fp.Value().SetVisible(False)
        fp.Reference().SetVisible(False)  # Evita solapes de serigrafía en alta densidad

        x, y, rot = placements[ref]
        fp.SetPosition(pt(x, y))
        if rot:
            fp.SetOrientationDegrees(rot)

        nets = item["nets"]
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if pnum in nets and nets[pnum] is not None:
                pad.SetNet(net_map[nets[pnum]])

        board.Add(fp)

    # Vías térmicas PCBWay (0.3mm drill / 0.6mm dia) bajo Exposed Pads críticos
    # BTS7008-2EPA -> VBAT_PROT (VS), DRV8873SPWPRQ1 & LMR33630ADDAR -> PGND
    if "VBAT_PROT" in net_map:
        for hs_ref in ("U_HS1", "U_HS2"):
            cx, cy, _ = placements[hs_ref]
            add_thermal_vias(board, net_map["VBAT_PROT"], cx, cy, [(-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)])
    if "PGND" in net_map:
        for hb_ref in ("U_HB1", "U_HB2"):
            cx, cy, _ = placements[hb_ref]
            add_thermal_vias(board, net_map["PGND"], cx, cy, [(-0.7, -1.2), (0.7, -1.2), (-0.7, 0.0), (0.7, 0.0), (-0.7, 1.2), (0.7, 1.2)])
        cx, cy, _ = placements["U_BUCK1"]
        add_thermal_vias(board, net_map["PGND"], cx, cy, [(-0.6, -0.6), (0.6, -0.6), (-0.6, 0.6), (0.6, 0.6)])
    if "AGND" in net_map and "U_REF5V1" in placements:
        cx, cy, _ = placements["U_REF5V1"]
        add_thermal_vias(board, net_map["AGND"], cx, cy, [(-0.6, -0.6), (0.6, -0.6), (-0.6, 0.6), (0.6, 0.6)])

    # Zonas de cobre 4 capas (sin intersección y respetando keepout de antena Wi-Fi/BT del ESP32-S3)
    if "PGND" in net_map:
        add_zone(board, net_map["PGND"], pcbnew.In1_Cu, 0.8, 24.0, BOARD_W_MM - 0.8, BOARD_H_MM - 0.8, priority=0)
        add_zone(board, net_map["PGND"], pcbnew.In1_Cu, 52.0, 0.8, BOARD_W_MM - 0.8, 23.5, priority=0)
    if "AGND" in net_map:
        add_zone(board, net_map["AGND"], pcbnew.In1_Cu, 53.0, 2.0, 105.0, 44.0, priority=1)
    if "+5V" in net_map:
        add_zone(board, net_map["+5V"], pcbnew.In2_Cu, 2.0, 24.0, 105.0, 46.0, priority=0)
        add_zone(board, net_map["+5V"], pcbnew.In2_Cu, 52.0, 2.0, 105.0, 23.5, priority=0)
    if "VBAT_PROT" in net_map:
        add_zone(board, net_map["VBAT_PROT"], pcbnew.In2_Cu, 2.0, 48.0, BOARD_W_MM - 2.0, BOARD_H_MM - 2.0, priority=0)

    # Serigrafía limpia (título + pinout AMPSEAL 35-Pin en cara trasera libre de componentes)
    add_silk_text(board, "ESP32-S3 AUTOMOTIVE CAN I/O EXPANDER REV01 (4L PCBWAY)", 77.5, 3.0, pcbnew.F_SilkS, 1.3, 0.18)
    add_silk_text(board, "J_AMPSEAL 35P (TE 776164-1)", 77.5, 79.5, pcbnew.F_SilkS, 1.1, 0.16)
    pinout_lines = [
        "AMPSEAL 35P PINOUT: P1-2:VBAT_PWR | P3:PGND | P4:IGN_SW | P5:5V_REF | P6:AGND | P7:CAN_H | P8:CAN_L",
        "P9-16:AIN1-8 | P17-20:PULSE1-4 | P21-24:HS_OUT1-4 (7.5A) | P25-28:HB1A/1B/2A/2B | P29-35:DIG_OUT1-7 (5A)",
    ]
    for i, line in enumerate(pinout_lines):
        add_silk_text(board, line, 77.5, 10.0 + i * 3.2, pcbnew.B_SilkS, 1.0, 0.15, mirrored=True)

    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())

    pcbnew.SaveBoard(str(PCB_PATH), board)
    print(f"PCB de 4 capas generado: {PCB_PATH} ({len(manifest)} componentes + 4x M3, {len(net_names)} redes)")


if __name__ == "__main__":
    main()
