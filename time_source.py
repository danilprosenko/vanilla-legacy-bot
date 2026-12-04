import logging
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional
from zoneinfo import ZoneInfo

import aiohttp

logger = logging.getLogger(__name__)

# Источники только для получения текущего времени.
# Если один недоступен — пробуем следующий.
TIME_URLS = (
    "https://www.google.com/generate_204",
    "https://www.cloudflare.com/cdn-cgi/trace",
)


class TimeSource:
    """Текущее время по данным из интернета, с откатом на системное."""

    def __init__(self, timezone_name: str = "Europe/Moscow", refresh_seconds: int = 600):
        self.timezone = ZoneInfo(timezone_name)
        self.refresh_seconds = refresh_seconds
        self.offset = 0.0
        self.last_refresh = 0.0
        self._last_error: Optional[str] = None

    async def now(self) -> datetime:
        if time.monotonic() - self.last_refresh >= self.refresh_seconds:
            await self._refresh()
        return datetime.fromtimestamp(time.time() + self.offset, tz=self.timezone)

    async def _refresh(self) -> None:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for url in TIME_URLS:
                try:
                    async with session.get(url, allow_redirects=True) as response:
                        date_header = response.headers.get("Date")
                        if date_header:
                            server_time = parsedate_to_datetime(date_header)
                            if server_time.tzinfo is None:
                                server_time = server_time.replace(tzinfo=timezone.utc)
                            self.offset = server_time.timestamp() - time.time()
                            self.last_refresh = time.monotonic()
                            self._last_error = None
                            return
                except Exception as exc:
                    self._last_error = f"{url}: {exc}"
                    continue

        self.last_refresh = time.monotonic()
        if self._last_error:
            logger.warning("Не удалось получить время из интернета, используется системное: %s", self._last_error)
