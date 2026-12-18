import asyncio
import html
import os
import re
from collections import deque
from typing import Deque

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, CopyTextButton,
)

# Configure BOT_TOKEN in Railway -> Variables. Never commit the token.
BOT_TOKEN = os.getenv("8370247456:AAFFDLtJWmSB4Ecxz5sSbKXlPglo5lu9Va0")
DATA_FILE = "delivery.txt"

router = Router()
user_queues: dict[int, Deque[str]] = {}

# This bot is for ordinary, non-sensitive text only.
SENSITIVE_PATTERNS = [
    re.compile(r"(?i)\\b(password|passwd|pass)\\s*[:=|]"),
    re.compile(r"(?i)\\b(cookie|session|auth[_ -]?token|access[_ -]?token|refresh[_ -]?token)\\s*[:=|]"),
    re.compile(r"(?i)\\b(api[_ -]?key|secret[_ -]?key|private[_ -]?key)\\s*[:=|]"),
    re.compile(r"(?i)\\bsk-[A-Za-z0-9_-]{12,}\\b"),
    re.compile(r"(?i)\\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}\\s*[|:;]\\s*\\S+"),
]


def contains_sensitive_data(lines: list[str]) -> bool:
    return any(p.search(line) for p in SENSITIVE_PATTERNS for line in lines)


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📤 Send Data"), KeyboardButton(text="📂 Upload TXT")],
            [KeyboardButton(text="📊 Data Status"), KeyboardButton(text="🔄 Restart")],
            [KeyboardButton(text="ℹ️ Help")],
        ],
        resize_keyboard=True,
    )


def item_keyboard(item: str, remaining: int) -> InlineKeyboardMarkup:
    buttons = [[InlineKeyboardButton(
        text="📋 Copy", copy_text=CopyTextButton(text=item)
    )]]
    if remaining > 0:
        buttons.append([InlineKeyboardButton(
            text=f"➡️ Next ({remaining} left)", callback_data="next_item"
        )])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def read_lines(filepath: str) -> Deque[str]:
    if not os.path.isfile(filepath):
        return deque()
    with open(filepath, "r", encoding="utf-8-sig") as f:
        return deque(line.strip() for line in f if line.strip())


async def send_next_item(message: Message, user_id: int) -> None:
    queue = user_queues.get(user_id)
    if not queue:
        user_queues.pop(user_id, None)
        await message.answer(
            "✅ সব ডেটা পাঠানো শেষ হয়েছে। নতুন TXT ফাইল আপলোড করুন।",
            reply_markup=main_menu(),
        )
        return

    item = queue.popleft()
    remaining = len(queue)
    await message.answer(
        f"<code>{html.escape(item)}</code>",
        parse_mode="HTML",
        reply_markup=item_keyboard(item, remaining),
    )

    if remaining == 0:
        user_queues.pop(user_id, None)
        await message.answer(
            "🎉 শেয়ার শেষ হয়েছে। নতুন TXT ফাইল আপলোড করুন।",
            reply_markup=main_menu(),
        )


async def load_user_lines(message: Message, lines: list[str], source: str) -> None:
    if not lines:
        await message.answer("❌ ফাইলে কোনো ব্যবহারযোগ্য লাইন পাওয়া যায়নি।")
        return
    if contains_sensitive_data(lines):
        await message.answer(
            "⚠️ ফাইলে পাসওয়ার্ড, লগইন তথ্য, কুকি বা API key থাকতে পারে। "
            "নিরাপত্তার কারণে এই ধরনের তথ্য বট বিতরণ করবে না।"
        )
        return

    user_id = message.from_user.id
    user_queues[user_id] = deque(lines)
    await message.answer(
        f"✅ {source} থেকে {len(lines)}টি লাইন লোড হয়েছে। Copy করে Next চাপুন।",
        reply_markup=main_menu(),
    )
    await send_next_item(message, user_id)


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer(
        "স্বাগতম! সাধারণ, সংবেদনশীল নয় এমন TXT ডেটা সিরিয়ালভাবে দেখানোর বট।\n\n"
        "📤 Send Data — delivery.txt থেকে শুরু\n"
        "📂 Upload TXT — TXT ফাইল পাঠান\n"
        "📊 Data Status — বাকি আইটেম দেখুন\n"
        "🔄 Restart — বর্তমান কিউ বাতিল\n"
        "ℹ️ Help — নির্দেশনা",
        reply_markup=main_menu(),
    )


@router.message(Command("send_data"))
@router.message(F.text == "📤 Send Data")
async def cmd_send_data(message: Message) -> None:
    await load_user_lines(message, list(read_lines(DATA_FILE)), DATA_FILE)


@router.message(F.text == "📂 Upload TXT")
async def upload_prompt(message: Message) -> None:
    await message.answer("📂 এখন একটি .txt ফাইল পাঠান।")


@router.message(F.document)
async def handle_txt_file(message: Message, bot: Bot) -> None:
    doc = message.document
    if not doc.file_name or not doc.file_name.lower().endswith(".txt"):
        await message.answer("❌ অনুগ্রহ করে .txt ফাইল পাঠান।")
        return
    if doc.file_size and doc.file_size > 1_000_000:
        await message.answer("❌ ফাইলটি ১ MB-এর চেয়ে বড়। ছোট TXT ফাইল পাঠান।")
        return

    tg_file = await bot.get_file(doc.file_id)
    downloaded = await bot.download_file(tg_file.file_path)
    content = downloaded.read().decode("utf-8-sig", errors="replace")
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    await load_user_lines(message, lines, doc.file_name)


@router.callback_query(F.data == "next_item")
async def cb_next_item(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message:
        await send_next_item(callback.message, callback.from_user.id)


@router.message(F.text == "📊 Data Status")
async def data_status(message: Message) -> None:
    queue = user_queues.get(message.from_user.id)
    await message.answer(
        f"📊 বাকি আইটেম: {len(queue) if queue else 0}",
        reply_markup=main_menu(),
    )


@router.message(F.text == "🔄 Restart")
async def restart_queue(message: Message) -> None:
    user_queues.pop(message.from_user.id, None)
    await message.answer("🔄 বর্তমান কিউ বাতিল করা হয়েছে।", reply_markup=main_menu())


@router.message(F.text == "ℹ️ Help")
async def help_command(message: Message) -> None:
    await message.answer(
        "1. Upload TXT চাপুন এবং .txt ফাইল পাঠান, অথবা delivery.txt ব্যবহার করুন।\n"
        "2. Copy বাটনে বর্তমান লাইন কপি করুন।\n"
        "3. Next চাপলে পরের লাইন আসবে।\n"
        "4. শেষ হলে বট জানিয়ে দেবে।\n\n"
        "পাসওয়ার্ড, কুকি, API key বা অন্যের অ্যাকাউন্টের গোপন তথ্য আপলোড করবেন না।",
        reply_markup=main_menu(),
    )


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    print("Bot is running...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
