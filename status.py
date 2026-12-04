"""Формирование текста статуса DayZ-бота."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

MAX_PRESENCE = 128


def _tz(cfg: dict[str, Any]) -> ZoneInfo:
    name = str(cfg.get("timezone") or "Europe/Moscow")
    try:
        return ZoneInfo(name)
    except Exception:
        try:
            return ZoneInfo("Europe/Moscow")
        except Exception:
            # Windows без пакета tzdata — фиксированный московский offset.
            return timezone(timedelta(hours=3))


def _status(cfg: dict[str, Any]) -> dict[str, Any]:
    return cfg.get("status") or {}


def server_name(cfg: dict[str, Any]) -> str:
    return str(cfg.get("serverName") or _status(cfg).get("serverName") or "DayZ")


def next_restart(now: datetime, cfg: dict[str, Any]) -> Optional[datetime]:
    """Ближайший рестарт по расписанию."""
    restart = cfg.get("restart") or {}
    if restart.get("enabled") is False:
        return None

    times = restart.get("times") or []
    candidates: list[datetime] = []
    for item in times:
        try:
            hh, mm = str(item).split(":", 1)
            t = time(int(hh), int(mm))
        except (ValueError, TypeError):
            continue
        candidate = datetime.combine(now.date(), t, tzinfo=now.tzinfo)
        if candidate <= now:
            candidate += timedelta(days=1)
        candidates.append(candidate)

    return min(candidates) if candidates else None


def format_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{days}д {hours:02d}:{minutes:02d}"
    return f"{hours:02d}:{minutes:02d}"


def wipe_label(now: datetime, cfg: dict[str, Any]) -> str:
    raw = (cfg.get("wipe") or {}).get("lastWipe") or ""
    if not raw:
        return "не задан"
    try:
        last = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return "не задан"
    if last.tzinfo is None:
        last = last.replace(tzinfo=now.tzinfo)

    days = max(0, int((now - last).total_seconds() // 86400))
    if days == 0:
        age = "сегодня"
    elif days == 1:
        age = "1 день назад"
    else:
        age = f"{days} дн. назад"
    return f"{last.strftime('%d.%m.%Y')} ({age})"


def _render(template: str, values: dict[str, str]) -> str:
    result = template
    for key, value in values.items():
        result = result.replace("${" + key + "}", value)
    return result


def _players_text(server: Any, cfg: dict[str, Any]) -> str:
    status = _status(cfg)
    emojis = cfg.get("emojis") or {}

    online = getattr(server, "current_players", 0)
    maximum = getattr(server, "max_players", 0)
    queue_size = getattr(server, "queue_size", 0)

    queue = ""
    if getattr(server, "queue_active", False) or status.get("showQueueIfNotActive", True):
        queue = _render(
            status.get("queueBlock", "${emoji.queue} Очередь: ${queue}"),
            {
                "queue": str(queue_size),
                "emoji.queue": emojis.get("queue", ""),
            },
        ).strip()

    return _render(
        status.get("playersBlock", "${emoji.player} ${online} / ${max}${status.queueBlock}"),
        {
            "emoji.player": emojis.get("player", ""),
            "online": str(online),
            "max": str(maximum),
            "queue": str(queue_size),
            "status.queueBlock": f" {queue}" if queue else "",
        },
    ).strip()


def _players_value(server: Any, cfg: dict[str, Any]) -> str:
    status = _status(cfg)
    online = getattr(server, "current_players", 0)
    maximum = getattr(server, "max_players", 0)
    queue_size = getattr(server, "queue_size", 0)

    parts = [f"{online} / {maximum}"]
    if getattr(server, "queue_active", False) or status.get("showQueueIfNotActive", True):
        parts.append(f"Очередь: {queue_size}")
    return " • ".join(parts)


def _restart_value(server: Any, cfg: dict[str, Any], now: datetime) -> str:
    restart_at = next_restart(now, cfg)
    if not restart_at:
        return "—"
    return format_duration((restart_at - now).total_seconds())


def _time_text(server: Any) -> str:
    value = str(getattr(server, "game_time", "") or "").strip()
    return value or "—"


def _restart_text(server: Any, cfg: dict[str, Any], now: datetime) -> str:
    restart_at = next_restart(now, cfg)
    if not restart_at:
        return ""

    seconds = (restart_at - now).total_seconds()
    warning_min = int((cfg.get("restart") or {}).get("warningMinutes", 10))
    key = "restartWarningBlock" if seconds <= warning_min * 60 else "restartBlock"
    return _render(
        _status(cfg).get(key, "⏳ До следующего рестарта: ${restart}"),
        {"restart": format_duration(seconds)},
    ).strip()


def _wipe_text(cfg: dict[str, Any], now: datetime) -> str:
    return _render(
        _status(cfg).get("wipeBlock", "🧹 Прошлый вайп: ${wipe}"),
        {"wipe": wipe_label(now, cfg)},
    ).strip()


def _prefix(cfg: dict[str, Any], text: str) -> str:
    """Префикс с названием сервера — только если включён showServerName."""
    if not _status(cfg).get("showServerName", False):
        return text
    name = server_name(cfg)
    return f"{name} | {text}" if name else text


def build_blocks(server: Any, cfg: dict[str, Any], now: Optional[datetime] = None) -> list[str]:
    """Четыре информационных блока в нужном порядке."""
    now = now or datetime.now(_tz(cfg))
    if now.tzinfo is None:
        now = now.replace(tzinfo=_tz(cfg))

    if not getattr(server, "online", False):
        return [_prefix(cfg, _status(cfg).get("serverOfflineMessage", "🔴 Сервер офлайн"))]

    blocks = [
        _players_text(server, cfg),
        _render(
            _status(cfg).get("timeBlock", "🕒 Время на сервере: ${time}"),
            {"time": _time_text(server)},
        ).strip(),
        _restart_text(server, cfg, now),
        _wipe_text(cfg, now),
    ]
    return [_prefix(cfg, block) for block in blocks if block]


def build_presence(
    server: Any,
    cfg: dict[str, Any],
    phase: int = 0,
    now: Optional[datetime] = None,
) -> str:
    """Один из блоков для статуса Discord, смена по phase."""
    blocks = build_blocks(server, cfg, now)
    if not blocks:
        blocks = [_prefix(cfg, _status(cfg).get("serverOfflineMessage", "🔴 Сервер офлайн"))]

    block_seconds = max(1, int(_status(cfg).get("blockSeconds", 15)))
    index = (max(0, int(phase)) // block_seconds) % len(blocks)
    text = blocks[index]
    if len(text) > MAX_PRESENCE:
        text = text[: MAX_PRESENCE - 1].rstrip() + "…"
    return text


def build_status_fields(
    server: Any,
    cfg: dict[str, Any],
    now: Optional[datetime] = None,
) -> list[tuple[str, str]]:
    """Все четыре блока для /status."""
    now = now or datetime.now(_tz(cfg))
    if now.tzinfo is None:
        now = now.replace(tzinfo=_tz(cfg))

    if not getattr(server, "online", False):
        return [("Статус", _status(cfg).get("serverOfflineMessage", "🔴 Сервер офлайн"))]

    return [
        ("Игроки", _players_value(server, cfg)),
        ("Время на сервере", _time_text(server)),
        ("До рестарта", _restart_value(server, cfg, now)),
        ("Прошлый вайп", wipe_label(now, cfg)),
    ]
