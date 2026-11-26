import asyncio
import logging
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatMemberStatus
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)
import yt_dlp

# =========================
# SHBLOOD DOWNLOADER CONFIG
# =========================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

CHANNELS = [
    "@Shblood_IT1",
    "@PS4K2rdish1",
]

MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "49"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
DOWNLOAD_TIMEOUT = int(os.getenv("DOWNLOAD_TIMEOUT", "1800"))
TEMP_DIR = Path(os.getenv("TEMP_DIR", "/tmp/shblood_downloads"))
TEMP_DIR.mkdir(parents=True, exist_ok=True)

BRAND_CAPTION = "ShbloodTeam\n@Shblood_IT1"

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("shblood-downloader")

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)


def membership_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 جۆینی چەناڵی یەکەم", url="https://t.me/Shblood_IT1")],
        [InlineKeyboardButton("📢 جۆینی چەناڵی دووەم", url="https://t.me/PS4K2rdish1")],
        [InlineKeyboardButton("✅ پشکنینەوە", callback_data="check_membership")],
    ])


async def is_member(bot, user_id: int, channel: str) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=channel, user_id=user_id)
        return member.status in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        )
    except Exception as exc:
        logger.warning("Membership check failed for %s: %s", channel, exc)
        return False


async def joined_both(bot, user_id: int) -> bool:
    results = await asyncio.gather(
        *(is_member(bot, user_id, channel) for channel in CHANNELS)
    )
    return all(results)


