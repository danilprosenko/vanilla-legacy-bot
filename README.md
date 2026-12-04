# VANILLA LEGACY — DayZ Discord bot

Показывает в статусе Discord четыре информационных блока **по очереди**:

1. игроки и очередь;
2. игровое время сервера;
3. время до ближайшего рестарта;
4. дата прошлого вайпа.

Каждый блок выводится без префикса. Если нужно вернуть название сервера —
поставь `"showServerName": true` в `status`.

## Установка

```powershell
cd "D:\rabota\bot ds"
python -m pip install -r requirements.txt
```

Токен Discord:

```powershell
$env:DISCORD_TOKEN = "ваш_токен"
python bot.py
```

Либо впиши токен в `OnlineBot_Config.json` → `discord.token`.

## Игровое время: серверный скрипт

В `init.c` добавлен `StatusFileWriter` — он каждые 5 секунд пишет
`$profile:VANILLA_LEGACY/VANILLA_LEGACY_STATUS.json`:

```json
{"time":"14:35","date":"2026-12-04","players":12}
```

Это серверный код, клиентские моды не нужны. Если файл не появляется —
добавь в параметры запуска сервера `-scrAllowFileWrite`.

## Как подключиться по SFTP (Pterodactyl)

1. Открой панель хостинга → свой сервер → **Settings / SFTP Details**
   (в некоторых панелях — **SFTP Settings**).
2. Там будут:
   - **Server Address** — хост (может отличаться от игрового IP);
   - **Port** — обычно `2022`;
   - **Username** — логин панели + точка + 8-символьный ID сервера,
     например `admin.1a2b3c4d`;
   - **Password** — пароль от панели (или SSH-ключ, если добавлен).
3. Проверь вход в WinSCP/FileZilla или из PowerShell:

```powershell
sftp -P 2022 admin.1a2b3c4d@45.11.18.95
```

Внутри SFTP ты попадаешь в корень сервера; нужный файл — `profiles/VANILLA_LEGACY/VANILLA_LEGACY_STATUS.json`.

## Как бот читает файл

В `OnlineBot_Config.json` → `server.statusFile`:

```json
"statusFile": {
  "mode": "sftp",
  "host": "45.11.18.95",
  "port": 2022,
  "username": "admin.1a2b3c4d",
  "password": "",
  "passwordEnv": "DAYZ_SFTP_PASSWORD",
  "path": "profiles/VANILLA_LEGACY/VANILLA_LEGACY_STATUS.json",
  "timeoutSeconds": 5,
  "maxAgeSeconds": 60,
  "cacheSeconds": 10
}
```

- `username` — строка из SFTP Details (не `container`).
- Пароль лучше задать переменной окружения `DAYZ_SFTP_PASSWORD` на машине бота.
- `mode: "local"` — если бот на той же машине, что и сервер.
- `mode: "off"` — не читать файл, показывать время из A2S (обычно `—`).

Проверка без запуска всего бота:

```powershell
$env:DAYZ_SFTP_PASSWORD = "пароль"
python test_sftp.py
```

## Настройки

### Сервер

```json
"server": {
  "ip": "45.11.18.95",
  "port": 16122,
  "steamQueryPort": 16008,
  "onlineProvider": "A2S",
  "queryTimeout": 5.0
}
```

`steamQueryPort` — Steam Query порт, не игровой.

### Блоки

```json
"status": {
  "blockSeconds": 15,
  "playersBlock": "${emoji.player} ${online} / ${max}${status.queueBlock}",
  "queueBlock": "${emoji.queue} Очередь: ${queue}",
  "timeBlock": "🕒 Время на сервере: ${time}",
  "restartBlock": "⏳ До следующего рестарта: ${restart}",
  "restartWarningBlock": "⚠️ Следующий рестарт через: ${restart}",
  "wipeBlock": "🧹 Прошлый вайп: ${wipe}"
}
```

`blockSeconds` — сколько секунд показывается один блок (по умолчанию 15).
Порядок блоков фиксированный: игроки → время → рестарт → вайп.

### Рестарты

```json
"restart": {
  "enabled": true,
  "times": ["20:00", "00:00", "04:00", "08:00", "12:00", "16:00"],
  "warningMinutes": 10
}
```

Время берётся из интернета (HTTP-заголовок `Date`), с откатом на системное;
часовой пояс — `timezone` (`Europe/Moscow`).

### Вайп

```json
"wipe": {
  "lastWipe": "2026-11-01T00:00:00+03:00",
  "intervalDays": 30
}
```

Поставь реальную дату последнего вайпа.

## Команды

- `/status` — эмбед со всеми четырьмя блоками;
- `/wipe` — дата прошлого вайпа.

## Очередь

Бот читает очередь из A2S rules, если сервер её публикует. Если не публикует —
будет `0`; реальную очередь DayZ через A2S/скрипты отдать не всегда можно.

## Файлы

- `bot.py` — Discord-клиент, обновление статуса и команды;
- `status.py` — четыре блока, рестарт, вайп;
- `providers.py` — A2S + чтение статус-файла;
- `status_file.py` — чтение файла по SFTP/локально;
- `time_source.py` — время из интернета;
- `OnlineBot_Config.json` — настройки.
