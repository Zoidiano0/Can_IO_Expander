# Instrucciones del Proyecto: KiCad -> PCBWay Agent

Este repositorio contiene el agente coordinador de diseño y manufactura electrónica con KiCad orientado a **PCBWay (PCB + PCBA)**.

## Reglas de operación

1. **Skill asociada**: Usar siempre la skill global `kicad-pcbway-agent` (`~/.gemini/config/skills/kicad-pcbway-agent/SKILL.md`) para ejecutar validaciones, exportaciones y empaquetado.
2. **Runtime de KiCad**: Usar `src/kicad_pcbway_agent/kicad_runner.py`, que detecta automáticamente `kicad-cli` nativo o vía Flatpak (`org.kicad.KiCad`).
3. **Control de calidad obligatorio**: No generar un paquete final de PCBWay sin antes ejecutar ERC, DRC y la verificación contra `config/pcbway_rules.yaml`.
4. **Especificaciones del usuario**: Toda nueva pauta o requerimiento de la placa debe documentarse en `docs/requirements.md` antes de modificar esquemáticos o PCB.
