"""Быстрая проверка SFTP и статус-файла.

Запуск:
    python test_sftp.py
"""

import json
import logging
from pathlib import Path

from env_loader import load_env
from status_file import StatusFileReader

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

CONFIG = Path(__file__).resolve().parent / "OnlineBot_Config.json"
load_env(Path(__file__).resolve().parent / "bot.env")


def main() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    status_file = config["instances"][0]["server"].get("statusFile") or {}

    print("Проверяю:", status_file.get("host"), status_file.get("port"), status_file.get("path"))
    print("Пользователь:", status_file.get("username") or "(не задан)")

    data = StatusFileReader(status_file).read()
    if data:
        print("OK:", data)
    else:
        print("Не удалось прочитать файл — смотри сообщения выше.")


if __name__ == "__main__":
    main()
