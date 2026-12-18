import asyncio
import html
import os
from collections import deque

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "8370247456:AAFFDLtJWmSB4Ecxz5sSbKXlPglo5lu9Va0")
DATA_FILE = "delivery.txt"

router = Router()
user_queues: dict[int, deque[str]] = {}


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="📤 Send Data"),
                KeyboardButton(text="📂 Upload TXT"),
            ],
            [
                KeyboardButton(text="📊 Data Status"),
                KeyboardButton(text="🔄 Restart"),
            ],
            [
                KeyboardButton(text="ℹ️ Help"),
            ],
        ],
        resize_keyboard=True,
    )


def load_lines_from_file(filepath: str) -> deque[str]:
    if not os.path.exists(filepath):
        return deque()

    with open(filepath, "r", encoding="utf-8") as f:
        return deque(line.strip() for line in f if line.strip())


def build_item_keyboard(text_to_copy: str, remaining_count: int) -> InlineKeyboardMarkup:
    second_row = (
        [InlineKeyboardButton(text=f"➡️ Next ({remaining_count} left)", callback_data="next_item")]
        if remaining_count > 0
        else [InlineKeyboardButton(text="✅ Finish", callback_data="finish")]
    )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 Copy Data", copy_text=CopyTextButton(text=text_to_copy))],
            second_row,
        ]
    )


async def send_next_item(message: Message, user_id: int) -> None:
    queue = user_queues.get(user_id)

    if not queue:
        await message.answer(
            "✅ All data has been shared!\nPlease upload a new TXT file.",
            reply_markup=main_menu(),
        )
        return

    item = queue.popleft()
    remaining = len(queue)

    await message.answer(
        text=f"<code>{html.escape(item)}</code>",
        parse_mode="HTML",
        reply_markup=build_item_keyboard(item, remaining),
    )

    if remaining == 0:
        await message.answer(
            "🎉 This was the last data item!\nPress Finish or upload another file.",
            reply_markup=main_menu(),
        )


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer(
        "👋 Welcome to Serial Data Bot!\n\n"
        "📤 Send Data - Start sharing data\n"
        "📂 Upload TXT - Upload a TXT file\n"
        "📊 Data Status - Check remaining data\n"
        "🔄 Restart - Reset your queue\n"
        "ℹ️ Help - Instructions",
        reply_markup=main_menu(),
    )


@router.message(Command("send_data"))
@router.message(F.text == "📤 Send Data")
async def cmd_send_data(message: Message) -> None:
    user_id = message.from_user.id

    # আগে থেকেই কিউ লোড থাকলে নতুন করে ফাইল ওভাররাইট না করে পরবর্তী আইটেম দেবে
    if not user_queues.get(user_id):
        queue = load_lines_from_file(DATA_FILE)
        if not queue:
            await message.answer(
                "❌ No data found in delivery.txt",
                reply_markup=main_menu(),
            )
            return
        user_queues[user_id] = queue
        await message.answer(f"✅ {len(queue)} data items loaded!")

    await send_next_item(message, user_id)


@router.message(F.text == "📂 Upload TXT")
async def upload_help(message: Message) -> None:
    await message.answer("📂 Please send your .txt file here.")


@router.message(F.document)
async def handle_txt_file(message: Message, bot: Bot) -> None:
    doc = message.document
    if not doc or not doc.file_name or not doc.file_name.lower().endswith(".txt"):
        await message.answer("❌ Please upload a .txt file.")
        return

    file = await bot.get_file(doc.file_id)
    downloaded = await bot.download_file(file.file_path)
    content = downloaded.read().decode("utf-8", errors="ignore")

    lines = deque(line.strip() for line in content.splitlines() if line.strip())
    if not lines:
        await message.answer("❌ File is empty!")
        return

    user_id = message.from_user.id
    user_queues[user_id] = lines

    await message.answer(
        f"✅ {doc.file_name}\n📊 Total: {len(lines)} items loaded!\n"
        "Press 📤 Send Data when you want the first item.",
        reply_markup=main_menu(),
    )


@router.callback_query(F.data == "next_item")
async def cb_next_item(callback: CallbackQuery) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await send_next_item(callback.message, callback.from_user.id)


@router.callback_query(F.data == "finish")
async def finish_data(callback: CallbackQuery) -> None:
    await callback.answer("Sharing completed!")
    if isinstance(callback.message, Message):
        await callback.message.answer(
            "✅ Sharing completed!\n📂 Upload a new TXT file to continue.",
            reply_markup=main_menu(),
        )


@router.message(F.text == "📊 Data Status")
async def data_status(message: Message) -> None:
    user_id = message.from_user.id
    queue = user_queues.get(user_id)
    remaining = len(queue) if queue else 0

    await message.answer(
        f"📊 YOUR DATA STATUS\n\n📦 Remaining: {remaining}\n👤 User ID: {user_id}",
        reply_markup=main_menu(),
    )


@router.message(F.text == "🔄 Restart")
async def restart_bot(message: Message) -> None:
    user_queues.pop(message.from_user.id, None)
    await message.answer("🔄 Your data queue has been reset!", reply_markup=main_menu())


@router.message(F.text == "ℹ️ Help")
async def help_command(message: Message) -> None:
    await message.answer(
        "ℹ️ HOW TO USE\n\n"
        "1. Press Upload TXT and send your .txt file.\n"
        "2. Press Send Data to get the first item.\n"
        "3. Copy each item and press Next.\n"
        "4. Upload another file when finished.\n\n"
        "You can also use /send_data to load delivery.txt."
    )


async def main() -> None:
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        raise RuntimeError("Set BOT_TOKEN environment variable before running the bot.")

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    print("Bot is running...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
  
