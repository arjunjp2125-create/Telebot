import os
import re
import json
import logging
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    ChatMemberHandler,
    filters,
)

# ============================================================
# DreamToPro Telegram Community Bot
# ============================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")
YOUTUBE_CHANNEL_ID = os.getenv("YOUTUBE_CHANNEL_ID", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "@YourAdminUsername")

YOUTUBE_CHANNEL_URL = "https://youtube.com/@dreamtoproo?si=eYmI4y3TJlX-AF_x"
TARGET_SUBSCRIBERS = 65000
TIMEZONE = ZoneInfo("Asia/Kolkata")
STATE_FILE = Path("dream_phone_state.json")

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("dreamtopro-bot")

# URL patterns and unwanted-content keywords.
URL_PATTERN = re.compile(
    r"(https?://|www\.|t\.me/|telegram\.me/|youtube\.com/|youtu\.be/)",
    re.IGNORECASE,
)

UNWANTED_KEYWORDS = [
    "spam",
    "scam",
    "fraud",
    "casino",
    "betting",
    "porn",
    "xxx",
    "hack",
    "hacking",
    "free money",
    "investment",
    "crypto",
    "giveaway",
]


def validate_config() -> None:
    missing = []
    for name, value in {
        "BOT_TOKEN": BOT_TOKEN,
        "YOUTUBE_API_KEY": YOUTUBE_API_KEY,
        "YOUTUBE_CHANNEL_ID": YOUTUBE_CHANNEL_ID,
        "TELEGRAM_CHAT_ID": TELEGRAM_CHAT_ID,
        "ADMIN_USERNAME": ADMIN_USERNAME,
    }.items():
        if not value:
            missing.append(name)

    if missing:
        raise RuntimeError(
            "Missing required environment variables: " + ", ".join(missing)
        )


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        logger.exception("Could not read state file; starting with empty state.")
        return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(
        json.dumps(state, indent=2),
        encoding="utf-8",
    )


def get_subscriber_count() -> int:
    url = "https://www.googleapis.com/youtube/v3/channels"
    params = {
        "part": "statistics",
        "id": YOUTUBE_CHANNEL_ID,
        "key": YOUTUBE_API_KEY,
    }

    response = requests.get(url, params=params, timeout=20)
    response.raise_for_status()
    data = response.json()

    items = data.get("items", [])
    if not items:
        raise RuntimeError("YouTube channel not found. Check YOUTUBE_CHANNEL_ID.")

    return int(items[0]["statistics"]["subscriberCount"])


def calculate_progress(subscribers: int) -> float:
    return (subscribers / TARGET_SUBSCRIBERS) * 100


def progress_bar(subscribers: int, blocks: int = 10) -> str:
    ratio = min(max(subscribers / TARGET_SUBSCRIBERS, 0), 1)
    filled = round(ratio * blocks)
    return "▰" * filled + "▱" * (blocks - filled)


def get_today_growth(current_subscribers: int, state: dict) -> int:
    today = datetime.now(TIMEZONE).date().isoformat()
    baseline = state.get("daily_baseline", {})

    if baseline.get("date") != today:
        # This normally gets created by the midnight job.
        # If the bot starts later in the day, use the current count as
        # the baseline so we don't invent growth.
        state["daily_baseline"] = {
            "date": today,
            "subscribers": current_subscribers,
        }
        save_state(state)
        return 0

    return max(0, current_subscribers - int(baseline["subscribers"]))


def build_daily_message(current_subscribers: int, today_growth: int) -> str:
    percentage = calculate_progress(current_subscribers)
    bar = progress_bar(current_subscribers)

    return (
        "📱 **DREAM PHONE PROGRESS — DAILY UPDATE** 🔥\n\n"
        f"🎯 **Current Progress:** {current_subscribers} Subscribers\n"
        f"📈 **Today’s Growth:** +{today_growth} Subscribers\n\n"
        "🚀 **Road to Dream Phone:**\n"
        f"{bar} **{percentage:.2f}%**\n\n"
        "❤️ Every subscriber brings us one step closer!\n\n"
        "🔔 **Stay connected for daily progress updates!**\n\n"
        "🎬 Support the channel: **Subscribe & Share** 🙌\n\n"
        "📺 **YouTube Channel:**\n"
        f"{YOUTUBE_CHANNEL_URL}"
    )


async def send_daily_update(context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        current = get_subscriber_count()
        state = load_state()
        growth = get_today_growth(current, state)

        await context.bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=build_daily_message(current, growth),
            parse_mode=ParseMode.MARKDOWN,
            disable_web_page_preview=False,
        )
        logger.info("Daily Dream Phone update sent: %s subscribers (+%s)", current, growth)
    except Exception:
        logger.exception("Failed to send daily update")


async def set_midnight_baseline(context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        current = get_subscriber_count()
        state = load_state()
        today = datetime.now(TIMEZONE).date().isoformat()
        state["daily_baseline"] = {
            "date": today,
            "subscribers": current,
        }
        save_state(state)
        logger.info("Daily baseline set: %s subscribers", current)
    except Exception:
        logger.exception("Failed to set midnight baseline")


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 Welcome to the DreamToPro YouTube Community! ❤️\n\n"
        "📺 Daily Dream Phone progress updates\n"
        "🎥 New channel updates\n"
        "⚡ Shorts & video updates\n\n"
        "🔔 Stay connected and support the channel!"
    )


