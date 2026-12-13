"""Descarga HTTP mínima con reintentos, pausas y escritura atómica."""

import time
import urllib.error
import urllib.request
from pathlib import Path

from .errors import DataValidationError

USER_AGENT = "auditoria-geih/0.2 (uso academico; contacto: repositorio)"
PAUSE_SECONDS = 2.0


def fetch_bytes(url: str, *, retries: int = 3, timeout: int = 60) -> bytes:
    """Devuelve el cuerpo de ``url``; reintenta con espera creciente."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = exc
            time.sleep(PAUSE_SECONDS * attempt)
    raise DataValidationError(
        f"No se pudo descargar {url}: {type(last_error).__name__}"
    ) from last_error


def download_file(url: str, destination: Path, *, retries: int = 3) -> Path:
    """Descarga ``url`` a ``destination`` usando un archivo temporal ``.part``."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=120) as response, partial.open(
                "wb"
            ) as stream:
                while chunk := response.read(1024 * 1024):
                    stream.write(chunk)
            partial.replace(destination)
            return destination
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = exc
            time.sleep(PAUSE_SECONDS * attempt)
    partial.unlink(missing_ok=True)
    raise DataValidationError(
        f"No se pudo descargar {url}: {type(last_error).__name__}"
    ) from last_error
