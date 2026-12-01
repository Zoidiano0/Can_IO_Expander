# Especificación Técnica Congelada: ESP32-S3 Automotive CAN I/O Expander

> **Estado**: Puntos técnicos críticos aprobados e incorporados. Listo para Fase 1 (generación de proyecto KiCad).

## 1. Resumen y Alcance
- **Proyecto**: Módulo automotriz / motorsport de expansión de E/S sobre bus CAN de alta velocidad (250 kbps / 500 kbps / 1 Mbps, compatible CAN FD).
- **Hardware**: PCB única de **4 capas** (`FR-4`, `1.6 mm`, **`1 oz` externas + `1 oz` internas**, acabado **ENIG**), SMD de grado automotriz (**AEC-Q100 Grado 1/2** en integrados críticos), gabinete de aluminio IP68 con conector **AMPSEAL 35-Pin** (`TE_776164-1`).
- **Manufactura**: Fabricación y ensamblaje llave en mano (**Turnkey PCBA**) en **PCBWay** con política estricta **No Substitution** para componentes automotrices `-Q1`.

## 2. Estándares Eléctricos y Ambientales
- **ISO 7637-2 / ISO 16750-2**: Operación `+9 V` a `+16 V DC`, supervivencia ante *load dump* hasta `+40 V` e inversión de polaridad hasta `-30 V`.
- **AEC-Q100**: Grado 1 (`-40 °C` a `+125 °C`) o Grado 2 (`-40 °C` a `+105 °C`).
- **ISO 10605 (ESD)**: `±8 kV` contacto / `±15 kV` aire en pines expuestos al conector externo (`CAN_H`/`CAN_L`, `IGN_SW`, `AIN`, `PULSE`, USB-C).
- **Consumo**: `< 45 mA` en reposo con CAN activo; `< 1 mA` en apagado comandado por `IGN_SW`.

## 3. Arquitectura y BOM Aprobado (MPN + Footprints)