async def show_join_required(message):
    await message.reply_text(
        "بۆ بەکارهێنانی بۆتەکە، سەرەتا جۆینی هەردوو چەناڵەکە بکە، "
        "پاشان دوگمەی پشکنینەوە دابگرە.",
        reply_markup=membership_keyboard(),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    if not await joined_both(context.bot, user.id):
        await show_join_required(update.effective_message)
        return

    await update.effective_message.reply_text(
        "سڵاو! بەخێربێیت بۆ بۆتی دابەزاندنی ShbloodTeam 🔥\n\n"
        "لینکی ڤیدیۆ یان وێنەی سۆشیال میدیا بنێرە.\n"
        "پشتیوانی لە لینکە گشتییە پشتگیریکراوەکان و لینکە ڕاستەوخۆکانی "
        "ڤیدیۆ/وێنە دەکەین."
    )


async def check_membership(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if await joined_both(context.bot, query.from_user.id):
        await query.answer()
        await query.edit_message_text(
            "✅ جۆینەکەت پشتڕاست کرایەوە!\n\n"
            "ئێستا لینکی ڤیدیۆ یان وێنە بنێرە."
        )
    else:
        await query.answer(
            "هێشتا جۆینی هەردوو چەناڵەکەت تەواو نەکردووە.",
            show_alert=True,
        )


def safe_filename(path: Path) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", path.name)
    return name[:120] or "shblood_media"


def download_with_ytdlp(url: str, folder: Path) -> Path:
    opts = {
        "outtmpl": str(folder / "%(title).80s_%(id)s.%(ext)s"),
        "format": "best[ext=mp4]/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 2,
        "fragment_retries": 2,
        "socket_timeout": 30,
        "max_filesize": MAX_FILE_SIZE_BYTES,
        "merge_output_format": "mp4",
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        requested = info.get("requested_downloads") or []
        candidates = []
        for item in requested:
            filename = item.get("filepath") or item.get("_filename")
            if filename:
                candidates.append(Path(filename))
        if info.get("_filename"):
            candidates.append(Path(info["_filename"]))

        # Find the newest completed media file in the dedicated temp folder.
        files = [p for p in folder.iterdir() if p.is_file() and not p.name.endswith(".part")]
        if candidates:
            for candidate in candidates:
                if candidate.exists() and candidate.is_file():
                    return candidate
        if files:
            return max(files, key=lambda p: p.stat().st_mtime)
        raise RuntimeError("هیچ فایلێکی دابەزێنراو نەدۆزرایەوە.")


def download_direct(url: str, folder: Path) -> Path:
    import urllib.request

    parsed = urlparse(url)
    suffix = Path(parsed.path).suffix.lower()
    if suffix not in {".mp4", ".mov", ".m4v", ".webm", ".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        raise RuntimeError("ئەم لینکە لینکێکی ڕاستەوخۆی میدیا نییە.")
    target = folder / ("media" + suffix)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 ShbloodDownloader/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response, open(target, "wb") as out:
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) > MAX_FILE_SIZE_BYTES:
            raise RuntimeError(f"قەبارەی فایل زۆرە. سنووری ئێستا {MAX_FILE_SIZE_MB}MB ـە.")
        total = 0
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_FILE_SIZE_BYTES:
                raise RuntimeError(f"قەبارەی فایل لە {MAX_FILE_SIZE_MB}MB زیاترە.")
            out.write(chunk)
    return target


def download_media(url: str, folder: Path) -> Path:
    # Direct media files are fetched as-is; other supported public links use yt-dlp.
    try:
        return download_direct(url, folder)
    except Exception as direct_error:
        logger.info("Direct download path not used: %s", direct_error)
    return download_with_ytdlp(url, folder)


async def send_downloaded_media(message, file_path: Path):
    size = file_path.stat().st_size
    if size > MAX_FILE_SIZE_BYTES:
        raise RuntimeError(
            f"فایلەکە {size / (1024 * 1024):.1f}MB ـە؛ "
            f"سنووری ناردنی ئەم بۆتە {MAX_FILE_SIZE_MB}MB ـە."
        )

    name = file_path.name.lower()
    with file_path.open("rb") as media:
        if name.endswith((".jpg", ".jpeg", ".png", ".webp")):
            await message.reply_photo(photo=media, caption=BRAND_CAPTION)
        elif name.endswith(".gif"):
            await message.reply_animation(animation=media, caption=BRAND_CAPTION)
        else:
            await message.reply_video(
                video=media,
                caption=BRAND_CAPTION,
                supports_streaming=True,
                read_timeout=120,
                write_timeout=120,
                connect_timeout=30,
            )


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user
    if not message or not user or not message.text:
        return

    if not await joined_both(context.bot, user.id):
        await show_join_required(message)
        return

    match = URL_RE.search(message.text.strip())
    if not match:
        await message.reply_text("تکایە لینکێکی دروست بنێرە.")
        return

    url = match.group(0).rstrip(".,،!؟)")
    status = await message.reply_text("چاوەڕوان بە… 🔥")

    workdir = Path(tempfile.mkdtemp(prefix="shblood_", dir=TEMP_DIR))
    try:
        # Downloading runs outside the async event loop.
        file_path = await asyncio.wait_for(
            asyncio.to_thread(download_media, url, workdir),
            timeout=DOWNLOAD_TIMEOUT,
        )

        if not file_path.exists():
            raise RuntimeError("فایلەکە دابەزێنراوە بەڵام نەدۆزرایەوە.")

        # The requested four-second delay happens after processing, before delivery.
        await asyncio.sleep(4)
        await send_downloaded_media(message, file_path)

        try:
            await status.edit_text("ڤیدیۆکە نێردرا ✅")
        except Exception:
            pass

    except asyncio.TimeoutError:
        await status.edit_text("کاتی دابەزاندن تەواو بوو. تکایە دووبارە هەوڵ بدە.")
    except Exception as exc:
        logger.exception("Download failed")
        error_text = str(exc)
        if len(error_text) > 700:
            error_text = error_text[:700] + "…"
        await status.edit_text(
            "❌ دابەزاندن سەرکەوتوو نەبوو.\n"
            "هۆکار: " + error_text
        )
    finally:
        # Remove temporary downloads to avoid filling Railway storage.
        try:
            for item in workdir.iterdir():
                if item.is_file():
                    item.unlink(missing_ok=True)
            workdir.rmdir()
        except Exception:
            logger.warning("Could not fully clean temp folder: %s", workdir)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "لینکی گشتیی ڤیدیۆ یان وێنە بنێرە.\n"
        "تێبینی: لینکە تایبەتەکان، DRM، و هەندێک لینک پشتگیری ناکرێن."
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Unhandled bot error", exc_info=context.error)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN لە Environment Variables دانەنراوە.")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(check_membership, pattern="^check_membership$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))
    app.add_error_handler(error_handler)

    logger.info("SHBLOOD DOWNLOADER BOT is starting...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
