"""Pruebas básicas de entorno y configuración para el agente KiCad -> PCBWay."""

from kicad_pcbway_agent.coordinator import KiCadPCBWayCoordinator


def test_environment_detects_kicad() -> None:
    coordinator = KiCadPCBWayCoordinator()
    env = coordinator.check_environment()
    assert env["kicad_version"], "kicad-cli debe devolver una versión válida"
    assert env["target_vendor"] == "pcbway"
    assert env["scope"] == "pcba"