| Bloque | Cant. | MPN | Footprint KiCad | Función / Mejora Aprobada |
| :--- | :---: | :--- | :--- | :--- |
| MCU | 1 | `ESP32-S3-WROOM-1-N16R8` | `RF_Module:ESP32-S3-WROOM-1` | 16MB Flash / 8MB Octal PSRAM (`GPIO35..37` prohibidos) |
| Polaridad inversa 20A (Bus principal) | 1 + 1 | `LM74700QDBVRQ1` + `SQJA60EP` (o `IPD90N04S4-03`) | `SOT-23-6` + `PowerPAK_SO-8` | **Mejora #1**: Diodo ideal automotriz 20A para `VBAT_PWR` |
| Polaridad inversa rama Buck | 1 | `SS54` | `Diode_SMD:D_SMC` | Protección dedicada de la rama lógica/Buck (`LMR33630`) |
| TVS Load Dump | 1 | `SMBJ26CA` | `Diode_SMD:D_SMB` | 600W bidireccional a `PGND` |
| Buck 12V→5.0V (60V Load-Dump) | 1 | `TPS54360BQDDARQ1` | `Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm` | **Upgrade 60V / 3.5A AEC-Q100**: Inmune al clamp 42V del `SMBJ26CA` + diodo catch `SS54` + `10uH 4A` + `SMAJ5.0A` |
| Circuito `IGN_SW` (`<1mA`) | 1 | Divisor `100kΩ`/`33kΩ` + Zener `3.3V` + ESD + control `EN` | SMD 0603 / `SOT-23` | **Mejora #6**: Habilita `TPS54360B` `EN` y sensa ignición en `GPIO3` |
| LDO 5.0V→3.3V (`1A` AEC-Q100) | 1 | `NCV1117ST33T3G` | `Package_TO_SOT_SMD:SOT-223-3_TabPin2` | **Upgrade AEC-Q100**: Soporta picos Wi-Fi/BT (`~500 mA`) + cap local `10uF` + TVS `SMAJ3.3A` |
| Sensor Supply `5V_REF` (`300mA`) | 1 | `TPS7B4253QDDARQ1` | `Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm` | **Upgrade 300mA Off-Board Tracking LDO AEC-Q100**: 45V VIN, protección short-to-battery/GND, tracking `±4mV` a `+5V`, apagado automático `<5µA` + `SMAJ5.0A` |
| ADC 16-bit (`AIN_1..8`) | 2 | `ADS1115QDGSRQ1` | `Package_SO:TSSOP-10_3x3mm_P0.5mm` | I2C `0x48` y `0x49` |
| Level Shifter I2C | 1 | `PCA9306DCUR` | `Package_SO:VSSOP-8_2.3x2mm_P0.5mm` | `GPIO8` (SDA), `GPIO9` (SCL) |
| Clamp `AIN_1..8` | 8 | `BAV99,215` (AEC-Q101) | `Package_TO_SOT_SMD:SOT-23` | **Precisión 16-bit en calor**: Baja fuga (`<5 nA` @25 °C) + split `4.7 kΩ` (0805) → `BAV99` → `4.7 kΩ` (0603) + `470 kΩ` pull-down + `100 nF` (`f_c ≈ 173 Hz`) |
| Pull-up NTC (`2.49kΩ 0.1% 1206`) | 1 + 16 | `74HCT595D` + 16× `SQ2309ES-T1_GE3` (8 pares back-to-back) + `TNPW12062K49BEEA` | `SOIC-16` + `SOT-23` + `R_1206` | **Hardening + TTL 3.3V→5V**: `74HCT595D` (`V_IH=2.0V` para SPI 3.3V), P-MOSFETs `-60 V` back-to-back, resistor `1206` y POR RC en `SRCLR` |
| Acondicionador VR/Hall | 2 | `MAX9926UAEE/V+` | `Package_SO:QSOP-16_3.9x4.9mm_P0.635mm` | **Mode A2 verificado**: Pinout QSOP-16 exacto, `33kΩ` (1206 HV) + `47pF` C0G dif. (`f_c ≈ 51kHz`), `100nF` en `BIAS1/2` y `VCC`, `SW_DIP_x04` habilita pull-up `4.7kΩ` (1206) a `+5V` para Hall / Flex-Fuel Ethanol |
| High-Side 12V (`HS_OUT_1..4`) | 2 | `BTS7008-2EPA` | `Package_SO:TSDSO-14-1EP_3.9x4.9mm_P0.65mm_EP2.9x3.4mm` | **Mejora #3 y #4**: Thermal pad a **`VS` (`VBAT_PWR`)**; `IS` a `GPIO1`/`GPIO2` (ADC1) con `1kΩ`+clamp; `DSEL` desde `74HC595D` bit 15 |
| H-Bridge / Push-Pull | 2 | `DRV8873SPWPRQ1` | `Package_SO:HTSSOP-24-1EP_4.4x7.8mm_P0.65mm_EP3.4x5.2mm` | Thermal pad a `PGND`; SPI + PWM + `nFAULT` open-drain compartido |
| Low-Side (`DIG_OUT_1..7`) | 7 + 1 | `BTF3035EJ` + `74HCT595D` | `Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm` + `SOIC-16` | **Upgrade 5 A cont. + TTL 3.3V→5V**: Infineon HITFET+ AEC-Q100, 35 mΩ, active clamp (~40 V), ~14 A limit, thermal shutdown, `74HCT595D` (`V_IH=2.0V`), EP = `OUT` |
| Transceptor CAN + ESD | 1 + 1 | `TCAN1044AVDRQ1` + `PESD1CAN` | `SOIC-8` + `SOT-23` | **Mejora #7**: ESD ISO 10605 dedicado + jumper `J_CAN_TERM` `120Ω` (1206) |
| USB-C + ESD | 1 + 1 | `USB_C_Receptacle_USB2.0` + `USBLC6-2SC6` | Estándar KiCad | `22Ω` serie, `5.1kΩ` CC1/CC2, `1N5819` en `VBUS` |
| Conector Automotriz | 1 | `AMPSEAL 35-Pin` (`776164-1`) | `Connector_TE-Connectivity:TE_776164-1` | 35 pines asignados (ver Sección 5) |

## 4. Mapa Congelado de Pines del ESP32-S3-WROOM-1-N16R8 (0 Conflictos)

| Función | Señal | GPIO ESP32-S3 | Notas |
| :--- | :--- | :--- | :--- |
| Current Sense `BTS7008` (ADC1) | `HS12_IS`, `HS34_IS` | `GPIO1`, `GPIO2` | ADC1 operativo con Wi-Fi activo; `1kΩ` a `AGND` + clamp `3.3V` |
| Ignición (`IGN_SW`) | `IGN_SENSE` | `GPIO3` | Entrada alta impedancia con pull-down `100kΩ` (seguro en arranque) |
| Bus CAN (`TCAN1044A`) | `CAN_TX`, `CAN_RX` | `GPIO4`, `GPIO5` | Lógica 3.3V directa |
| Entradas `PULSE` (PCNT) | `PULSE_1..4` | `GPIO6`, `GPIO42`, `GPIO47`, `GPIO48` | **Mejora #8**: Fuera de strapping (`GPIO3` liberado de pulsos) |
| High-Side PWM (`BTS7008`) | `HS_PWM_1..4` | `GPIO7`, `GPIO15`, `GPIO16`, `GPIO17` | PWM hasta 20 kHz |
| I2C (`ADS1115` vía `PCA9306`) | `I2C_SDA`, `I2C_SCL` | `GPIO8`, `GPIO9` | Pull-ups 3.3V y 5V |
| SPI Compartido | `SCLK`, `MOSI`, `MISO` | `GPIO10`, `GPIO11`, `GPIO12` | Común a 2×`DRV8873` + cadena 2×`74HC595D` |
| Chip Selects SPI | `CS_SHIFT`, `CS_HB1`, `CS_HB2` | `GPIO13`, `GPIO14`, `GPIO21` | `74HC595D` (16 bits: 8×NTC + 7×`DIG_OUT` + 1×`BTS7008_DSEL`) |
| H-Bridge PWM (`DRV8873`) | `HB1_IN1/2`, `HB2_IN1/2` | `GPIO18`, `GPIO38`, `GPIO39`, `GPIO40` | PWM / Half-Bridge / H-Bridge |
| USB-C Nativo | `USB_D-`, `USB_D+` | `GPIO19`, `GPIO20` | Par diferencial `90 Ω` |
| H-Bridge Fault | `HB_nFAULT` | `GPIO41` | Open-drain compartido de ambos `DRV8873` (`10kΩ` pull-up a `3.3V`) |
| UART0 Debug | `TXD0`, `RXD0` | `GPIO43`, `GPIO44` | Header `Conn_01x04_Pin` (`3V3`, `GND`, `TXD0`, `RXD0`) |
| Boot | `BOOT_BTN` | `GPIO0` | Botón a GND |
| **Prohibidos (Octal PSRAM)** | — | `GPIO35`, `GPIO36`, `GPIO37` | **No conectar** |
| **Strapping no usados** | — | `GPIO45`, `GPIO46` | Dejar sin conectar (`no_connect`) |

