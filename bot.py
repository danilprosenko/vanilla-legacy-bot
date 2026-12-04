import asyncio
import json
import logging
import os
from pathlib import Path

import discord
from discord.ext import commands, tasks

from providers import get_provider
from status import build_presence, build_status_fields, server_name
from time_source import TimeSource
from env_loader import load_env

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("dayz-bot")
BOT_VERSION = "1.3-blocks"
logger.info("dayz-bot %s", BOT_VERSION)

BASE_DIR = Path(__file__).resolve().parent
load_env(BASE_DIR / "bot.env")

CONFIG_PATH = Path(os.environ.get("DAYZ_BOT_CONFIG", BASE_DIR / "OnlineBot_Config.json"))
if not CONFIG_PATH.is_absolute():
    CONFIG_PATH = BASE_DIR / CONFIG_PATH

with CONFIG_PATH.open("r", encoding="utf-8") as f:
    config = json.load(f)

instances = config.get("instances") or []
if not instances:
    raise ValueError(f"В {CONFIG_PATH} нет ни одного instance")

instance = instances[0]
server_config = instance["server"]
discord_config = instance.get("discord", {})
status_config = instance.get("status", {})
emojis = instance.get("emojis", {})
interval = max(5, int(instance.get("updater", {}).get("intervalSeconds", 30)))
alternate_seconds = max(5, int(status_config.get("alternateSeconds", 15)))

TOKEN = os.environ.get("DISCORD_TOKEN") or discord_config.get("token")
if not TOKEN:
    raise ValueError(
        "Не задан токен Discord. Укажите DISCORD_TOKEN в окружении "
        f"или discord.token в {CONFIG_PATH.name}"
    )

provider = get_provider(server_config.get("onlineProvider", "A2S"))
time_source = TimeSource(instance.get("timezone", "Europe/Moscow"))

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


def get_activity(text: str) -> discord.Activity:
    activity_type = str(status_config.get("activityType", "PLAYING")).upper()
    if activity_type == "LISTENING":
        return discord.Activity(type=discord.ActivityType.listening, name=text)
    if activity_type == "WATCHING":
        return discord.Activity(type=discord.ActivityType.watching, name=text)
    if activity_type == "COMPETING":
        return discord.Activity(type=discord.ActivityType.competing, name=text)
    return discord.Game(name=text)


async def fetch_server():
    return await asyncio.to_thread(provider.get_server_online, server_config)


class Phase:
    def __init__(self) -> None:
        self.value = 0

    def tick(self, seconds: int) -> int:
        self.value += seconds
        return self.value


phase = Phase()


@tasks.loop(seconds=interval)
async def update_status():
    try:
        server = await fetch_server()
        now = await time_source.now()
        text = build_presence(server, instance, phase.value, now)
        phase.tick(interval)
        await bot.change_presence(activity=get_activity(text))
        logger.info("Статус: %s", text)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Ошибка обновления статуса")


@update_status.before_loop
async def before_update_status():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    logger.info("Бот подключён как %s (id=%s)", bot.user, bot.user.id)
    try:
        synced = await bot.tree.sync()
        logger.info("Синхронизировано команд: %s", len(synced))
    except Exception:
        logger.exception("Не удалось синхронизировать slash-команды")

    if not update_status.is_running():
        update_status.start()


@bot.tree.command(name="status", description="Показать текущий статус DayZ-сервера")
async def status_command(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    try:
        server = await fetch_server()
        now = await time_source.now()

        embed = discord.Embed(
            title=server_name(instance),
            color=discord.Color.from_rgb(187, 10, 30),
        )
        for label, value in build_status_fields(server, instance, now):
            embed.add_field(name=label, value=value or "—", inline=False)
        embed.timestamp = now
        embed.set_footer(text=f"{BOT_VERSION}")

        await interaction.followup.send(embed=embed, ephemeral=True)
    except Exception:
        logger.exception("Ошибка команды /status")
        await interaction.followup.send("Не удалось получить статус сервера.", ephemeral=True)


@bot.tree.command(name="wipe", description="Показать дату прошлого вайпа")
async def wipe_command(interaction: discord.Interaction):
    from status import wipe_label

    now = await time_source.now()
    text = wipe_label(now, instance)
    await interaction.response.send_message(f"🧹 Прошлый вайп: {text}", ephemeral=True)


def main() -> None:
    bot.run(TOKEN)


if __name__ == "__main__":
    main()
