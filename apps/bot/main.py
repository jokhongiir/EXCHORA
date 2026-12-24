import asyncio
import os
from pathlib import Path
from urllib.parse import urlparse

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.filters import CommandStart, Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp, Message, WebAppInfo
from dotenv import load_dotenv
import httpx


load_dotenv(Path(__file__).resolve().parents[2] / ".env")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
MINI_APP_URL = os.getenv("MINI_APP_URL", "")
SUPPORT_URL = os.getenv("SUPPORT_URL", "")
API_URL = os.getenv("EXCHORA_API_URL", "http://localhost:8000")
dp = Dispatcher()


def app_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="EXCHORA’ni ochish", web_app=WebAppInfo(url=MINI_APP_URL))
    ]])


@dp.message(CommandStart())
async def start(message: Message):
    rows = app_keyboard().inline_keyboard
    if SUPPORT_URL:
        rows.append([InlineKeyboardButton(text="Поддержка", url=SUPPORT_URL)])
    await message.answer(
        "Здравствуйте! Это EXCHORA — сервис заявок на обмен валют.\n\n"
        "Курс и итоговую сумму вы увидите в приложении. Каждую заявку проверяет оператор.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.message(Command("help"))
async def help_message(message: Message):
    await message.answer("Чтобы начать обмен, отправьте /start и откройте EXCHORA. По вопросам обратитесь в поддержку.")


@dp.message(Command("rates"))
async def rates_message(message: Message):
    try:
        async with httpx.AsyncClient(base_url=API_URL.rstrip("/"), timeout=8) as client:
            response = await client.get("/api/v1/rates")
            response.raise_for_status()
            rates = response.json()
        active = [rate for rate in rates if rate["is_active"]]
        if not active:
            await message.answer("Сейчас нет доступных направлений обмена.")
            return
        lines = ["Актуальные направления EXCHORA:"]
        lines.extend(f"• 1 {rate['from_code']} → {rate['rate']} {rate['to_code']}" for rate in active)
        await message.answer("\n".join(lines))
    except (httpx.HTTPError, ValueError, KeyError):
        await message.answer("Не удалось загрузить курсы. Попробуйте позже.")


async def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing. Add it to the project .env file.")
    parsed_url = urlparse(MINI_APP_URL)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise RuntimeError("MINI_APP_URL must be a public HTTPS URL, for example https://your-app.vercel.app/")
    bot = Bot(TOKEN)
    try:
        me = await bot.get_me()
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="EXCHORA", web_app=WebAppInfo(url=MINI_APP_URL)))
        print(f"EXCHORA bot connected as @{me.username or me.id}; Mini App menu configured")
        await dp.start_polling(bot)
    except TelegramUnauthorizedError:
        raise RuntimeError("Telegram rejected TELEGRAM_BOT_TOKEN. Create a fresh token for @exchora_bot in BotFather and update .env.") from None
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