## 5. Mapa Congelado del Conector AMPSEAL 35-Pin (`TE_776164-1`)

| Pines | Señal | Categoría |
| :--- | :--- | :--- |
| `1, 2` | `VBAT_PWR` | Alimentación principal `+12V` (2 pines en paralelo para 20A) |
| `3` | `PGND` | Masa de potencia (retorno `HB_OUT`, `DIG_OUT`, chasis) |
| `4` | `IGN_SW` | Entrada de ignición `+12V` (despierta `LMR33630` + sensado) |
| `5` | `5V_REF` | Alimentación regulada `5.00V` para sensores externos |
| `6` | `AGND` | Masa analógica de sensores (`GND_SNS`, unida a `PGND` en Net-Tie) |
| `7, 8` | `CAN_H`, `CAN_L` | Bus CAN 2.0B / CAN FD (`120 Ω` con jumper `J_CAN_TERM`) |
| `9–16` | `AIN_1` .. `AIN_8` | 8× Entradas analógicas / digitales universales |
| `17–20` | `PULSE_1` .. `PULSE_4` | 4× Entradas de velocidad VR / Hall / Ethanol |
| `21–24` | `HS_OUT_1` .. `HS_OUT_4` | 4× Salidas High-Side `+12V` (hasta 7.5A continuos) |
| `25–28` | `HB_OUT_1A`, `HB_OUT_1B`, `HB_OUT_2A`, `HB_OUT_2B` | 2× Puentes H / 4× Push-Pull |
| `29–35` | `DIG_OUT_1` .. `DIG_OUT_7` | 7× Salidas Low-Side / GND (`BTF3035EJ`, **5 A cont.**, 35 mΩ, AEC-Q100; límite combinado `PGND` ≤ 17 A por pin) |

## 6. Requerimientos de Firmware: Diagnóstico, Check Engine Light (MaxxECU) y Log Circular

1. **Diagnóstico en Tiempo Real vía Bus CAN (hacia MaxxECU / MCE18)**:
   - **Trama CAN de Estado y Disparo CEL** (`10 Hz` + transmisión inmediata por evento):
     - `Bit 0`: **Master CEL Trigger** (mapeado en MaxxECU a Check Engine Light / Warning System / Limp Mode).
     - `Bit 1`: **Thermal Warning (`OTW`)** temprano de `DRV8873SPWPRQ1` antes de apagado térmico.
     - `Bits 2–7`: Bitmask de categoría de fallo (`OTSD`, `OCP`/`IS_FAULT`, `OLD`, `AIN_FAULT`, `LS_FAULT`, `MCU_OVERTEMP`/brownout).
     - Código DTC activo + ID de canal afectado (`HS_OUT_1..4`, `HB_1/2`, `AIN_1..8`, máscara `DIG_OUT` activos).
   - **Trama CAN de Telemetría**: Corrientes en vivo de `HS_OUT_1..4` (en Amperios vía `BTS7008` `IS`/`DSEL`), temperatura interna del `ESP32-S3` y estado de `IGN_SW`.
2. **Log Circular No Volátil en Flash (`ESP32-S3` 16 MB)**:
   - Partición dedicada de **2–4 MB** en formato *ring buffer* (los registros más recientes sobrescriben automáticamente los más antiguos).
   - Cada evento almacena: `boot_count`, `uptime_ms`, `DTC`, severidad, registros SPI completos de `DRV8873`, corrientes `HS_OUT_1..4`, máscara `DIG_OUT`, snapshot de `AIN_1..8` y temperatura interna.
   - Descarga y lectura vía **Wi-Fi Web UI / Bluetooth / USB-C** incluso sin bus CAN conectado.
3. **Hardware Opcional Futuro**:
   - Si se requiere identificación hardware 1-de-7 exacta de cuál `BTF3035EJ` disparó `STATUS` sin sondeo en firmware, añadir `1× 74HC165D` (SOIC-16) en el bus SPI existente.

