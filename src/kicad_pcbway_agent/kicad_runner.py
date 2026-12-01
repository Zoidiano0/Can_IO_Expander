"""Wrapper para ejecutar kicad-cli (nativo o vía Flatpak org.kicad.KiCad)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


@dataclass
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class KiCadRunner:
    """Detecta y ejecuta kicad-cli de forma transparente."""

    def __init__(
        self,
        mode: str = "auto",
        cli_binary: str = "kicad-cli",
        flatpak_app_id: str = "org.kicad.KiCad",
    ) -> None:
        self.mode = mode
        self.cli_binary = cli_binary
        self.flatpak_app_id = flatpak_app_id
        self._base_cmd = self._resolve_base_command()

    def _resolve_base_command(self) -> list[str]:
        if self.mode in ("auto", "native"):
            native = shutil.which(self.cli_binary)
            if native:
                return [native]
            if self.mode == "native":
                raise RuntimeError(f"No se encontró el binario nativo '{self.cli_binary}' en el PATH.")

        if self.mode in ("auto", "flatpak"):
            flatpak = shutil.which("flatpak")
            if flatpak:
                check = subprocess.run(
                    [flatpak, "info", self.flatpak_app_id],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if check.returncode == 0:
                    return [flatpak, "run", f"--command={self.cli_binary}", self.flatpak_app_id]

        raise RuntimeError(
            "No se encontró KiCad CLI ni en el PATH ni instalado como Flatpak "
            f"('{self.flatpak_app_id}')."
        )

    @property
    def base_command(self) -> list[str]:
        return list(self._base_cmd)

    def run(self, args: Sequence[str], cwd: Path | None = None) -> CommandResult:
        cmd = [*self._base_cmd, *args]
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            check=False,
        )
        return CommandResult(
            command=cmd,
            returncode=proc.returncode,
            stdout=proc.stdout.strip(),
            stderr=proc.stderr.strip(),
        )

    def version(self) -> str:
        res = self.run(["--version"])
        if not res.ok:
            raise RuntimeError(f"Error consultando versión de KiCad CLI: {res.stderr}")
        return res.stdout
