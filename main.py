import asyncio
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(level=logging.INFO)

try:
    from config import TOKEN
except ImportError:
    raise SystemExit("فایل config.py روی سرور ساخته نشده است.")

BASE_URL = "https://k.zetser.ir/bot"
BASE_FILE_URL = "https://k.zetser.ir/file/bot"

SYMBOLS = {0: "BAR", 1: "🍇", 2: "🍋", 3: "7️⃣"}

MODES = {
    "all": ("همه", None),
    "seven": ("7️⃣", 3),
    "lemon": ("🍋", 2),
    "grape": ("🍇", 1),
    "bar": ("BAR", 0),
}

ADMIN_STATUSES = {"administrator", "creator", "owner", "admin"}

games = {}


def decode_slot(value: int):
    v = value - 1
    return v % 4, (v // 4) % 4, (v // 16) % 4


async def check_admin(context, chat_id, user_id):
    """برمی‌گرداند (مدیر هست یا نه، متن دیباگ)"""
    info = []
    try:
        member = await context.bot.get_chat_member(chat_id, user_id)
        status = str(getattr(member, "status", ""))
        info.append(f"status={status}")
        if status.lower() in ADMIN_STATUSES:
            return True, ""
    except Exception as e:
        info.append(f"getChatMember error: {e}")

    try:
        admins = await context.bot.get_chat_administrators(chat_id)
        info.append("admins=" + ",".join(f"{a.user.id}:{a.status}" for a in admins))
        if any(a.user.id == user_id for a in admins):
            return True, ""
    except Exception as e:
        info.append(f"getChatAdministrators error: {e}")

    info.append(f"your_id={user_id}")
    text = " | ".join(info)
    logging.error("admin check failed: %s", text)
    return False, text


def keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎰 همه", callback_data="mode:all")],
            [
                InlineKeyboardButton("7️⃣", callback_data="mode:seven"),
                InlineKeyboardButton("🍋", callback_data="mode:lemon"),
            ],
            [
                InlineKeyboardButton("🍇", callback_data="mode:grape"),
                InlineKeyboardButton("BAR", callback_data="mode:bar"),
            ],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="back")],
        ]
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("خوش آمدید! 👋\n\n📖 /help برای راهنما")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 راهنما\n\n"
        "/startgame ← شروع بازی (فقط مدیران گروه)\n"
        "/endgame ← پایان بازی و اعلام برندگان\n"
        "/help ← راهنما\n\n"
        "بعد از شروع بازی، ایموجی 🎰 بفرستید. "
        "اگر سه نماد مطابق ست انتخاب‌شده بیاید، برنده می‌شوید."
    )


async def startgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await update.message.reply_text("این دستور فقط داخل گروه کار می‌کند.")
        return
    ok, debug = await check_admin(context, chat.id, user.id)
    if not ok:
        await update.message.reply_text(
            "فقط مدیران گروه می‌توانند بازی را شروع کنند.\n\n🔧 " + debug
        )
        return
    if chat.id in games:
        await update.message.reply_text("یک بازی در جریان است. برای پایان از /endgame استفاده کنید.")
        return
    await update.message.reply_text("🎰 نوع ست کازینو را انتخاب کنید:", reply_markup=keyboard())


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    chat_id = query.message.chat_id

    ok, debug = await check_admin(context, chat_id, query.from_user.id)
    if not ok:
        await query.answer("فقط مدیران گروه می‌توانند انتخاب کنند.", show_alert=True)
        return

    await query.answer()

    if query.data == "back":
        await query.edit_message_text("لغو شد.")
        return

    if query.data.startswith("mode:"):
        mode = query.data.split(":", 1)[1]
        if mode not in MODES or chat_id in games:
            return
        games[chat_id] = {"mode": mode, "winners": []}
        label = MODES[mode][0]
        await query.edit_message_text(
            f"✅ بازی شروع شد!\nست برنده: {label}\n\n🎰 ایموجی اسلات بفرستید و شانستان را امتحان کنید."
        )


async def on_slot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    game = games.get(msg.chat_id)
    if not game or msg.dice is None:
        return

    if getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None):
        return

    left, mid, right = decode_slot(msg.dice.value)
    logging.info("slot value %s -> %s %s %s", msg.dice.value, left, mid, right)
    if not (left == mid == right):
        return

    target = MODES[game["mode"]][1]
    if target is not None and left != target:
        return

    await asyncio.sleep(3)

    if msg.chat_id not in games:
        return

    user = update.effective_user
    game["winners"].append(user.mention_html())
    await msg.reply_text(
        f"🎉 تبریک {user.mention_html()}!\nسه‌تایی {SYMBOLS[left]} آوردی و برنده شدی!",
        parse_mode=ParseMode.HTML,
    )


async def endgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    ok, debug = await check_admin(context, chat.id, update.effective_user.id)
    if not ok:
        await update.message.reply_text(
            "فقط مدیران گروه می‌توانند بازی را تمام کنند.\n\n🔧 " + debug
        )
        return

    game = games.pop(chat.id, None)
    if not game:
        await update.message.reply_text("بازی‌ای در جریان نیست.")
        return

    if game["winners"]:
        lines = "\n".join(f"{i}. {w}" for i, w in enumerate(game["winners"], 1))
        text = f"🏁 بازی تمام شد.\n\n🏆 برندگان:\n{lines}"
    else:
        text = "🏁 بازی تمام شد. این دور برنده‌ای نداشتیم."
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    logging.error("Unhandled error", exc_info=context.error)


def main():
    app = (
        ApplicationBuilder()
        .token(TOKEN)
        .base_url(BASE_URL)
        .base_file_url(BASE_FILE_URL)
        .concurrent_updates(True)
        .build()
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("startgame", startgame))
    app.add_handler(CommandHandler("endgame", endgame))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.Dice.SLOT_MACHINE & filters.ChatType.GROUPS, on_slot))
    app.add_error_handler(on_error)
    app.run_polling()


if __name__ == "__main__":
    main()