async def update_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        current = get_subscriber_count()
        state = load_state()
        growth = get_today_growth(current, state)

        await update.message.reply_text(
            build_daily_message(current, growth),
            parse_mode=ParseMode.MARKDOWN,
            disable_web_page_preview=False,
        )
    except Exception:
        logger.exception("Manual update failed")
        await update.message.reply_text(
            "❌ Could not fetch the YouTube subscriber count right now."
        )


async def welcome_new_member(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    chat_member = update.chat_member
    if not chat_member:
        return

    old_status = chat_member.old_chat_member.status
    new_status = chat_member.new_chat_member.status

    joined = new_status in {"member", "restricted"} and old_status in {
        "left",
        "kicked",
    }

    if not joined:
        return

    user = chat_member.new_chat_member.user
    mention = f"@{user.username}" if user.username else user.mention_html()

    text = (
        f"👋 **Welcome {mention}!** ❤️\n\n"
        "🎬 Welcome to our **YouTube Channel Community!**\n\n"
        "📢 Here you’ll get:\n"
        "🔥 Latest channel updates\n"
        "🎥 New video notifications\n"
        "⚡ Shorts & video updates\n"
        "📱 Daily Dream Phone Progress\n"
        "🎁 Special announcements\n\n"
        "🔔 **Stay connected & support our channel!**\n\n"
        "❤️ Thanks for joining!"
    )

    try:
        msg = await context.bot.send_message(
            chat_id=chat_member.chat.id,
            text=text,
            parse_mode=ParseMode.MARKDOWN,
        )
        context.job_queue.run_once(
            delete_message_job,
            when=timedelta(hours=1),
            data={
                "chat_id": msg.chat_id,
                "message_id": msg.message_id,
            },
        )
    except Exception:
        logger.exception("Failed to send welcome message")


def contains_unwanted_content(text: str) -> bool:
    lowered = text.lower()

    if URL_PATTERN.search(text):
        return True

    return any(keyword in lowered for keyword in UNWANTED_KEYWORDS)


async def delete_message_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    data = context.job.data
    try:
        await context.bot.delete_message(
            chat_id=data["chat_id"],
            message_id=data["message_id"],
        )
    except Exception:
        logger.debug("Message already deleted or cannot be deleted.")


async def moderate_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    message = update.effective_message
    user = update.effective_user

    if not message or not user:
        return

    # Never moderate bot messages. This protects the bot's own scheduled
    # YouTube channel link.
    if user.is_bot:
        return

    text = message.text or message.caption or ""

    if not text or not contains_unwanted_content(text):
        return

    try:
        await message.delete()
    except Exception:
        logger.exception("Could not delete unwanted message")
        return

    warning = (
        "⚠️ **Message Removed!**\n\n"
        "🚫 Links, spam, promotions and unwanted content are not allowed here.\n\n"
        "📌 Please keep the group related to our YouTube channel and its updates.\n\n"
        "👨‍💻 **For any issue, contact admin:**\n"
        f"{ADMIN_USERNAME}"
    )

    try:
        warning_message = await context.bot.send_message(
            chat_id=message.chat_id,
            text=warning,
            parse_mode=ParseMode.MARKDOWN,
        )

        context.job_queue.run_once(
            delete_message_job,
            when=timedelta(hours=1),
            data={
                "chat_id": warning_message.chat_id,
                "message_id": warning_message.message_id,
            },
        )
    except Exception:
        logger.exception("Could not send moderation warning")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Unhandled Telegram error: %s", context.error)


async def post_init(application: Application) -> None:
    # Establish a baseline if the state file is missing.
    try:
        state = load_state()
        today = datetime.now(TIMEZONE).date().isoformat()

        if state.get("daily_baseline", {}).get("date") != today:
            current = get_subscriber_count()
            state["daily_baseline"] = {
                "date": today,
                "subscribers": current,
            }
            save_state(state)

        logger.info("DreamToPro bot started successfully.")
    except Exception:
        logger.exception("Startup baseline setup failed")


def main() -> None:
    validate_config()

    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("update", update_command))

    application.add_handler(
        ChatMemberHandler(
            welcome_new_member,
            ChatMemberHandler.CHAT_MEMBER,
        )
    )

    application.add_handler(
        MessageHandler(
            filters.ALL & ~filters.COMMAND,
            moderate_message,
        )
    )

    application.add_error_handler(error_handler)

    # 00:00 IST baseline
    application.job_queue.run_daily(
        set_midnight_baseline,
        time=time(hour=0, minute=0, tzinfo=TIMEZONE),
        name="midnight-baseline",
    )

    # 06:00 IST daily update
    application.job_queue.run_daily(
        send_daily_update,
        time=time(hour=6, minute=0, tzinfo=TIMEZONE),
        name="morning-update",
    )

    # 18:00 IST daily update
    application.job_queue.run_daily(
        send_daily_update,
        time=time(hour=18, minute=0, tzinfo=TIMEZONE),
        name="evening-update",
    )

    logger.info("Starting Telegram polling...")
    application.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
