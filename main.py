
import os
import logging
import asyncio
import tempfile

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

from yt_dlp import YoutubeDL

# ================= CONFIG =================

BOT_TOKEN = os.getenv("BOT_TOKEN")

CHANNELS = [
    "@Shblood_IT",
    "@PS4K2rdish"
]

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# ==========================================

def join_keyboard():
    keyboard = [
        [
            InlineKeyboardButton(
                "Channel 1",
                url="https://t.me/Shblood_IT"
            )
        ],
        [
            InlineKeyboardButton(
                "Channel 2",
                url="https://t.me/PS4K2rdish"
            )
        ],
        [
            InlineKeyboardButton(
                "🔄 پشکنینەوە",
                callback_data="verify"
            )
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


async def check_membership(user_id, context):
    for channel in CHANNELS:
        try:
            member = await context.bot.get_chat_member(
                chat_id=channel,
                user_id=user_id
            )

            if member.status not in ["member", "administrator", "creator"]:
                return False

        except Exception as error:
            logging.error(
                "Membership check failed for %s: %s",
                channel,
                error
            )
            return None

    return True


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = await check_membership(
        update.effective_user.id,
        context
    )

    if result is True:
        await update.message.reply_text(
            "سڵاو! بەخێربێیت بۆ Shblood Downloader 🔥\n\n"
            "لینکی ڤیدیۆکە بنێرە بۆ دابەزاندن."
        )

    elif result is None:
        await update.message.reply_text(
            "⚠️ کێشە لە پشکنینی کەناڵەکان هەیە.\n"
            "تکایە دواتر هەوڵ بدەرەوە."
        )

    else:
        await update.message.reply_text(
            "بۆ بەکارهێنانی بۆت، دەبێت ئەندامی هەردوو کەناڵ بیت.",
            reply_markup=join_keyboard()
        )


async def verify(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    result = await check_membership(
        query.from_user.id,
        context
    )

    if result is True:
        await query.edit_message_text(
            "✅ پشتڕاستکرایەوە!\n\n"
            "ئێستا لینکی ڤیدیۆکە بنێرە."
        )

    elif result is None:
        await query.answer(
            "⚠️ کێشەی پشکنینی کەناڵەکان هەیە.",
            show_alert=True
        )

    else:
        await query.answer(
            "❌ هێشتا ئەندامی هەردوو کەناڵ نیت!",
            show_alert=True
        )


def download_video(url):
    folder = tempfile.mkdtemp()

    options = {
        "format": "best[height<=720]/best",
        "outtmpl": os.path.join(folder, "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True
    }

    with YoutubeDL(options) as ydl:
        ydl.download([url])

    files = os.listdir(folder)

    if not files:
        raise Exception("Download failed")

    return os.path.join(folder, files[0]), folder


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text.strip()

    result = await check_membership(
        update.effective_user.id,
        context
    )

    if result is not True:
        await update.message.reply_text(
            "تکایە سەرەتا ئەندامی هەردوو کەناڵ ببە.",
            reply_markup=join_keyboard()
        )
        return

    if not url.startswith(("https://", "http://")):
        await update.message.reply_text("⚠️ تکایە لینکێکی دروست بنێرە.")
        return

    message = await update.message.reply_text(
        "⏳ چاوەڕێ بکە، ڤیدیۆکە دادەبەزێنم..."
    )

    folder = None

    try:
        video_path, folder = await asyncio.to_thread(
            download_video, url
        )

        if os.path.getsize(video_path) > 49 * 1024 * 1024:
            await message.edit_text(
                "⚠️ قەبارەی ڤیدیۆکە لە سنووری ناردنی بۆت زیاترە."
            )
            return

        with open(video_path, "rb") as video:
            await update.message.reply_video(
                video=video,
                caption="✅ دابەزاندن تەواو بوو!\nShblood Downloader"
            )

        await message.delete()

    except Exception as error:
        logging.exception("Download error")
        await message.edit_text(
            "❌ دابەزاندن سەرکەوتوو نەبوو.\n"
            "لینکێکی تر تاقی بکەرەوە."
        )

    finally:
        if folder:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)


async def error_handler(update, context):
    logging.exception(
        "Update error",
        exc_info=context.error
    )


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing!")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(verify, pattern="^verify$"))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link)
    )
    app.add_error_handler(error_handler)

    print("Shblood Downloader is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
