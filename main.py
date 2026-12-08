import asyncio
import json
import logging
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    TypeHandler,
    filters,
)

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

try:
    from config import TOKEN
except ImportError:
    raise SystemExit("فایل config.py روی سرور ساخته نشده است.")

DEBUG = True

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
GROUP_TYPES = (ChatType.GROUP, ChatType.SUPERGROUP)

ADMINS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "admins.json")

games = {}


def load_admins():
    try:
        with open(ADMINS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_admins(data):
    try:
        with open(ADMINS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception as e:
        logging.error("save admins failed: %s", e)


admins = load_admins()


def get_admins(chat_id):
    return admins.get(str(chat_id), [])


def add_admin(chat_id, user_id):
    lst = admins.setdefault(str(chat_id), [])
    if user_id not in lst:
        lst.append(user_id)
        save_admins(admins)


async def is_admin(context, chat_id, user_id) -> bool:
    if user_id in get_admins(chat_id):
        return True
    try:
        member = await context.bot.get_chat_member(chat_id, user_id)
        return str(getattr(member, "status", "")).lower() in ADMIN_STATUSES
    except Exception:
        return False


async def safe_answer(query, text=None, alert=False):
    try:
        await query.answer(text, show_alert=alert)
    except Exception as e:
        logging.warning("answer_callback_query failed: %s", e)


async def safe_edit(query, context, chat_id, text):
    try:
        await query.edit_message_text(text)
    except Exception as e:
        logging.warning("edit_message_text failed (%s), sending new message", e)
        await context.bot.send_message(chat_id, text)


def decode_slot(value: int):
    v = value - 1
    return v % 4, (v // 4) % 4, (v // 16) % 4


def keyboard(chat_id) -> InlineKeyboardMarkup:
    c = chat_id
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎰 همه", callback_data=f"mode:all:{c}")],
            [
                InlineKeyboardButton("7️⃣", callback_data=f"mode:seven:{c}"),
                InlineKeyboardButton("🍋", callback_data=f"mode:lemon:{c}"),
            ],
            [
                InlineKeyboardButton("🍇", callback_data=f"mode:grape:{c}"),
                InlineKeyboardButton("BAR", callback_data=f"mode:bar:{c}"),
            ],
            [InlineKeyboardButton("🔙 بازگشت", callback_data=f"back:x:{c}")],
        ]
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("خوش آمدید! 👋\n\n📖 /help برای راهنما")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 راهنما\n\n"
        "/startgame ← شروع بازی (فقط مدیران)\n"
        "/endgame ← پایان بازی و اعلام برندگان\n"
        "/addadmin ← (ریپلای روی پیام یک نفر) اضافه کردن مدیر بازی\n"
        "/help ← راهنما\n\n"
        "بعد از شروع بازی، ایموجی 🎰 بفرستید. "
        "اگر سه نماد مطابق ست انتخاب‌شده بیاید، برنده می‌شوید."
    )


async def on_new_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.new_chat_members:
        return
    if not any(u.id == context.bot.id for u in msg.new_chat_members):
        return
    adder = msg.from_user
    if adder and adder.id != context.bot.id and not get_admins(msg.chat_id):
        add_admin(msg.chat_id, adder.id)
        await msg.reply_text(
            "سلام! 👋 شما به‌عنوان مدیر بازی این گروه ثبت شدید.\n"
            "برای شروع /startgame را بفرستید."
        )


async def startgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in GROUP_TYPES:
        await update.message.reply_text("این دستور فقط داخل گروه کار می‌کند.")
        return

    if not await is_admin(context, chat.id, user.id):
        if not get_admins(chat.id):
            add_admin(chat.id, user.id)
            await update.message.reply_text("✅ شما به‌عنوان مدیر بازی این گروه ثبت شدید.")
        else:
            await update.message.reply_text(
                "فقط مدیران بازی می‌توانند این کار را بکنند.\n"
                "مدیر فعلی می‌تواند با ریپلای روی پیام شما و ارسال /addadmin شما را اضافه کند."
            )
            return

    if chat.id in games:
        await update.message.reply_text("یک بازی در جریان است. برای پایان از /endgame استفاده کنید.")
        return
    await update.message.reply_text(
        "🎰 نوع ست کازینو را انتخاب کنید:", reply_markup=keyboard(chat.id)
    )


async def addadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    user = update.effective_user
    msg = update.message
    if chat.type not in GROUP_TYPES:
        await msg.reply_text("این دستور فقط داخل گروه کار می‌کند.")
        return
    if not await is_admin(context, chat.id, user.id):
        await msg.reply_text("فقط مدیران بازی می‌توانند مدیر اضافه کنند.")
        return
    target = msg.reply_to_message.from_user if msg.reply_to_message else None
    if not target:
        await msg.reply_text("روی پیام کسی که می‌خواهید مدیر شود ریپلای کنید و /addadmin بفرستید.")
        return
    add_admin(chat.id, target.id)
    await msg.reply_text(
        f"✅ {target.mention_html()} به مدیران بازی اضافه شد.",
        parse_mode=ParseMode.HTML,
    )


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    logging.info("callback received: data=%s from=%s", query.data, query.from_user.id)
    try:
        parts = (query.data or "").split(":")
        action = parts[0]
        mode = parts[1] if len(parts) > 1 else ""
        try:
            chat_id = int(parts[2])
        except (IndexError, ValueError):
            msg = query.message
            if msg is not None and getattr(msg, "chat", None) is not None:
                chat_id = msg.chat.id
            else:
                chat_id = update.effective_chat.id

        if not await is_admin(context, chat_id, query.from_user.id):
            await safe_answer(query, "فقط مدیران بازی می‌توانند انتخاب کنند.", alert=True)
            return

        if action == "back":
            await safe_answer(query)
            await safe_edit(query, context, chat_id, "لغو شد.")
            return

        if action == "mode":
            if mode not in MODES:
                await safe_answer(query)
                return
            if chat_id in games:
                await safe_answer(query, "بازی در جریان است.", alert=True)
                return
            games[chat_id] = {"mode": mode, "winners": []}
            logging.info("GAME STARTED chat_id=%s mode=%s", chat_id, mode)
            label = MODES[mode][0]
            await safe_answer(query, "بازی شروع شد!")
            await safe_edit(
                query,
                context,
                chat_id,
                f"✅ بازی شروع شد!\nست برنده: {label}\n\n🎰 ایموجی اسلات بفرستید و شانستان را امتحان کنید.",
            )
    except Exception as e:
        logging.error("on_button error", exc_info=e)
        await safe_answer(query, f"خطا: {e}", alert=True)


async def log_everything(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        logging.info("UPDATE: %s", str(update.to_dict())[:500])
    except Exception:
        pass


async def on_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if msg is None:
        return

    game = games.get(msg.chat_id)
    logging.info(
        "GROUP MSG chat_id=%s has_game=%s has_dice=%s games=%s",
        msg.chat_id,
        bool(game),
        getattr(msg, "dice", None) is not None,
        list(games.keys()),
    )
    if not game:
        return

    dice = getattr(msg, "dice", None)
    text = msg.text or ""

    if dice is None:
        if "🎰" in text and DEBUG:
            await msg.reply_text("🔧 ربات پیام متنی 🎰 دید، ولی به‌صورت dice نبود.")
        return

    emoji = getattr(dice, "emoji", "")
    value = getattr(dice, "value", None)

    if "🎰" not in str(emoji):
        return

    if getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None):
        return

    left, mid, right = decode_slot(value)
    logging.info("slot emoji=%s value=%s -> %s %s %s", emoji, value, left, mid, right)

    if DEBUG:
        await msg.reply_text(
            f"🔧 emoji={emoji} | value={value} | نمادها={left},{mid},{right} | ست={game['mode']}"
        )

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
    user = update.effective_user
    if not await is_admin(context, chat.id, user.id):
        await update.message.reply_text("فقط مدیران بازی می‌توانند بازی را تمام کنند.")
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
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(30)
        .get_updates_connect_timeout(30)
        .get_updates_read_timeout(30)
        .build()
    )
    app.add_handler(TypeHandler(Update, log_everything), group=-1)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("startgame", startgame))
    app.add_handler(CommandHandler("endgame", endgame))
    app.add_handler(CommandHandler("addadmin", addadmin))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_new_members))
    app.add_handler(
        MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, on_group_message)
    )
    app.add_error_handler(on_error)
    app.run_polling(
        allowed_updates=["message", "callback_query"],
        bootstrap_retries=-1,
        timeout=0,
        poll_interval=1.0,
    )


if __name__ == "__main__":
    main()
