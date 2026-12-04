"""Чтение статус-файла, который пишет серверный скрипт DayZ.

Файл: profiles/VANILLA_LEGACY/VANILLA_LEGACY_STATUS.json
Содержимое: {"time":"14:35","date":"2026-12-04","players":12}
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Optional

try:
    import paramiko
except ImportError:  # paramiko нужен только для SFTP
    paramiko = None

logger = logging.getLogger(__name__)


class StatusFileReader:
    """Читает JSON со временем/игроками из локального файла или по SFTP."""

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg or {}
        self.mode = str(self.cfg.get("mode", "sftp")).lower()
        self.path = str(self.cfg.get("path", "profiles/VANILLA_LEGACY/VANILLA_LEGACY_STATUS.json"))
        self.timeout = float(self.cfg.get("timeoutSeconds", 5))
        self.max_age = float(self.cfg.get("maxAgeSeconds", 60))
        self.cache_seconds = float(self.cfg.get("cacheSeconds", 10))

        self.host = str(self.cfg.get("host", ""))
        self.port = int(self.cfg.get("port", 22))
        self.username = str(self.cfg.get("username", ""))
        self.password = str(self.cfg.get("password", "") or "")
        if not self.password:
            env_name = str(self.cfg.get("passwordEnv", "") or "")
            if env_name:
                self.password = os.environ.get(env_name, "")
        self.key_filename = str(self.cfg.get("keyFilename", "") or "")

        self._cache: Optional[dict[str, Any]] = None
        self._cached_at = 0.0
        self._last_error: Optional[str] = None

    def read(self) -> Optional[dict[str, Any]]:
        now = time.monotonic()
        if self._cache is not None and now - self._cached_at < self.cache_seconds:
            return self._cache

        try:
            data = self._read()
        except Exception as exc:  # сеть, права, битый JSON
            self._log_error(str(exc))
            data = None

        if data is not None:
            self._cache = data
            self._cached_at = now
            self._last_error = None
        return data

    # ------------------------------------------------------------------

    def _read(self) -> Optional[dict[str, Any]]:
        if self.mode in ("off", "disabled", "none"):
            return None
        if self.mode == "local":
            return self._read_local()
        return self._read_sftp()

    def _read_local(self) -> Optional[dict[str, Any]]:
        path = Path(self.path)
        if not path.is_absolute():
            path = Path(__file__).resolve().parent / path
        if not path.is_file():
            return None
        age = time.time() - path.stat().st_mtime
        if self.max_age > 0 and age > self.max_age:
            self._log_error(f"файл устарел ({int(age)} с)")
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _read_sftp(self) -> Optional[dict[str, Any]]:
        if paramiko is None:
            self._log_error("paramiko не установлен (pip install paramiko)")
            return None
        if not self.host or not self.username or (not self.password and not self.key_filename):
            self._log_error("не заданы host/username/password для SFTP")
            return None

        raw: Any = None
        transport = paramiko.Transport((self.host, self.port))
        transport.banner_timeout = self.timeout
        try:
            if self.key_filename:
                key = paramiko.RSAKey.from_private_key_file(self.key_filename)
                transport.connect(username=self.username, pkey=key)
            else:
                transport.connect(username=self.username, password=self.password)

            sftp = paramiko.SFTPClient.from_transport(transport)
            try:
                attrs = sftp.stat(self.path)
                age = time.time() - attrs.st_mtime
                if self.max_age > 0 and age > self.max_age:
                    self._log_error(f"файл устарел ({int(age)} с)")
                    return None
                with sftp.open(self.path, "r") as handle:
                    raw = handle.read()
            finally:
                sftp.close()
        finally:
            transport.close()

        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        data = json.loads(raw)
        return data if isinstance(data, dict) else None

    def _log_error(self, message: str) -> None:
        if message != self._last_error:
            self._last_error = message
            logger.warning("Статус-файл: %s", message)
