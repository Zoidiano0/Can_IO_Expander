# KiCad -> PCBWay Agent

Agente híbrido para coordinar proyectos electrónicos en **KiCad** y generar paquetes de fabricación y ensamblaje (**PCB + PCBA**) listos para subir a **PCBWay**.

## Estructura del proyecto

- `config/`: Configuración del entorno KiCad (`agent_config.yaml`) y reglas DFM/PCBA de PCBWay (`pcbway_rules.yaml`).
- `docs/requirements.md`: Documento base donde se registrarán las pautas, especificaciones eléctricas y mecánicas de la placa de desarrollo.
- `projects/`: Proyectos KiCad (`.kicad_pro`, `.kicad_sch`, `.kicad_pcb`) gestionados por el agente.
- `outputs/`: Artefactos generados por revisión (Gerbers, Drill, BOM, CPL, reportes ERC/DRC y archivo `.zip` para PCBWay).
- `src/kicad_pcbway_agent/`: Módulos Python del agente (ejecutor de `kicad-cli`, validador, exportador, empaquetador PCBWay y coordinador).
- `tests/`: Pruebas de entorno y verificación del pipeline.

## Comandos rápidos

```bash
# Verificar entorno (KiCad CLI / Flatpak y configuración)
PYTHONPATH=src python3 -m kicad_pcbway_agent.cli check-env
```
