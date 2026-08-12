import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path

import yt_dlp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

URL_PATTERN = re.compile(
    r"(https?://)?(www\.)?"
    r"(vm\.tiktok\.com|vt\.tiktok\.com|tiktok\.com|instagram\.com)/[^\s]+",
    re.IGNORECASE,
)

MAX_TELEGRAM_FILE_SIZE = 50 * 1024 * 1024

DOWNLOAD_SEMAPHORE = asyncio.Semaphore(3)


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "Привет! Пришли ссылку на видео из TikTok или Instagram — "
        "я скачаю его без водяного знака и пришлю сюда в хорошем качестве.")


@dp.message(F.text)
async def handle_link(message: Message) -> None:
    match = URL_PATTERN.search(message.text or "")
    if not match:
        await message.answer(
            "Не вижу ссылку на TikTok или Instagram. Пришли, пожалуйста, ссылку на видео.")
        return

    url = match.group(0)
    status_msg = await message.answer("Скачиваю видео, подожди немного...")

    try:
        async with DOWNLOAD_SEMAPHORE:
            file_path = await download_video(url)
    except Exception as e:
        logger.exception("Ошибка скачивания %s: %s", url, e)
        await status_msg.edit_text(
            "Не получилось скачать видео. Возможно, ссылка недоступна, аккаунт приватный или видео было удалено.")
        return

    try:
        size = os.path.getsize(file_path)
        if size > MAX_TELEGRAM_FILE_SIZE:
            await status_msg.edit_text(
                "Видео скачалось, но весит больше 50 МБ — столько обычный Telegram-бот отправить не может.")
            return

        await status_msg.delete()
        await message.answer_video(FSInputFile(file_path))
    finally:
        try:
            os.remove(file_path)
            os.rmdir(os.path.dirname(file_path))
        except OSError:
            pass


async def download_video(url: str) -> str:
    tmp_dir = tempfile.mkdtemp(prefix="tgbot_")
    out_template = str(Path(tmp_dir) / "%(id)s.%(ext)s")

    ydl_opts = {
        "outtmpl": out_template,
        "format": "best[ext=mp4]/best",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "restrictfilenames": True,
    }

    loop = asyncio.get_running_loop()

    def _download() -> str:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            return ydl.prepare_filename(info)

    return await loop.run_in_executor(None, _download)


async def main() -> None:
    logger.info("Бот запускается...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
