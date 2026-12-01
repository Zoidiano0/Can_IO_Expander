#!/usr/bin/env python3
"""Generador de esquemático KiCad (.kicad_sch) para ESP32-S3 Automotive CAN I/O Expander.

Genera un esquemático KiCad 8/9/10 completo, con símbolos embebidos, propiedades
de BOM PCBA (Manufacturer, MPN, Footprint, MountType, DNP) y 0 errores de ERC.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_DIR = Path(__file__).resolve().parents[1]
KICAD_DIR = PROJECT_DIR / "hardware" / "kicad"
SCH_PATH = KICAD_DIR / "esp32s3_auto_can_io_expander.kicad_sch"
MANIFEST_PATH = KICAD_DIR / "components_manifest.json"

ROOT_UUID = "a1000000-0000-4000-8000-000000000001"
NS_UUID = uuid.UUID("6bfff86a-7456-4399-8284-6e62ea00ae01")


def det_uuid(key: str) -> str:
    return str(uuid.uuid5(NS_UUID, key))


def esc(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"')


@dataclass
class PinDef:
    number: str
    name: str
    side: str = "left"  # left | right
    etype: str = "passive"  # passive, input, output, bidirectional, power_in, power_out, open_collector


@dataclass
class SymDef:
    lib_id: str
    ref_prefix: str
    pins: list[PinDef]
    is_power: bool = False

    def layout(self) -> tuple[float, float, dict[str, tuple[float, float, int]]]:
        """Calcula ancho, alto y coordenadas locales (x, y, angle) de cada pin sobre grilla 2.54mm."""
        left_pins = [p for p in self.pins if p.side == "left"]
        right_pins = [p for p in self.pins if p.side == "right"]
        rows = max(len(left_pins), len(right_pins), 1)
        pitch = 2.54
        body_h = max((rows + 1) * pitch, 5.08)
        half_h = round((body_h / 2.0) / pitch) * pitch
        half_w = 10.16 if len(self.pins) > 6 else 5.08
        pin_len = 2.54

        coords: dict[str, tuple[float, float, int]] = {}
        for idx, p in enumerate(left_pins):
            y = round((half_h - (idx + 1) * pitch) / pitch) * pitch
            coords[p.number] = (-(half_w + pin_len), y, 0)
        for idx, p in enumerate(right_pins):
            y = round((half_h - (idx + 1) * pitch) / pitch) * pitch
            coords[p.number] = (half_w + pin_len, y, 180)
        return half_w, half_h, coords

    def to_sexpr(self) -> str:
        half_w, half_h, coords = self.layout()
        pin_len = 2.54
        lines = [f'    (symbol "{esc(self.lib_id)}"']
        if self.is_power:
            lines.append("      (power)")
        lines.extend(
            [
                "      (pin_names (offset 1.016))",
                "      (exclude_from_sim no)",
                "      (in_bom yes)",
                "      (on_board yes)",
                f'      (property "Reference" "{esc(self.ref_prefix)}" (at 0 {half_h + 2.54:.2f} 0) (effects (font (size 1.27 1.27))))',
                f'      (property "Value" "{esc(self.lib_id.split(":")[-1])}" (at 0 {-(half_h + 2.54):.2f} 0) (effects (font (size 1.27 1.27))))',
                '      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
                '      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
                f'      (symbol "{esc(self.lib_id.split(":")[-1])}_0_1"',
                f"        (rectangle (start {-half_w:.2f} {half_h:.2f}) (end {half_w:.2f} {-half_h:.2f})",
                "          (stroke (width 0.254) (type default)) (fill (type background)))",
                "      )",
                f'      (symbol "{esc(self.lib_id.split(":")[-1])}_1_1"',
            ]
        )
        for p in self.pins:
            px, py, ang = coords[p.number]
            lines.append(
                f'        (pin {p.etype} line (at {px:.2f} {py:.2f} {ang}) (length {pin_len:.2f}) '
                f'(name "{esc(p.name)}" (effects (font (size 1.0 1.0)))) '
                f'(number "{esc(p.number)}" (effects (font (size 1.0 1.0)))))'
            )
        lines.append("      )")
        lines.append("    )")
        return "\n".join(lines)


@dataclass
class ComponentInstance:
    ref: str
    lib_id: str
    value: str
    footprint: str
    manufacturer: str
    mpn: str
    block: str
    x: float
    y: float
    nets: dict[str, str | None]  # pin_number -> net_name (None => no_connect)
    mount_type: str = "SMD"
    dnp: bool = False
    description: str = ""
    in_bom: bool = True
    on_board: bool = True


class SchematicBuilder:
    def __init__(self) -> None:
        self.sym_defs: dict[str, SymDef] = {}
        self.components: list[ComponentInstance] = []
        self.texts: list[tuple[float, float, str]] = []
        self._register_core_symbols()

    def register(self, sym: SymDef) -> None:
        self.sym_defs[sym.lib_id] = sym

    def add_section_title(self, x: float, y: float, title: str) -> None:
        self.texts.append((x, y, title))

    def add_component(self, comp: ComponentInstance) -> None:
        if not comp.ref[-1].isdigit():
            comp.ref = f"{comp.ref}1"
        if comp.lib_id not in self.sym_defs:
            raise KeyError(f"Símbolo no registrado: {comp.lib_id}")
        sym = self.sym_defs[comp.lib_id]
        expected = {p.number for p in sym.pins}
        provided = set(comp.nets.keys())
        missing = expected - provided
        extra = provided - expected
        if missing or extra:
            raise ValueError(
                f"Error de pines en {comp.ref} ({comp.lib_id}): faltan={sorted(missing)}, sobran={sorted(extra)}"
            )
        self.components.append(comp)

    def _register_core_symbols(self) -> None:
        # Símbolos genéricos de 2 y 3 pines
        self.register(SymDef("Auto:R", "R", [PinDef("1", "1", "left"), PinDef("2", "2", "right")]))
        self.register(SymDef("Auto:C", "C", [PinDef("1", "1", "left"), PinDef("2", "2", "right")]))
        self.register(SymDef("Auto:CP", "C", [PinDef("1", "+", "left"), PinDef("2", "-", "right")]))
        self.register(SymDef("Auto:L", "L", [PinDef("1", "1", "left"), PinDef("2", "2", "right")]))
        self.register(SymDef("Auto:D", "D", [PinDef("1", "K", "left"), PinDef("2", "A", "right")]))
        self.register(SymDef("Auto:TVS_Bi", "D", [PinDef("1", "A1", "left"), PinDef("2", "A2", "right")]))
        self.register(SymDef("Auto:Fuse", "F", [PinDef("1", "1", "left"), PinDef("2", "2", "right")]))
        self.register(SymDef("Auto:NetTie_2", "NT", [PinDef("1", "1", "left"), PinDef("2", "2", "right")]))
        self.register(SymDef("Auto:SW_Push", "SW", [PinDef("1", "1", "left"), PinDef("2", "2", "right")]))
        self.register(SymDef("Auto:Jumper_2", "J", [PinDef("1", "1", "left"), PinDef("2", "2", "right")]))
        self.register(
            SymDef(
                "Auto:Conn_01x04",
                "J",
                [PinDef(str(i), f"P{i}", "left") for i in range(1, 5)],
            )
        )
        self.register(
            SymDef(
                "Auto:BAT54S",
                "D",
                [
                    PinDef("1", "A1", "left"),
                    PinDef("2", "K2", "left"),
                    PinDef("3", "MID", "right"),
                ],
            )
        )
        self.register(
            SymDef(
                "Auto:PMOS_SOT23",
                "Q",
                [
                    PinDef("1", "G", "left"),
                    PinDef("2", "S", "right"),
                    PinDef("3", "D", "right"),
                ],
            )
        )
        self.register(
            SymDef(
                "Auto:CMC_CAN",
                "L",
                [
                    PinDef("1", "L1_A", "left"),
                    PinDef("2", "L2_A", "left"),
                    PinDef("3", "L2_B", "right"),
                    PinDef("4", "L1_B", "right"),
                ],
            )
        )
        self.register(
            SymDef(
                "Auto:PESD1CAN",
                "D",
                [
                    PinDef("1", "CAN_H", "left"),
                    PinDef("2", "CAN_L", "left"),
                    PinDef("3", "GND", "right"),
                ],
            )
        )
        self.register(
            SymDef(
                "Auto:SW_DIP_x04",
                "SW",
                [PinDef(str(i), f"A{i}", "left") for i in range(1, 5)]
                + [PinDef(str(9 - i), f"B{i}", "right") for i in range(1, 5)],
            )
        )

        # LM74700QDBVRQ1 (SOT-23-6 Ideal Diode Controller)
        self.register(
            SymDef(
                "Auto:LM74700QDBVRQ1",
                "U",
                [
                    PinDef("1", "CATHODE", "right"),
                    PinDef("2", "GND", "left"),
                    PinDef("3", "EN", "left"),
                    PinDef("4", "ANODE", "left"),
                    PinDef("5", "GATE", "right"),
                    PinDef("6", "VCAP", "right"),
                ],
            )
        )

        # SQJA60EP (TDSON-8-1 N-MOSFET)
        self.register(
            SymDef(
                "Auto:SQJA60EP",
                "Q",
                [
                    PinDef("1", "S1", "left"),
                    PinDef("2", "S2", "left"),
                    PinDef("3", "S3", "left"),
                    PinDef("4", "G", "left"),
                    PinDef("5", "D1", "right"),
                    PinDef("6", "D2", "right"),
                    PinDef("7", "D3", "right"),
                    PinDef("8", "D4", "right"),
                ],
            )
        )

        # TPS54360BQDDARQ1 (SOIC-8-1EP 60V 3.5A Automotive Buck 12V->5V)
        self.register(
            SymDef(
                "Auto:TPS54360BQDDARQ1",
                "U",
                [
                    PinDef("1", "BOOT", "right"),
                    PinDef("2", "VIN", "left"),
                    PinDef("3", "EN", "left"),
                    PinDef("4", "RT_CLK", "left"),
                    PinDef("5", "FB", "right"),
                    PinDef("6", "COMP", "right"),
                    PinDef("7", "GND", "left"),
                    PinDef("8", "SW", "right"),
                    PinDef("9", "EP_PGND", "left"),
                ],
            )
        )

        # NCV1117ST33T3G (SOT-223-3 AEC-Q100 LDO 5V->3.3V 1A)
        self.register(
            SymDef(
                "Auto:NCV1117ST33",
                "U",
                [
                    PinDef("1", "GND", "left"),
                    PinDef("2", "VOUT", "right"),
                    PinDef("3", "VIN", "left"),
                ],
            )
        )

        # TPS7B4253QDDARQ1 (SOIC-8-1EP 300mA Off-Board Sensor Tracking LDO 45V AEC-Q100)
        self.register(
            SymDef(
                "Auto:TPS7B4253QDDARQ1",
                "U",
                [
                    PinDef("1", "OUT", "right"),
                    PinDef("2", "NC2", "left"),
                    PinDef("3", "GND1", "left"),
                    PinDef("4", "FB", "right"),
                    PinDef("5", "ADJ_EN", "left"),
                    PinDef("6", "GND2", "left"),
                    PinDef("7", "NC7", "right"),
                    PinDef("8", "IN", "left"),
                    PinDef("9", "EP_GND", "left"),
                ],
            )
        )

        # ESP32-S3-WROOM-1-N16R8 (41 pins)
        esp_left = [
            PinDef("1", "GND", "left"),
            PinDef("2", "3V3", "left"),
            PinDef("3", "EN", "left"),
            PinDef("4", "GPIO4", "left"),
            PinDef("5", "GPIO5", "left"),
            PinDef("6", "GPIO6", "left"),
            PinDef("7", "GPIO7", "left"),
            PinDef("8", "GPIO15", "left"),
            PinDef("9", "GPIO16", "left"),
            PinDef("10", "GPIO17", "left"),
            PinDef("11", "GPIO18", "left"),
            PinDef("12", "GPIO8", "left"),
            PinDef("13", "GPIO19", "left"),
            PinDef("14", "GPIO20", "left"),
            PinDef("15", "GPIO3", "left"),
            PinDef("16", "GPIO46", "left"),
            PinDef("17", "GPIO9", "left"),
            PinDef("18", "GPIO10", "left"),
            PinDef("19", "GPIO11", "left"),
            PinDef("20", "GPIO12", "left"),
            PinDef("21", "GPIO13", "left"),
        ]
        esp_right = [
            PinDef("22", "GPIO14", "right"),
            PinDef("23", "GPIO21", "right"),
            PinDef("24", "GPIO47", "right"),
            PinDef("25", "GPIO48", "right"),
            PinDef("26", "GPIO45", "right"),
            PinDef("27", "GPIO0", "right"),
            PinDef("28", "GPIO35_PSRAM", "right"),
            PinDef("29", "GPIO36_PSRAM", "right"),
            PinDef("30", "GPIO37_PSRAM", "right"),
            PinDef("31", "GPIO38", "right"),
            PinDef("32", "GPIO39", "right"),
            PinDef("33", "GPIO40", "right"),
            PinDef("34", "GPIO41", "right"),
            PinDef("35", "GPIO42", "right"),
            PinDef("36", "RXD0_GPIO44", "right"),
            PinDef("37", "TXD0_GPIO43", "right"),
            PinDef("38", "GPIO2", "right"),
            PinDef("39", "GPIO1", "right"),
            PinDef("40", "GND2", "right"),
            PinDef("41", "EP_GND", "right"),
        ]
        self.register(SymDef("Auto:ESP32-S3-WROOM-1", "U", esp_left + esp_right))

        # TCAN1044AVDRQ1 (SOIC-8)
        self.register(
            SymDef(
                "Auto:TCAN1044AVDRQ1",
                "U",
                [
                    PinDef("1", "TXD", "left"),
                    PinDef("2", "GND", "left"),
                    PinDef("3", "VCC", "left"),
                    PinDef("4", "RXD", "left"),
                    PinDef("5", "VIO", "right"),
                    PinDef("6", "CANL", "right"),
                    PinDef("7", "CANH", "right"),
                    PinDef("8", "STB", "right"),
                ],
            )
        )

        # USB_C_Receptacle_USB2.0 (GCT USB4105 16-pin simplified pin numbers)
        self.register(
            SymDef(
                "Auto:USB_C_USB2",
                "J",
                [
                    PinDef("A1", "GND_A1", "left"),
                    PinDef("A4", "VBUS_A4", "left"),
                    PinDef("A5", "CC1", "left"),
                    PinDef("A6", "DP1", "left"),
                    PinDef("A7", "DN1", "left"),
                    PinDef("A8", "SBU1", "left"),
                    PinDef("A9", "VBUS_A9", "left"),
                    PinDef("A12", "GND_A12", "left"),
                    PinDef("B1", "GND_B1", "right"),
                    PinDef("B4", "VBUS_B4", "right"),
                    PinDef("B5", "CC2", "right"),
                    PinDef("B6", "DP2", "right"),
                    PinDef("B7", "DN2", "right"),
                    PinDef("B8", "SBU2", "right"),
                    PinDef("B9", "VBUS_B9", "right"),
                    PinDef("B12", "GND_B12", "right"),
                    PinDef("S1", "SHIELD", "right"),
                ],
            )
        )

        # USBLC6-2SC6 (SOT-23-6)
        self.register(
            SymDef(
                "Auto:USBLC6-2SC6",
                "D",
                [
                    PinDef("1", "IO1_A", "left"),
                    PinDef("2", "GND", "left"),
                    PinDef("3", "IO2_A", "left"),
                    PinDef("4", "IO2_B", "right"),
                    PinDef("5", "VBUS", "right"),
                    PinDef("6", "IO1_B", "right"),
                ],
            )
        )

        # ADS1115QDGSRQ1 (TSSOP-10)
        self.register(
            SymDef(
                "Auto:ADS1115QDGSRQ1",
                "U",
                [
                    PinDef("1", "ADDR", "left"),
                    PinDef("2", "ALRT", "left"),
                    PinDef("3", "GND", "left"),
                    PinDef("4", "AIN0", "left"),
                    PinDef("5", "AIN1", "left"),
                    PinDef("6", "AIN2", "right"),
                    PinDef("7", "AIN3", "right"),
                    PinDef("8", "VDD", "right"),
                    PinDef("9", "SDA", "right"),
                    PinDef("10", "SCL", "right"),
                ],
            )
        )

        # PCA9306DCUR (VSSOP-8)
        self.register(
            SymDef(
                "Auto:PCA9306DCUR",
                "U",
                [
                    PinDef("1", "GND", "left"),
                    PinDef("2", "VREF1", "left"),
                    PinDef("3", "SCL1", "left"),
                    PinDef("4", "SDA1", "left"),
                    PinDef("5", "SDA2", "right"),
                    PinDef("6", "SCL2", "right"),
                    PinDef("7", "VREF2", "right"),
                    PinDef("8", "EN", "right"),
                ],
            )
        )

        # 74HC595D (SOIC-16)
        self.register(
            SymDef(
                "Auto:74HC595D",
                "U",
                [
                    PinDef("1", "QB", "right"),
                    PinDef("2", "QC", "right"),
                    PinDef("3", "QD", "right"),
                    PinDef("4", "QE", "right"),
                    PinDef("5", "QF", "right"),
                    PinDef("6", "QG", "right"),
                    PinDef("7", "QH", "right"),
                    PinDef("8", "GND", "left"),
                    PinDef("9", "QH_PRIME", "right"),
                    PinDef("10", "SRCLR", "left"),
                    PinDef("11", "SRCLK", "left"),
                    PinDef("12", "RCLK", "left"),
                    PinDef("13", "OE", "left"),
                    PinDef("14", "SER", "left"),
                    PinDef("15", "QA", "right"),
                    PinDef("16", "VCC", "left"),
                ],
            )
        )

        # MAX9926UAEE/V+ (QSOP-16 — Exact Analog Devices Datasheet Pinout)
        self.register(
            SymDef(
                "Auto:MAX9926UAEE",
                "U",
                [
                    PinDef("1", "INT_THRS1", "left"),
                    PinDef("2", "EXT1", "left"),
                    PinDef("3", "BIAS1", "left"),
                    PinDef("4", "COUT1", "right"),
                    PinDef("5", "COUT2", "right"),
                    PinDef("6", "BIAS2", "left"),
                    PinDef("7", "EXT2", "left"),
                    PinDef("8", "INT_THRS2", "left"),
                    PinDef("9", "IN2P", "left"),
                    PinDef("10", "IN2N", "left"),
                    PinDef("11", "GND", "right"),
                    PinDef("12", "DIRN", "right"),
                    PinDef("13", "ZERO_EN", "right"),
                    PinDef("14", "VCC", "right"),
                    PinDef("15", "IN1N", "left"),
                    PinDef("16", "IN1P", "left"),
                ],
            )
        )

        # BTS7008-2EPA (PG-TSDSO-14-22: 14 pins + EP pin 15 = VS)
        self.register(
            SymDef(
                "Auto:BTS7008-2EPA",
                "U",
                [
                    PinDef("1", "GND", "left"),
                    PinDef("2", "IN0", "left"),
                    PinDef("3", "DEN", "left"),
                    PinDef("4", "IS", "left"),
                    PinDef("5", "DSEL", "left"),
                    PinDef("6", "IN1", "left"),
                    PinDef("7", "NC7", "left"),
                    PinDef("8", "OUT1_A", "right"),
                    PinDef("9", "OUT1_B", "right"),
                    PinDef("10", "OUT1_C", "right"),
                    PinDef("11", "NC11", "right"),
                    PinDef("12", "OUT0_A", "right"),
                    PinDef("13", "OUT0_B", "right"),
                    PinDef("14", "OUT0_C", "right"),
                    PinDef("15", "EP_VS", "right"),
                ],
            )
        )

        # DRV8873SPWPRQ1 (HTSSOP-24-1EP — Exact TI SPI Variant Datasheet Pinout)
        drv_left = [
            PinDef("1", "DVDD", "left"),
            PinDef("2", "nFAULT", "left"),
            PinDef("3", "SDO", "left"),
            PinDef("4", "SDI", "left"),
            PinDef("5", "SCLK", "left"),
            PinDef("6", "nSCS", "left"),
            PinDef("7", "IN1", "left"),
            PinDef("8", "IN2", "left"),
            PinDef("9", "DISABLE", "left"),
            PinDef("10", "IPROPI1", "left"),
            PinDef("11", "nSLEEP", "left"),
            PinDef("12", "IPROPI2", "left"),
            PinDef("25", "EP_PGND", "left"),
        ]
        drv_right = [
            PinDef("13", "VM1", "right"),
            PinDef("14", "OUT2_A", "right"),
            PinDef("15", "OUT2_B", "right"),
            PinDef("16", "SRC1", "right"),
            PinDef("17", "SRC2", "right"),
            PinDef("18", "OUT1_A", "right"),
            PinDef("19", "OUT1_B", "right"),
            PinDef("20", "VM2", "right"),
            PinDef("21", "VCP", "right"),
            PinDef("22", "CPH", "right"),
            PinDef("23", "CPL", "right"),
            PinDef("24", "GND", "right"),
        ]
        self.register(SymDef("Auto:DRV8873SPWPRQ1", "U", drv_left + drv_right))

        # BTF3035EJ (PG-TDSO-8-31 / SOIC-8-1EP HITFET+ 5A cont., 35mOhm, AEC-Q100)
        self.register(
            SymDef(
                "Auto:BTF3035EJ",
                "U",
                [
                    PinDef("1", "IN", "left"),
                    PinDef("2", "VDD", "left"),
                    PinDef("3", "STATUS", "left"),
                    PinDef("4", "SRP", "left"),
                    PinDef("5", "ENABLE", "right"),
                    PinDef("6", "GND1", "right"),
                    PinDef("7", "GND2", "right"),
                    PinDef("8", "GND3", "right"),
                    PinDef("9", "EP_OUT", "right"),
                ],
            )
        )

        # TE AMPSEAL 35-Pin (776164-1)
        self.register(
            SymDef(
                "Auto:TE_AMPSEAL_35",
                "J",
                [PinDef(str(i), f"P{i}", "left") for i in range(1, 19)]
                + [PinDef(str(i), f"P{i}", "right") for i in range(19, 36)],
            )
        )

    def render_sexpr(self) -> str:
        lines = [
            "(kicad_sch",
            "  (version 20231120)",
            '  (generator "kicad_pcbway_agent")',
            '  (generator_version "1.0")',
            f'  (uuid "{ROOT_UUID}")',
            '  (paper "A1")',
            "  (title_block",
            '    (title "ESP32-S3 Automotive CAN I/O Expander")',
            '    (date "2026-11-30")',
            '    (rev "rev01")',
            '    (company "PCBWay 4-Layer Automotive PCBA")',
            '    (comment 1 "Standards: ISO 7637-2, ISO 16750-2, AEC-Q100, ISO 10605")',
            '    (comment 2 "Stackup: 4L FR-4 1.6mm 1oz ENIG | Strict No-Substitution -Q1")',
            "  )",
            "  (lib_symbols",
        ]
        for sym in self.sym_defs.values():
            lines.append(sym.to_sexpr())
        lines.append("  )")

        # Títulos de bloques
        for idx, (tx, ty, title) in enumerate(self.texts):
            lines.append(
                f'  (text "{esc(title)}" (exclude_from_sim no) (at {tx:.2f} {ty:.2f} 0) '
                f'(effects (font (size 3.5 3.5) bold) (justify left)) (uuid "{det_uuid(f"txt_{idx}")}"))'
            )

        # Instancias, cables cortos, etiquetas globales y no_connects
        wires: list[str] = []
        labels: list[str] = []
        no_connects: list[str] = []

        for comp in self.components:
            comp.x = round(comp.x / 2.54) * 2.54
            comp.y = round(comp.y / 2.54) * 2.54
            sym = self.sym_defs[comp.lib_id]
            half_w, half_h, coords = sym.layout()
            comp_uuid = det_uuid(f"comp_{comp.ref}")
            dnp_str = "yes" if comp.dnp else "no"
            lines.extend(
                [
                    f'  (symbol (lib_id "{esc(comp.lib_id)}") (at {comp.x:.2f} {comp.y:.2f} 0) (unit 1)',
                    "    (exclude_from_sim no)",
                    f'    (in_bom {"yes" if comp.in_bom else "no"})',
                    f'    (on_board {"yes" if comp.on_board else "no"})',
                    f"    (dnp {dnp_str})",
                    f'    (uuid "{comp_uuid}")',
                    f'    (property "Reference" "{esc(comp.ref)}" (at {comp.x:.2f} {comp.y - half_h - 2.0:.2f} 0) (effects (font (size 1.27 1.27))))',
                    f'    (property "Value" "{esc(comp.value)}" (at {comp.x:.2f} {comp.y + half_h + 2.0:.2f} 0) (effects (font (size 1.27 1.27))))',
                    f'    (property "Footprint" "{esc(comp.footprint)}" (at {comp.x:.2f} {comp.y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
                    '    (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
                    f'    (property "Manufacturer" "{esc(comp.manufacturer)}" (at {comp.x:.2f} {comp.y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
                    f'    (property "MPN" "{esc(comp.mpn)}" (at {comp.x:.2f} {comp.y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
                    f'    (property "MountType" "{esc(comp.mount_type)}" (at {comp.x:.2f} {comp.y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
                    f'    (property "Description" "{esc(comp.description or comp.value)}" (at {comp.x:.2f} {comp.y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
                ]
            )
            for p in sym.pins:
                lines.append(f'    (pin "{esc(p.number)}" (uuid "{det_uuid(f"pin_{comp.ref}_{p.number}")}"))')
            lines.extend(
                [
                    "    (instances",
                    '      (project "esp32s3_auto_can_io_expander"',
                    f'        (path "/{ROOT_UUID}" (reference "{esc(comp.ref)}") (unit 1))',
                    "      )",
                    "    )",
                    "  )",
                ]
            )

            # Conectar cada pin en coordenadas de hoja (en KiCad sch, +Y es hacia abajo,
            # mientras que dentro de lib_symbols +Y es hacia arriba -> y_sheet = comp.y - py)
            for p in sym.pins:
                px, py, _ = coords[p.number]
                sx = comp.x + px
                sy = comp.y - py
                net = comp.nets[p.number]
                if net is None:
                    no_connects.append(
                        f'  (no_connect (at {sx:.2f} {sy:.2f}) (uuid "{det_uuid(f"nc_{comp.ref}_{p.number}")}"))'
                    )
                else:
                    dx = -5.08 if p.side == "left" else 5.08
                    ex = sx + dx
                    ang = 180 if p.side == "left" else 0
                    just = "right" if p.side == "left" else "left"
                    wires.append(
                        f"  (wire (pts (xy {sx:.2f} {sy:.2f}) (xy {ex:.2f} {sy:.2f})) "
                        f'(stroke (width 0) (type default)) (uuid "{det_uuid(f"w_{comp.ref}_{p.number}")}"))'
                    )
                    labels.append(
                        f'  (global_label "{esc(net)}" (shape bidirectional) (at {ex:.2f} {sy:.2f} {ang}) '
                        f'(effects (font (size 1.0 1.0)) (justify {just})) (uuid "{det_uuid(f"gl_{comp.ref}_{p.number}")}"))'
                    )

        lines.extend(wires)
        lines.extend(labels)
        lines.extend(no_connects)
        lines.append("  (sheet_instances")
        lines.append('    (path "/" (page "1"))')
        lines.append("  )")
        lines.append(")")
        return "\n".join(lines) + "\n"

    def write_symbol_library(self, sym_lib_path: Path, sym_table_path: Path) -> None:
        sym_lib_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "(kicad_symbol_lib",
            "  (version 20231120)",
            '  (generator "kicad_pcbway_agent")',
            '  (generator_version "1.0")',
        ]
        for sym in self.sym_defs.values():
            # En .kicad_sym el nombre del símbolo va sin prefijo de librería ("Auto:")
            short_name = sym.lib_id.split(":", 1)[-1]
            sexpr = sym.to_sexpr().replace(f'(symbol "{esc(sym.lib_id)}"', f'(symbol "{esc(short_name)}"', 1)
            lines.append(sexpr)
        lines.append(")")
        sym_lib_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        sym_table_path.write_text(
            '(sym_lib_table\n'
            '  (version 7)\n'
            '  (lib (name "Auto")(type "KiCad")(uri "${KIPRJMOD}/libs/Auto.kicad_sym")(options "")(descr "Local Automotive Symbols"))\n'
            ')\n',
            encoding="utf-8",
        )

    def write_manifest(self, path: Path) -> None:
        data: list[dict[str, Any]] = []
        for c in self.components:
            data.append(
                {
                    "ref": c.ref,
                    "value": c.value,
                    "footprint": c.footprint,
                    "manufacturer": c.manufacturer,
                    "mpn": c.mpn,
                    "mount_type": c.mount_type,
                    "block": c.block,
                    "dnp": c.dnp,
                    "nets": c.nets,
                }
            )
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def build_esp32s3_automotive_expander() -> SchematicBuilder:
    b = SchematicBuilder()

    # =========================================================================
    # BLOCK 1: POWER, IDEAL DIODE 20A, TVS LOAD DUMP, BUCK 5V, LDO 3.3V, 5V_REF, IGN_SW
    # =========================================================================
    b.add_section_title(20, 20, "1. POWER & AUTOMOTIVE PROTECTION (ISO 7637-2 / 20A IDEAL DIODE / BUCK 5V / LDO 3.3V / 5V_REF / IGN_SW)")

    # 20A Ideal Diode (LM74700QDBVRQ1 + SQJA60EP) + Load Dump TVS (SMBJ26CA)
    b.add_component(ComponentInstance(
        "U_IDEAL", "Auto:LM74700QDBVRQ1", "LM74700QDBVRQ1",
        "Package_TO_SOT_SMD:SOT-23-6", "Texas Instruments", "LM74700QDBVRQ1", "POWER",
        55, 50,
        {"1": "VBAT_PROT", "2": "PGND", "3": "VBAT_PWR", "4": "VBAT_PWR", "5": "IDEAL_GATE", "6": "IDEAL_VCAP"},
        description="Automotive Ideal Diode Controller AEC-Q100",
    ))
    b.add_component(ComponentInstance(
        "C_VCAP", "Auto:C", "100nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "POWER",
        95, 45, {"1": "IDEAL_VCAP", "2": "VBAT_PROT"},
    ))
    b.add_component(ComponentInstance(
        "Q_REV", "Auto:SQJA60EP", "SQJA60EP",
        "Package_TO_SOT_SMD:TDSON-8-1", "Vishay", "SQJA60EP-T1_GE3", "POWER",
        135, 55,
        {"1": "VBAT_PWR", "2": "VBAT_PWR", "3": "VBAT_PWR", "4": "IDEAL_GATE",
         "5": "VBAT_PROT", "6": "VBAT_PROT", "7": "VBAT_PROT", "8": "VBAT_PROT"},
        description="60V Automotive N-MOSFET Reverse Polarity 20A",
    ))
    b.add_component(ComponentInstance(
        "D_TVS1", "Auto:TVS_Bi", "SMBJ26CA",
        "Diode_SMD:D_SMB", "Littelfuse", "SMBJ26CA", "POWER",
        180, 45, {"1": "VBAT_PROT", "2": "PGND"},
        description="600W Bidirectional Load Dump TVS 26V",
    ))

    # Branch Schottky SS54 + Pi Filter -> LMR33630ADDAR Buck 12V -> 5.0V
    b.add_component(ComponentInstance(
        "D_BUCK", "Auto:D", "SS54",
        "Diode_SMD:D_SMC", "ON Semiconductor", "SS54", "POWER",
        55, 95, {"1": "VBAT_BUCK_IN", "2": "VBAT_PROT"},
        description="5A 40V Schottky Diode for Buck Branch",
    ))
    b.add_component(ComponentInstance(
        "C_IN1", "Auto:CP", "100uF 50V",
        "Capacitor_SMD:CP_Elec_10x10.5", "Nichicon", "UCW1H101MCL1GS", "POWER",
        95, 95, {"1": "VBAT_BUCK_IN", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "C_IN2", "Auto:C", "10uF 50V X7R",
        "Capacitor_SMD:C_1206_3216Metric", "Murata", "GCM31CR71H106KA03L", "POWER",
        130, 95, {"1": "VBAT_BUCK_IN", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "C_IN3", "Auto:C", "100nF 50V X7R",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "POWER",
        165, 95, {"1": "VBAT_BUCK_IN", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "U_BUCK", "Auto:TPS54360BQDDARQ1", "TPS54360BQDDARQ1",
        "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm",
        "Texas Instruments", "TPS54360BQDDARQ1", "POWER",
        60, 145,
        {"1": "BUCK_BOOT", "2": "VBAT_BUCK_IN", "3": "BUCK_EN", "4": "BUCK_RT",
         "5": "BUCK_FB", "6": "BUCK_COMP", "7": "PGND", "8": "BUCK_SW", "9": "PGND"},
        description="60V 3.5A AEC-Q100 Automotive Buck Converter 12V->5V",
    ))
    b.add_component(ComponentInstance(
        "C_BOOT", "Auto:C", "100nF 16V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "POWER",
        105, 125, {"1": "BUCK_BOOT", "2": "BUCK_SW"},
    ))
    b.add_component(ComponentInstance(
        "R_RT", "Auto:R", "200k 1%",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-07200KL", "POWER",
        105, 142, {"1": "BUCK_RT", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "R_COMP", "Auto:R", "10k 1%",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0710KL", "POWER",
        105, 158, {"1": "BUCK_COMP", "2": "BUCK_COMP_RC"},
    ))
    b.add_component(ComponentInstance(
        "C_COMP1", "Auto:C", "6.8nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H682KA37D", "POWER",
        138, 158, {"1": "BUCK_COMP_RC", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "C_COMP2", "Auto:C", "47pF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM1885C1H470JA16D", "POWER",
        138, 173, {"1": "BUCK_COMP", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "D_BUCK_FW", "Auto:D", "SS54",
        "Diode_SMD:D_SMC", "ON Semiconductor", "SS54", "POWER",
        138, 125, {"1": "BUCK_SW", "2": "PGND"},
        description="Freewheeling Schottky Catch Diode for TPS54360B",
    ))
    b.add_component(ComponentInstance(
        "L_BUCK", "Auto:L", "10uH 4A",
        "Inductor_SMD:L_Bourns_SRP7028A_7.3x6.6mm", "Bourns", "SRP7028A-100M", "POWER",
        175, 125, {"1": "BUCK_SW", "2": "+5V"},
        description="Shielded Automotive Power Inductor 10uH 4A",
    ))
    b.add_component(ComponentInstance(
        "R_FB1", "Auto:R", "105k 1%",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-07105KL", "POWER",
        175, 148, {"1": "+5V", "2": "BUCK_FB"},
    ))
    b.add_component(ComponentInstance(
        "R_FB2", "Auto:R", "20.0k 1%",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0720KL", "POWER",
        210, 148, {"1": "BUCK_FB", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "C_5V1", "Auto:C", "22uF 16V",
        "Capacitor_SMD:C_0805_2012Metric", "Murata", "GCM21BR71C226KE44L", "POWER",
        210, 125, {"1": "+5V", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "C_5V2", "Auto:C", "22uF 16V",
        "Capacitor_SMD:C_0805_2012Metric", "Murata", "GCM21BR71C226KE44L", "POWER",
        245, 125, {"1": "+5V", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "D_5V_TVS", "Auto:D", "SMAJ5.0A",
        "Diode_SMD:D_SMA", "Littelfuse", "SMAJ5.0A", "POWER",
        245, 148, {"1": "+5V", "2": "PGND"},
        description="5V Rail Overvoltage & ESD TVS Protection",
    ))

    # IGN_SW Wake / Sense Circuit (<1mA off-state)
    b.add_component(ComponentInstance(
        "D_IGN_ESD", "Auto:TVS_Bi", "SMBJ26CA",
        "Diode_SMD:D_SMB", "Littelfuse", "SMBJ26CA", "POWER",
        55, 195, {"1": "IGN_SW", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "R_IGN1", "Auto:R", "100k",
        "Resistor_SMD:R_0805_2012Metric", "Yageo", "AC0805FR-07100KL", "POWER",
        95, 195, {"1": "IGN_SW", "2": "BUCK_EN"},
    ))
    b.add_component(ComponentInstance(
        "R_IGN2", "Auto:R", "33k",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0733KL", "POWER",
        130, 195, {"1": "BUCK_EN", "2": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "R_IGN_S", "Auto:R", "10k",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0710KL", "POWER",
        165, 195, {"1": "BUCK_EN", "2": "IGN_SENSE"},
    ))
    b.add_component(ComponentInstance(
        "D_IGN_Z", "Auto:D", "BZX84-C3V3",
        "Package_TO_SOT_SMD:SOT-23", "Nexperia", "BZX84-C3V3,215", "POWER",
        200, 195, {"1": "IGN_SENSE", "2": "AGND"},
    ))

    # LDO 5V -> 3.3V (NCV1117ST33T3G AEC-Q100 1A) + TPS7B4253QDDARQ1 (300mA 5V_REF) + Star Ground Net-Tie
    b.add_component(ComponentInstance(
        "C_LDO_IN", "Auto:C", "10uF 16V",
        "Capacitor_SMD:C_0805_2012Metric", "Murata", "GCM21BR71C106KE22L", "POWER",
        25, 240, {"1": "+5V", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "U_LDO", "Auto:NCV1117ST33", "NCV1117ST33T3G",
        "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "ON Semiconductor", "NCV1117ST33T3G", "POWER",
        60, 240, {"1": "AGND", "2": "+3V3", "3": "+5V"},
        description="AEC-Q100 1A 3.3V LDO Regulator for ESP32-S3 WiFi Peaks",
    ))
    b.add_component(ComponentInstance(
        "C_3V3_1", "Auto:C", "10uF 16V",
        "Capacitor_SMD:C_0805_2012Metric", "Murata", "GCM21BR71C106KE22L", "POWER",
        98, 232, {"1": "+3V3", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "C_3V3_2", "Auto:C", "100nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "POWER",
        98, 250, {"1": "+3V3", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "D_3V3_TVS", "Auto:D", "SMAJ3.3A",
        "Diode_SMD:D_SMA", "Littelfuse", "SMAJ3.3A", "POWER",
        132, 240, {"1": "+3V3", "2": "AGND"},
        description="3.3V Rail Overvoltage & ESD TVS Protection",
    ))
    b.add_component(ComponentInstance(
        "U_REF5V", "Auto:TPS7B4253QDDARQ1", "TPS7B4253QDDARQ1",
        "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm", "Texas Instruments", "TPS7B4253QDDARQ1", "POWER",
        180, 240,
        {"1": "5V_REF", "2": None, "3": "AGND", "4": "5V_REF",
         "5": "+5V", "6": "AGND", "7": None, "8": "VBAT_BUCK_IN", "9": "AGND"},
        description="AEC-Q100 300mA 45V Off-Board Sensor Tracking LDO w/ Short-to-Battery Protection",
    ))
    b.add_component(ComponentInstance(
        "C_REF5V", "Auto:C", "10uF 16V",
        "Capacitor_SMD:C_0805_2012Metric", "Murata", "GCM21BR71C106KE22L", "POWER",
        228, 232, {"1": "5V_REF", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "D_REF5V_TVS", "Auto:D", "SMAJ5.0A",
        "Diode_SMD:D_SMA", "Littelfuse", "SMAJ5.0A", "POWER",
        228, 250, {"1": "5V_REF", "2": "AGND"},
        description="5V_REF External Sensor Harness ESD/Overvoltage TVS",
    ))
    b.add_component(ComponentInstance(
        "NT1", "Auto:NetTie_2", "Star_GND_Tie",
        "NetTie:NetTie-2_SMD_Pad2.0mm", "Generic", "NET-TIE-2MM", "POWER",
        245, 195, {"1": "PGND", "2": "AGND"},
        in_bom=False, description="Star-Point Ground Bridge PGND <-> AGND",
    ))

    # =========================================================================
    # BLOCK 2: MCU (ESP32-S3-WROOM-1-N16R8), USB-C, UART0 DEBUG, CAN (TCAN1044A)
    # =========================================================================
    b.add_section_title(275, 20, "2. MCU ESP32-S3-WROOM-1-N16R8 + CAN BUS (TCAN1044A) + USB-C + UART0 DEBUG")

    b.add_component(ComponentInstance(
        "U_MCU", "Auto:ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1-N16R8",
        "RF_Module:ESP32-S3-WROOM-1", "Espressif", "ESP32-S3-WROOM-1-N16R8", "MCU",
        335, 105,
        {
            "1": "AGND", "2": "+3V3", "3": "ESP_EN",
            "4": "CAN_TX", "5": "CAN_RX", "6": "PULSE_MCU_1",
            "7": "HS_PWM_1", "8": "HS_PWM_2", "9": "HS_PWM_3", "10": "HS_PWM_4",
            "11": "HB1_IN1", "12": "I2C_SDA", "13": "USB_DN_MCU", "14": "USB_DP_MCU",
            "15": "IGN_SENSE", "16": None,  # GPIO46 unused strapping
            "17": "I2C_SCL", "18": "SPI_SCLK", "19": "SPI_MOSI", "20": "SPI_MISO", "21": "CS_SHIFT",
            "22": "CS_HB1", "23": "CS_HB2", "24": "PULSE_MCU_3", "25": "PULSE_MCU_4",
            "26": None,  # GPIO45 unused strapping
            "27": "ESP_BOOT",
            "28": None, "29": None, "30": None,  # GPIO35..37 Octal PSRAM forbidden
            "31": "HB1_IN2", "32": "HB2_IN1", "33": "HB2_IN2",
            "34": "HB_nFAULT", "35": "PULSE_MCU_2",
            "36": "UART_RXD0", "37": "UART_TXD0",
            "38": "HS34_IS", "39": "HS12_IS",
            "40": "AGND", "41": "AGND",
        },
        description="ESP32-S3 Dual-Core MCU 16MB Flash 8MB PSRAM",
    ))

    # MCU EN RC + BOOT Button + Decoupling
    b.add_component(ComponentInstance(
        "R_EN", "Auto:R", "10k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0710KL", "MCU",
        410, 50, {"1": "+3V3", "2": "ESP_EN"},
    ))
    b.add_component(ComponentInstance(
        "C_EN", "Auto:C", "1uF", "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71C105KA64D", "MCU",
        445, 50, {"1": "ESP_EN", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "SW_BOOT", "Auto:SW_Push", "BOOT", "Button_Switch_SMD:SW_Push_1P1T_NO_CK_KMR2", "C&K", "KMR211GLFS", "MCU",
        410, 75, {"1": "ESP_BOOT", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "R_BOOT", "Auto:R", "10k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0710KL", "MCU",
        410, 95, {"1": "+3V3", "2": "ESP_BOOT"},
        description="External EMI-Safe Pull-up for GPIO0 BOOT Strapping Pin",
    ))
    b.add_component(ComponentInstance(
        "C_MCU1", "Auto:C", "10uF", "Capacitor_SMD:C_0805_2012Metric", "Murata", "GCM21BR71C106KE22L", "MCU",
        445, 75, {"1": "+3V3", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "C_MCU2", "Auto:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "MCU",
        480, 75, {"1": "+3V3", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "J_UART", "Auto:Conn_01x04", "UART_DEBUG",
        "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "Amphenol", "68000-104HLF", "MCU",
        420, 115, {"1": "+3V3", "2": "AGND", "3": "UART_TXD0", "4": "UART_RXD0"},
        mount_type="THT",
    ))

    # CAN Transceiver TCAN1044AVDRQ1 + Decoupling + CMC (ACT45B) + PESD1CAN + Split 60.4R Termination
    b.add_component(ComponentInstance(
        "U_CAN", "Auto:TCAN1044AVDRQ1", "TCAN1044AVDRQ1",
        "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "Texas Instruments", "TCAN1044AVDRQ1", "CAN",
        410, 165,
        {"1": "CAN_TX", "2": "AGND", "3": "+5V", "4": "CAN_RX",
         "5": "+3V3", "6": "CANL_INT", "7": "CANH_INT", "8": "AGND"},
        description="Automotive CAN FD Transceiver +/-58V Fault Protected",
    ))
    b.add_component(ComponentInstance(
        "C_CAN5V", "Auto:C", "100nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "CAN",
        455, 138, {"1": "+5V", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "C_CAN3V", "Auto:C", "100nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "CAN",
        490, 138, {"1": "+3V3", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "L_CAN_CMC", "Auto:CMC_CAN", "ACT45B-510-2P",
        "Inductor_SMD:L_CommonModeChoke_Coilcraft_1812CAN", "TDK", "ACT45B-510-2P-TL003", "CAN",
        460, 165, {"1": "CANH_INT", "2": "CANL_INT", "3": "CAN_L", "4": "CAN_H"},
        description="AEC-Q200 51uH Automotive CAN Common-Mode Choke",
    ))
    b.add_component(ComponentInstance(
        "D_CAN_ESD", "Auto:PESD1CAN", "PESD1CAN",
        "Package_TO_SOT_SMD:SOT-23", "Nexperia", "PESD1CAN,215", "CAN",
        515, 165, {"1": "CAN_H", "2": "CAN_L", "3": "PGND"},
        description="Automotive CAN Bus ESD Protection ISO 10605",
    ))
    b.add_component(ComponentInstance(
        "R_CANT1", "Auto:R", "60.4R 1206",
        "Resistor_SMD:R_1206_3216Metric", "Yageo", "AC1206FR-0760R4L", "CAN",
        445, 195, {"1": "CAN_H", "2": "CAN_SPLIT"},
        description="Split CAN Termination Half 1 (60.4 Ohm)",
    ))
    b.add_component(ComponentInstance(
        "R_CANT2", "Auto:R", "60.4R 1206",
        "Resistor_SMD:R_1206_3216Metric", "Yageo", "AC1206FR-0760R4L", "CAN",
        480, 195, {"1": "CAN_SPLIT", "2": "CAN_TERM_SW"},
        description="Split CAN Termination Half 2 (60.4 Ohm)",
    ))
    b.add_component(ComponentInstance(
        "C_CANT", "Auto:C", "4.7nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H472KA37D", "CAN",
        515, 195, {"1": "CAN_SPLIT", "2": "PGND"},
        description="Split CAN Termination Common-Mode RF Filter Cap",
    ))
    b.add_component(ComponentInstance(
        "J_CAN_TERM", "Auto:Jumper_2", "CAN_120R",
        "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", "Amphenol", "68000-102HLF", "CAN",
        550, 195, {"1": "CAN_TERM_SW", "2": "CAN_L"},
        mount_type="THT",
    ))

    # USB-C Native + USBLC6-2SC6 + 22R + 5.1k CC1/CC2 + 1N5819
    b.add_component(ComponentInstance(
        "J_USBC", "Auto:USB_C_USB2", "USB4105-GF-A",
        "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", "GCT", "USB4105-GF-A", "USB",
        310, 225,
        {"A1": "AGND", "A4": "USB_VBUS", "A5": "USB_CC1", "A6": "USB_DP_CON", "A7": "USB_DN_CON",
         "A8": None, "A9": "USB_VBUS", "A12": "AGND",
         "B1": "AGND", "B4": "USB_VBUS", "B5": "USB_CC2", "B6": "USB_DP_CON", "B7": "USB_DN_CON",
         "B8": None, "B9": "USB_VBUS", "B12": "AGND", "S1": "PGND"},
    ))
    b.add_component(ComponentInstance(
        "D_USB_ESD", "Auto:USBLC6-2SC6", "USBLC6-2SC6",
        "Package_TO_SOT_SMD:SOT-23-6", "STMicroelectronics", "USBLC6-2SC6", "USB",
        365, 220,
        {"1": "USB_DP_CON", "2": "AGND", "3": "USB_DN_CON",
         "4": "USB_DN_PROT", "5": "USB_VBUS", "6": "USB_DP_PROT"},
    ))
    b.add_component(ComponentInstance(
        "R_USBDN", "Auto:R", "22R", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0722RL", "USB",
        410, 215, {"1": "USB_DN_PROT", "2": "USB_DN_MCU"},
    ))
    b.add_component(ComponentInstance(
        "R_USBDP", "Auto:R", "22R", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0722RL", "USB",
        410, 235, {"1": "USB_DP_PROT", "2": "USB_DP_MCU"},
    ))
    b.add_component(ComponentInstance(
        "R_CC1", "Auto:R", "5.1k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-075K1L", "USB",
        450, 215, {"1": "USB_CC1", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "R_CC2", "Auto:R", "5.1k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-075K1L", "USB",
        450, 235, {"1": "USB_CC2", "2": "AGND"},
    ))
    b.add_component(ComponentInstance(
        "D_VBUS", "Auto:D", "1N5819HW", "Diode_SMD:D_SOD-123", "Diodes Inc.", "1N5819HW-7-F", "USB",
        490, 225, {"1": "+5V", "2": "USB_VBUS"},
    ))
    b.add_component(ComponentInstance(
        "C_VBUS", "Auto:C", "1uF 16V", "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71C105KA64D", "USB",
        525, 225, {"1": "USB_VBUS", "2": "AGND"},
        description="USB-C VBUS Decoupling Cap",
    ))

    # =========================================================================
    # BLOCK 3: 8x ANALOG INPUTS (2x ADS1115 + PCA9306 + BAT54S + 74HC595 + 8x P-MOSFET NTC)
    # =========================================================================
    b.add_section_title(20, 290, "3. 8x ANALOG/DIGITAL INPUTS (2x ADS1115QDGSRQ1 + PCA9306 + 8x BAT54S + 8x P-MOSFET 2.49k NTC PULL-UPS)")

    b.add_component(ComponentInstance(
        "U_I2C_LS", "Auto:PCA9306DCUR", "PCA9306DCUR",
        "Package_SO:VSSOP-8_2.3x2mm_P0.5mm", "Texas Instruments", "PCA9306DCUR", "ANALOG",
        55, 325,
        {"1": "AGND", "2": "+3V3", "3": "I2C_SCL", "4": "I2C_SDA",
         "5": "I2C_SDA_5V", "6": "I2C_SCL_5V", "7": "I2C_VREF2", "8": "I2C_VREF2"},
    ))
    b.add_component(ComponentInstance(
        "R_I2C_EN", "Auto:R", "200k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-07200KL", "ANALOG",
        105, 315, {"1": "+5V", "2": "I2C_VREF2"},
    ))
    for idx, (rname, net_a, net_b) in enumerate([
        ("R_SDA3", "+3V3", "I2C_SDA"), ("R_SCL3", "+3V3", "I2C_SCL"),
        ("R_SDA5", "+5V", "I2C_SDA_5V"), ("R_SCL5", "+5V", "I2C_SCL_5V"),
    ]):
        b.add_component(ComponentInstance(
            rname, "Auto:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-074K7L", "ANALOG",
            105 + idx * 35, 335, {"1": net_a, "2": net_b},
        ))

    b.add_component(ComponentInstance(
        "U_ADC1", "Auto:ADS1115QDGSRQ1", "ADS1115QDGSRQ1 (0x48)",
        "Package_SO:TSSOP-10_3x3mm_P0.5mm", "Texas Instruments", "ADS1115QDGSRQ1", "ANALOG",
        60, 385,
        {"1": "AGND", "2": None, "3": "AGND", "4": "ADC_IN1", "5": "ADC_IN2",
         "6": "ADC_IN3", "7": "ADC_IN4", "8": "5V_REF", "9": "I2C_SDA_5V", "10": "I2C_SCL_5V"},
    ))
    b.add_component(ComponentInstance(
        "U_ADC2", "Auto:ADS1115QDGSRQ1", "ADS1115QDGSRQ1 (0x49)",
        "Package_SO:TSSOP-10_3x3mm_P0.5mm", "Texas Instruments", "ADS1115QDGSRQ1", "ANALOG",
        130, 385,
        {"1": "5V_REF", "2": None, "3": "AGND", "4": "ADC_IN5", "5": "ADC_IN6",
         "6": "ADC_IN7", "7": "ADC_IN8", "8": "5V_REF", "9": "I2C_SDA_5V", "10": "I2C_SCL_5V"},
    ))

    # 74HC595 #1 for 8x NTC Back-to-Back P-MOSFET Pull-ups + Power-On Reset (SR_POR)
    b.add_component(ComponentInstance(
        "R_SR_POR", "Auto:R", "10k",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0710KL", "ANALOG",
        175, 360, {"1": "+5V", "2": "SR_POR"},
        description="74HC595 Power-On Reset Pull-up (prevents boot glitches)",
    ))
    b.add_component(ComponentInstance(
        "C_SR_POR", "Auto:C", "100nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "ANALOG",
        175, 380, {"1": "SR_POR", "2": "AGND"},
        description="74HC595 Power-On Reset Delay Cap",
    ))
    b.add_component(ComponentInstance(
        "C_SR1", "Auto:C", "100nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "ANALOG",
        175, 405, {"1": "+5V", "2": "AGND"},
        description="U_SR1 74HCT595D Local VCC Decoupling",
    ))
    b.add_component(ComponentInstance(
        "U_SR1", "Auto:74HC595D", "74HCT595D (NTC)",
        "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", "Nexperia", "74HCT595D,118", "ANALOG",
        215, 385,
        {
            "1": "NTC_G2", "2": "NTC_G3", "3": "NTC_G4", "4": "NTC_G5",
            "5": "NTC_G6", "6": "NTC_G7", "7": "NTC_G8", "8": "AGND",
            "9": "SR_CHAIN", "10": "SR_POR", "11": "SPI_SCLK", "12": "CS_SHIFT",
            "13": "AGND", "14": "SPI_MOSI", "15": "NTC_G1", "16": "+5V",
        },
        description="TTL-Input 3.3V->5V Shift Register for NTC Pull-ups",
    ))

    # 8x Analog Protection (Split 4.7k + BAV99 Low-Leakage + 4.7k + 470k) + Back-to-Back -60V NTC Pull-ups
    for ch in range(1, 9):
        row = (ch - 1) // 2
        col = (ch - 1) % 2
        bx = 270 + col * 185
        by = 312 + row * 40
        b.add_component(ComponentInstance(
            f"R_AINA{ch}", "Auto:R", "4.7k 0805",
            "Resistor_SMD:R_0805_2012Metric", "Yageo", "AC0805FR-074K7L", "ANALOG",
            bx, by, {"1": f"AIN_{ch}", "2": f"AIN_CLMP{ch}"},
            description="Input Surge Limiting Resistor (4.7k 0805)",
        ))
        b.add_component(ComponentInstance(
            f"D_AIN{ch}", "Auto:BAT54S", "BAV99",
            "Package_TO_SOT_SMD:SOT-23", "Nexperia", "BAV99,215", "ANALOG",
            bx + 28, by, {"1": "AGND", "2": "5V_REF", "3": f"AIN_CLMP{ch}"},
            description="AEC-Q101 Low-Leakage Dual Silicon Clamp (<5nA @ 25C)",
        ))
        b.add_component(ComponentInstance(
            f"R_AINB{ch}", "Auto:R", "4.7k 0603",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-074K7L", "ANALOG",
            bx + 56, by, {"1": f"AIN_CLMP{ch}", "2": f"ADC_IN{ch}"},
            description="Secondary ADC Pin Current Limiter (limits ESD diode <85uA @ +24V)",
        ))
        b.add_component(ComponentInstance(
            f"R_AIN_PD{ch}", "Auto:R", "470k",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-07470KL", "ANALOG",
            bx + 84, by - 10, {"1": f"ADC_IN{ch}", "2": "AGND"},
        ))
        b.add_component(ComponentInstance(
            f"C_AIN{ch}", "Auto:C", "100nF",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "ANALOG",
            bx + 84, by + 12, {"1": f"ADC_IN{ch}", "2": "AGND"},
        ))
        # Back-to-back common-source -60V AEC-Q101 P-MOSFETs (blocks +24V backfeed into 5V_REF)
        b.add_component(ComponentInstance(
            f"Q_NTCA{ch}", "Auto:PMOS_SOT23", "SQ2309ES",
            "Package_TO_SOT_SMD:SOT-23", "Vishay", "SQ2309ES-T1_GE3", "ANALOG",
            bx + 116, by - 10, {"1": f"NTC_G{ch}", "2": f"NTC_MID{ch}", "3": "5V_REF"},
            description="AEC-Q101 -60V P-MOSFET NTC Pull-up (Reverse-Blocking Pair A)",
        ))
        b.add_component(ComponentInstance(
            f"Q_NTCB{ch}", "Auto:PMOS_SOT23", "SQ2309ES",
            "Package_TO_SOT_SMD:SOT-23", "Vishay", "SQ2309ES-T1_GE3", "ANALOG",
            bx + 150, by - 10, {"1": f"NTC_G{ch}", "2": f"NTC_MID{ch}", "3": f"NTC_SW{ch}"},
            description="AEC-Q101 -60V P-MOSFET NTC Pull-up (Forward-Blocking Pair B)",
        ))
        b.add_component(ComponentInstance(
            f"R_NTC{ch}", "Auto:R", "2.49k 0.1% 1206",
            "Resistor_SMD:R_1206_3216Metric", "Vishay", "TNPW12062K49BEEA", "ANALOG",
            bx + 132, by + 12, {"1": f"NTC_SW{ch}", "2": f"AIN_{ch}"},
            description="0.1% Precision Thin-Film 1206 NTC Pull-up (Survives +24V Short)",
        ))

    # =========================================================================
    # BLOCK 4: 4x PULSE INPUTS (2x MAX9926UAEE/V+ Mode A2 + 33k HV + 47pF + Hall Pull-up DIP)
    # =========================================================================
    b.add_section_title(570, 20, "4. 4x PULSE DUAL-MODE INPUTS (2x MAX9926UAEE/V+ MODE A2 VR +/-200V + HALL/ETHANOL PULL-UP)")

    for idx, chs in enumerate([(1, 2), (3, 4)], start=1):
        c1, c2 = chs
        y0 = 76 + (idx - 1) * 96
        b.add_component(ComponentInstance(
            f"U_VR{idx}", "Auto:MAX9926UAEE", "MAX9926UAEE/V+",
            "Package_SO:QSOP-16_3.9x4.9mm_P0.635mm", "Analog Devices", "MAX9926UAEE/V+", "PULSE",
            640, y0,
            {
                "1": "AGND", "2": None, "3": f"VR{c1}_BIAS", "4": f"PULSE_MCU_{c1}",
                "5": f"PULSE_MCU_{c2}", "6": f"VR{c2}_BIAS", "7": None, "8": "AGND",
                "9": f"VR{c2}_INP", "10": f"VR{c2}_INN", "11": "AGND", "12": None,
                "13": "+5V", "14": "+5V", "15": f"VR{c1}_INN", "16": f"VR{c1}_INP",
            },
            description="Dual Automotive VR/Hall Sensor Interface (Mode A2 Adaptive Peak)",
        ))
        b.add_component(ComponentInstance(
            f"C_VRVCC{idx}", "Auto:C", "100nF 50V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "PULSE",
            705, y0 - 30, {"1": "+5V", "2": "AGND"},
        ))
        for j, ch in enumerate((c1, c2)):
            ry = y0 - 16 + j * 38
            b.add_component(ComponentInstance(
                f"R_VRP{ch}", "Auto:R", "33k 1206 HV",
                "Resistor_SMD:R_1206_3216Metric", "Yageo", "AC1206FR-0733KL", "PULSE",
                580, ry - 10, {"1": f"PULSE_EXT_{ch}", "2": f"VR{ch}_INP"},
            ))
            b.add_component(ComponentInstance(
                f"R_VRN{ch}", "Auto:R", "33k 1206 HV",
                "Resistor_SMD:R_1206_3216Metric", "Yageo", "AC1206FR-0733KL", "PULSE",
                580, ry + 8, {"1": "AGND", "2": f"VR{ch}_INN"},
            ))
            b.add_component(ComponentInstance(
                f"C_VRDIF{ch}", "Auto:C", "47pF 50V C0G",
                "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM1885C1H470JA16D", "PULSE",
                705, ry - 10, {"1": f"VR{ch}_INP", "2": f"VR{ch}_INN"},
                description="Differential RF Noise Filter (fc ~ 51kHz with 2x33k)",
            ))
            b.add_component(ComponentInstance(
                f"C_VRBIAS{ch}", "Auto:C", "100nF 50V",
                "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "PULSE",
                705, ry + 8, {"1": f"VR{ch}_BIAS", "2": "AGND"},
                description="MAX9926 Internal 2.46V Bias Bypass Cap",
            ))
            b.add_component(ComponentInstance(
                f"R_VR_PU{ch}", "Auto:R", "4.7k",
                "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-074K7L", "PULSE",
                745, ry - 10, {"1": "+3V3", "2": f"PULSE_MCU_{ch}"},
                description="3.3V Pull-up for MAX9926 Open-Drain COUT",
            ))
            b.add_component(ComponentInstance(
                f"R_HALL_PU{ch}", "Auto:R", "4.7k 1206",
                "Resistor_SMD:R_1206_3216Metric", "Yageo", "AC1206FR-074K7L", "PULSE",
                745, ry + 8, {"1": f"HALL_PU_SW{ch}", "2": f"PULSE_EXT_{ch}"},
                description="Switchable +5V Pull-up for Open-Collector Hall / Ethanol Sensors",
            ))

    b.add_component(ComponentInstance(
        "SW_PULSE_MODE", "Auto:SW_DIP_x04", "HALL_PU_EN",
        "Button_Switch_SMD:SW_DIP_SPSTx04_Slide_6.7x11.72mm_W6.73mm_P2.54mm_LowProfile_JPin",
        "CTS", "218-4LPST", "PULSE",
        795, 118,
        {"1": "+5V", "2": "+5V", "3": "+5V", "4": "+5V",
         "8": "HALL_PU_SW1", "7": "HALL_PU_SW2", "6": "HALL_PU_SW3", "5": "HALL_PU_SW4"},
        description="4-Ch DIP Switch: OFF=VR (+/-200V), ON=Hall/Flex-Fuel +5V Pull-up",
    ))

    # =========================================================================
    # BLOCK 5: 4x HIGH-SIDE 12V OUTPUTS (2x BTS7008-2EPA, EP -> VBAT_PROT!)
    # =========================================================================
    b.add_section_title(640, 240, "5. 4x HIGH-SIDE +12V 7.5A OUTPUTS (2x BTS7008-2EPA | EP -> VBAT_PROT | GND-LOSS PROT)")

    for idx, (c0, c1, is_net) in enumerate([(1, 2, "HS12_IS"), (3, 4, "HS34_IS")], start=1):
        y0 = 295 + (idx - 1) * 90
        b.add_component(ComponentInstance(
            f"U_HS{idx}", "Auto:BTS7008-2EPA", "BTS7008-2EPA",
            "Package_SO:Infineon_PG-TSDSO-14-22", "Infineon", "BTS7008-2EPA", "HIGHSIDE",
            675, y0,
            {
                "1": "PGND", "2": f"HS_INP_{c0}", "3": f"HS_DEN_{idx}", "4": is_net,
                "5": f"HS_DSEL_{idx}", "6": f"HS_INP_{c1}", "7": None,
                "8": f"HS_OUT_{c1}", "9": f"HS_OUT_{c1}", "10": f"HS_OUT_{c1}",
                "11": None,
                "12": f"HS_OUT_{c0}", "13": f"HS_OUT_{c0}", "14": f"HS_OUT_{c0}",
                "15": "VBAT_PROT",  # CRITICAL: BTS7008 EP is VS (VBAT_PROT), NEVER PGND!
            },
            description="Dual 8mOhm Automotive High-Side PROFET+2",
        ))
        # Infineon GND-loss protection series resistors (4.7k on IN0, IN1, DEN, DSEL)
        b.add_component(ComponentInstance(
            f"R_HSIN{c0}", "Auto:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-074K7L", "HIGHSIDE",
            745, y0 - 30, {"1": f"HS_PWM_{c0}", "2": f"HS_INP_{c0}"},
        ))
        b.add_component(ComponentInstance(
            f"R_HSIN{c1}", "Auto:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-074K7L", "HIGHSIDE",
            785, y0 - 30, {"1": f"HS_PWM_{c1}", "2": f"HS_INP_{c1}"},
        ))
        b.add_component(ComponentInstance(
            f"R_HSDEN{idx}", "Auto:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-074K7L", "HIGHSIDE",
            745, y0 + 32, {"1": "+3V3", "2": f"HS_DEN_{idx}"},
        ))
        b.add_component(ComponentInstance(
            f"R_HSDS{idx}", "Auto:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-074K7L", "HIGHSIDE",
            785, y0 + 32, {"1": "BTS7008_DSEL", "2": f"HS_DSEL_{idx}"},
        ))
        b.add_component(ComponentInstance(
            f"R_IS{idx}", "Auto:R", "1k 1%",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-071KL", "HIGHSIDE",
            745, y0 - 10, {"1": is_net, "2": "AGND"},
        ))
        b.add_component(ComponentInstance(
            f"D_IS{idx}", "Auto:D", "BZX84-C3V3",
            "Package_TO_SOT_SMD:SOT-23", "Nexperia", "BZX84-C3V3,215", "HIGHSIDE",
            785, y0 - 10, {"1": is_net, "2": "AGND"},
        ))
        b.add_component(ComponentInstance(
            f"C_HS{idx}", "Auto:C", "100nF 50V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "HIGHSIDE",
            745, y0 + 12, {"1": "VBAT_PROT", "2": "PGND"},
        ))
        b.add_component(ComponentInstance(
            f"C_HSO{c0}", "Auto:C", "10nF 50V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H103KA37D", "HIGHSIDE",
            785, y0 + 12, {"1": f"HS_OUT_{c0}", "2": "PGND"},
            description="ISO 10605 Output ESD Cap (Infineon Recommended)",
        ))
        b.add_component(ComponentInstance(
            f"C_HSO{c1}", "Auto:C", "10nF 50V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H103KA37D", "HIGHSIDE",
            820, y0 + 12, {"1": f"HS_OUT_{c1}", "2": "PGND"},
            description="ISO 10605 Output ESD Cap (Infineon Recommended)",
        ))

    # =========================================================================
    # BLOCK 6: 2x H-BRIDGE / 4x PUSH-PULL (2x DRV8873SPWPRQ1, Exact HTSSOP-24 + 5V->3.3V SDO)
    # =========================================================================
    b.add_section_title(20, 480, "6. 2x H-BRIDGE / 4x PUSH-PULL (2x DRV8873SPWPRQ1 AEC-Q100 SPI + 5V->3.3V SDO DIVIDER)")

    for idx in (1, 2):
        x0 = 85 + (idx - 1) * 165
        b.add_component(ComponentInstance(
            f"U_HB{idx}", "Auto:DRV8873SPWPRQ1", "DRV8873SPWPRQ1",
            "Package_SO:HTSSOP-24-1EP_4.4x7.8mm_P0.65mm_EP3.2x5mm",
            "Texas Instruments", "DRV8873SPWPRQ1", "HBRIDGE",
            x0, 535,
            {
                "1": f"HB{idx}_DVDD", "2": "HB_nFAULT", "3": "SPI_MISO_5V",
                "4": "SPI_MOSI", "5": "SPI_SCLK", "6": f"CS_HB{idx}",
                "7": f"HB{idx}_IN1", "8": f"HB{idx}_IN2", "9": "PGND",
                "10": f"HB{idx}_IP1", "11": "+3V3", "12": f"HB{idx}_IP2",
                "13": "VBAT_PROT",
                "14": f"HB_OUT_{idx}B", "15": f"HB_OUT_{idx}B",
                "16": "PGND", "17": "PGND",
                "18": f"HB_OUT_{idx}A", "19": f"HB_OUT_{idx}A",
                "20": "VBAT_PROT",
                "21": f"HB{idx}_VCP", "22": f"HB{idx}_CPH", "23": f"HB{idx}_CPL",
                "24": "PGND", "25": "PGND",
            },
            description="10A Peak Automotive H-Bridge Driver with SPI (Exact HTSSOP-24 Pinout)",
        ))
        b.add_component(ComponentInstance(
            f"C_HB{idx}_CP", "Auto:C", "47nF 50V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H473KA55D", "HBRIDGE",
            x0 + 60, 505, {"1": f"HB{idx}_CPH", "2": f"HB{idx}_CPL"},
        ))
        b.add_component(ComponentInstance(
            f"C_HB{idx}_VCP", "Auto:C", "1uF 16V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71C105KA64D", "HBRIDGE",
            x0 + 60, 523, {"1": f"HB{idx}_VCP", "2": "VBAT_PROT"},
        ))
        b.add_component(ComponentInstance(
            f"C_HB{idx}_DVDD", "Auto:C", "1uF 16V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71C105KA64D", "HBRIDGE",
            x0 + 60, 541, {"1": f"HB{idx}_DVDD", "2": "PGND"},
        ))
        b.add_component(ComponentInstance(
            f"R_HB{idx}_IP1", "Auto:R", "1.5k",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-071K5L", "HBRIDGE",
            x0 + 60, 560, {"1": f"HB{idx}_IP1", "2": "PGND"},
        ))
        b.add_component(ComponentInstance(
            f"R_HB{idx}_IP2", "Auto:R", "1.5k",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-071K5L", "HBRIDGE",
            x0 + 95, 560, {"1": f"HB{idx}_IP2", "2": "PGND"},
        ))
        b.add_component(ComponentInstance(
            f"C_HB{idx}_BULK", "Auto:CP", "100uF 50V",
            "Capacitor_SMD:CP_Elec_10x10.5", "Nichicon", "UCW1H101MCL1GS", "HBRIDGE",
            x0 + 95, 515, {"1": "VBAT_PROT", "2": "PGND"},
        ))
        b.add_component(ComponentInstance(
            f"C_HB{idx}_VM", "Auto:C", "100nF 50V",
            "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "HBRIDGE",
            x0 + 95, 538, {"1": "VBAT_PROT", "2": "PGND"},
            description="DRV8873 Local VM High-Frequency Ceramic Bypass",
        ))

    b.add_component(ComponentInstance(
        "R_NFAULT", "Auto:R", "10k",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0710KL", "HBRIDGE",
        388, 505, {"1": "+3V3", "2": "HB_nFAULT"},
    ))
    b.add_component(ComponentInstance(
        "R_MISOA", "Auto:R", "1.8k 1%",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-071K8L", "HBRIDGE",
        388, 526, {"1": "SPI_MISO_5V", "2": "SPI_MISO"},
        description="5V->3.23V Fast Level-Shift Divider Top for DRV8873S SDO",
    ))
    b.add_component(ComponentInstance(
        "R_MISOB", "Auto:R", "3.3k 1%",
        "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-073K3L", "HBRIDGE",
        388, 548, {"1": "SPI_MISO", "2": "PGND"},
        description="5V->3.23V Fast Level-Shift Divider Bottom for DRV8873S SDO",
    ))

    # =========================================================================
    # BLOCK 7: 7x LOW-SIDE 5A CONTINUOUS OUTPUTS (U_SR2 74HCT595D + 7x Infineon BTF3035EJ)
    # =========================================================================
    b.add_section_title(420, 445, "7. 7x LOW-SIDE 5A OUTPUTS (74HCT595D #2 + 7x Infineon BTF3035EJ HITFET+ AEC-Q100) & BTS7008 DSEL")

    b.add_component(ComponentInstance(
        "C_SR2", "Auto:C", "100nF 50V",
        "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "LOWSIDE",
        455, 472, {"1": "+5V", "2": "PGND"},
        description="U_SR2 74HCT595D Local VCC Decoupling",
    ))
    b.add_component(ComponentInstance(
        "U_SR2", "Auto:74HC595D", "74HCT595D (DIG+DSEL)",
        "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", "Nexperia", "74HCT595D,118", "LOWSIDE",
        455, 520,
        {
            "1": "DIG_IN2", "2": "DIG_IN3", "3": "DIG_IN4", "4": "DIG_IN5",
            "5": "DIG_IN6", "6": "DIG_IN7", "7": "BTS7008_DSEL", "8": "PGND",
            "9": None, "10": "SR_POR", "11": "SPI_SCLK", "12": "CS_SHIFT",
            "13": "PGND", "14": "SR_CHAIN", "15": "DIG_IN1", "16": "+5V",
        },
        description="TTL-Input 3.3V->5V Shift Register for Low-Side 5A Drivers & DSEL",
    ))
    for ch in range(1, 8):
        ry = 468 + (ch - 1) * 20
        b.add_component(ComponentInstance(
            f"R_LSG{ch}", "Auto:R", "100R",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-07100RL", "LOWSIDE",
            510, ry, {"1": f"DIG_IN{ch}", "2": f"DIG_G{ch}"},
        ))
        b.add_component(ComponentInstance(
            f"R_LSPD{ch}", "Auto:R", "100k",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-07100KL", "LOWSIDE",
            542, ry, {"1": f"DIG_G{ch}", "2": "PGND"},
        ))
        b.add_component(ComponentInstance(
            f"R_SRP{ch}", "Auto:R", "10k",
            "Resistor_SMD:R_0603_1608Metric", "Yageo", "AC0603FR-0710KL", "LOWSIDE",
            574, ry, {"1": f"LS_SRP{ch}", "2": "PGND"},
        ))
        b.add_component(ComponentInstance(
            f"U_LS{ch}", "Auto:BTF3035EJ", "BTF3035EJ",
            "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm", "Infineon", "BTF3035EJXUMA1", "LOWSIDE",
            615, ry,
            {
                "1": f"DIG_G{ch}",
                "2": "+5V",
                "3": "HB_nFAULT",  # Open-drain fault status wired-OR to MCU fault interrupt
                "4": f"LS_SRP{ch}",
                "5": "+5V",
                "6": "PGND",
                "7": "PGND",
                "8": "PGND",
                "9": f"DIG_OUT_{ch}",  # Exposed Pad is Drain (OUT)
            },
            description="AEC-Q100 5A Continuous Low-Side HITFET+ 35mOhm Active Clamp",
        ))

    # =========================================================================
    # BLOCK 8: AMPSEAL 35-PIN MAIN AUTOMOTIVE CONNECTOR (TE 776164-1)
    # =========================================================================
    b.add_section_title(630, 445, "8. MAIN AUTOMOTIVE CONNECTOR (TE AMPSEAL 35-PIN 776164-1)")

    b.add_component(ComponentInstance(
        "J_AMPSEAL", "Auto:TE_AMPSEAL_35", "TE_776164-1",
        "Automotive_Local:TE_AMPSEAL_776164-1_35Pin", "TE Connectivity", "776164-1", "CONNECTOR",
        720, 520,
        {
            "1": "VBAT_PWR", "2": "VBAT_PWR", "3": "PGND", "4": "IGN_SW",
            "5": "5V_REF", "6": "AGND", "7": "CAN_H", "8": "CAN_L",
            "9": "AIN_1", "10": "AIN_2", "11": "AIN_3", "12": "AIN_4",
            "13": "AIN_5", "14": "AIN_6", "15": "AIN_7", "16": "AIN_8",
            "17": "PULSE_EXT_1", "18": "PULSE_EXT_2", "19": "PULSE_EXT_3", "20": "PULSE_EXT_4",
            "21": "HS_OUT_1", "22": "HS_OUT_2", "23": "HS_OUT_3", "24": "HS_OUT_4",
            "25": "HB_OUT_1A", "26": "HB_OUT_1B", "27": "HB_OUT_2A", "28": "HB_OUT_2B",
            "29": "DIG_OUT_1", "30": "DIG_OUT_2", "31": "DIG_OUT_3", "32": "DIG_OUT_4",
            "33": "DIG_OUT_5", "34": "DIG_OUT_6", "35": "DIG_OUT_7",
        },
        mount_type="THT",
        description="TE Connectivity AMPSEAL 35-Pin Automotive Header",
    ))

    return b


def main() -> None:
    KICAD_DIR.mkdir(parents=True, exist_ok=True)
    builder = build_esp32s3_automotive_expander()
    builder.write_symbol_library(KICAD_DIR / "libs" / "Auto.kicad_sym", KICAD_DIR / "sym-lib-table")
    SCH_PATH.write_text(builder.render_sexpr(), encoding="utf-8")
    builder.write_manifest(MANIFEST_PATH)
    print(f"Esquemático generado: {SCH_PATH} ({len(builder.components)} componentes)")
    print(f"Manifiesto de componentes: {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
