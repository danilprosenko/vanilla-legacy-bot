import logging
from typing import Any, Optional

import a2s

from status_file import StatusFileReader

try:
    import dayzquery
except ImportError:  # модуль ставится отдельно: pip install dayzquery
    dayzquery = None

logger = logging.getLogger(__name__)


class ServerOnline:
    """Результат опроса сервера."""

    def __init__(
        self,
        current_players: int,
        max_players: int,
        server_time: str,
        queue_size: int,
        queue_active: bool,
        online: bool,
        restart_seconds: Optional[int] = None,
        game_time: Optional[str] = None,
        game_date: Optional[str] = None,
    ):
        self.current_players = current_players
        self.max_players = max_players
        self.server_time = server_time
        self.queue_size = queue_size
        self.queue_active = queue_active
        self.online = online
        self.restart_seconds = restart_seconds
        self.game_time = game_time or server_time
        self.game_date = game_date or ""


def _text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _raw_rules(address, timeout: float) -> dict[str, str]:
    """Стандартные A2S rules; DayZ кладёт туда time/timeLeft/description."""
    try:
        raw = a2s.rules(address, timeout=timeout, encoding=None)
    except TypeError:
        raw = a2s.rules(address, timeout=timeout)
    result = {}
    for key, value in raw.items():
        try:
            result[_text(key)] = _text(value)
        except Exception:
            continue
    return result


def _parse_int(value: Any) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


class A2SProvider:
    """Опрос DayZ-сервера по Valve A2S + статус-файл мода."""

    def __init__(self) -> None:
        self._status_reader: Optional[StatusFileReader] = None

    def _read_status(self, server_config) -> Optional[dict[str, Any]]:
        cfg = server_config.get("statusFile") or {}
        if not cfg:
            return None
        if str(cfg.get("mode", "sftp")).lower() in ("off", "disabled", "none"):
            return None
        if self._status_reader is None:
            self._status_reader = StatusFileReader(cfg)
        return self._status_reader.read()

    def get_server_online(self, server_config):
        address = (server_config["ip"], int(server_config["steamQueryPort"]))
        timeout = float(server_config.get("queryTimeout", 5.0))

        try:
            info = a2s.info(address, timeout=timeout)
        except Exception as exc:
            logger.error(
                "Сервер недоступен (%s:%s): %s",
                server_config["ip"],
                server_config["steamQueryPort"],
                exc,
            )
            return ServerOnline(0, 0, "", 0, False, False)

        server_time = ""
        queue_size = 0
        restart_seconds = None

        try:
            raw = _raw_rules(address, timeout)
            server_time = (
                raw.get("time")
                or raw.get("dayz_time")
                or raw.get("serverTime")
                or server_time
            )

            for key in ("queue", "queue_size", "dayz_queue_size", "players_queue"):
                parsed = _parse_int(raw.get(key))
                if parsed is not None:
                    queue_size = max(0, parsed)
                    break

            # timeLeft в DayZ обычно в минутах, но некоторые сборки отдают секунды.
            raw_time_left = raw.get("timeLeft") or raw.get("time_left")
            if raw_time_left is not None:
                value = _parse_int(raw_time_left)
                if value is not None and value >= 0:
                    restart_seconds = value * 60 if value <= 24 * 60 else value
        except Exception as exc:
            logger.debug("Не удалось прочитать A2S rules: %s", exc)

        if dayzquery is not None:
            try:
                dz = dayzquery.dayz_rules(address, timeout=timeout)
                value = _parse_int(getattr(dz, "time_left", None))
                if value is not None and value >= 0:
                    # dayzquery отдаёт time_left в минутах.
                    restart_seconds = value * 60 if value <= 24 * 60 else value
            except Exception as exc:
                logger.debug("Не удалось прочитать dayzquery: %s", exc)

        # Игровое время берём из файла, который пишет серверный скрипт.
        game_time = server_time
        game_date = ""
        status = self._read_status(server_config)
        if status:
            value = str(status.get("time") or "").strip()
            if value:
                game_time = value
            game_date = str(status.get("date") or "").strip()

        return ServerOnline(
            current_players=info.player_count,
            max_players=info.max_players,
            server_time=server_time,
            queue_size=queue_size,
            queue_active=queue_size > 0,
            online=True,
            restart_seconds=restart_seconds,
            game_time=game_time,
            game_date=game_date,
        )


def get_provider(provider_type):
    providers = {"A2S": A2SProvider()}
    return providers.get(str(provider_type).upper(), A2SProvider())
