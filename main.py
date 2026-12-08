import json
import logging
import os
import re
import time

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ChatType
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

try:
    from config import TOKEN
except ImportError:
    raise SystemExit("فایل config.py ساخته نشده است.")

BASE_URL = "https://k.zetser.ir/bot"
BASE_FILE_URL = "https://k.zetser.ir/file/bot"

GROUP_TYPES = (ChatType.GROUP, ChatType.SUPERGROUP)
ADMIN_STATUSES = {"administrator", "creator", "owner", "admin"}
PANEL_TEXT = "• لطفا بخش مورد نظر را انتخاب کنید :"
SOON = "🚧 این بخش به‌زودی اضافه می‌شود."

LOCKS1 = [
    ("hyperlink", "هایپر لینک"), ("link", "لینک"),
    ("username", "یوزرنیم"), ("hashtag", "هشتگ"),
    ("text", "نوشتار"), ("service", "سرویس کوارک"),
    ("emoji", "ایموجی"), ("swear", "فحش"),
    ("forward", "فوروارد"), ("button", "دکمه شیشه‌ای"),
    ("game", "بازی"), ("hidden", "هویت مخفی"),
    ("bot", "ربات"), ("addbot", "اد کردن ربات"),
    ("edit", "ویرایش پیام"), ("editmedia", "ویرایش رسانه"),
]
LOCKS2 = [
    ("file", "فایل"), ("photo", "عکس"), ("video", "ویدیو"),
    ("sticker", "استیکر"), ("gif", "گیف"), ("voice", "ویس"),
    ("contact", "مخاطب"), ("location", "لوکیشن"), ("cmds", "دستورات عمومی"),
]
ALL_LOCKS = LOCKS1 + LOCKS2
DEFAULT_ON = {"link", "hyperlink", "file", "service", "bot", "addbot", "cmds"}

LISTS = [
    ("owners", "مالکین"), ("admins", "مدیران"), ("special", "اعضای ویژه"),
    ("filters", "کلمات فیلتر"), ("muted", "سکوت شده‌ها"), ("banned", "بن شده‌ها"),
    ("warns", "لیست اخطار"), ("exempt", "لیست معاف"),
    ("autoreply", "پاسخ‌های خودکار"), ("fwd", "فوروارد مجاز"),
    ("uname", "یوزرنیم مجاز"), ("sched", "پست زمان‌بندی شده"),
]
LIST_SOON = {"autoreply", "fwd", "uname", "sched"}

ADV = [
    ("temp", "⏱ رسانه موقت"), ("treason", "🔰 ضد خیانت"),
    ("verify", "🔎 تایید هویت"), ("forcejoin", "📮 عضویت اجباری"),
    ("forceadd", "🔮 اد اجباری"), ("welcome", "💬 خوش آمد"),
    ("warns", "⚠️ تنظیم اخطار"), ("tabchi", "📚 ضد تبچی"),
    ("strict", "✂️ سختگیرانه"), ("autolock", "✅ قفل خودکار"),
    ("flood", "🖋 پیام رگباری"), ("limit", "♻️ قفل لیمیت"),
    ("perms", "⚙️ اختیارات گروه"), ("features", "🔒 قفل امکانات"),
    ("clean", "🧹 پاکسازی گروه"), ("tz", "🧭 Time Zone"),
    ("reports", "📫 گزارشات"),
]

HELP_ITEMS = [
    ("locks", "مدیریت قفل‌ها"), ("settings", "تنظیمی"), ("tabchi", "تبچی ها"),
    ("punish", "مجازات کاربران"), ("userpanel", "پنل کاربر"),
    ("roles", "ارتقا و عزل کاربران"), ("words", "فیلتر کلمات"),
    ("clean", "پاکسازی"), ("welcome", "خوش آمدگویی"), ("forceadd", "اد اجباری"),
    ("stats", "آمار فعالیت‌ها"), ("forcejoin", "عضویت اجباری"),
    ("auto", "پاسخ خودکار"), ("fun", "سرگرمی و کاربردی"),
]
HELP = {
    "locks": "🔒 با «پنل» ← «قفل ها» هر قفل را روشن یا خاموش کنید. قفل‌های روشن پیام‌های ممنوع اعضا را پاک می‌کنند. ربات باید ادمین باشد و اجازه‌ی حذف پیام داشته باشد.",
    "punish": "⚖️ با ریپلای روی پیام کاربر:\n/mute و /unmute ← سکوت و رفع سکوت\n/ban و /unban ← بن و رفع بن\n/warn و /unwarn ← اخطار و حذف اخطار",
    "roles": "👑 با ریپلای روی پیام کاربر:\n/addadmin و /deladmin ← مدیر ربات\n/special و /unspecial ← عضو ویژه\n/exempt و /unexempt ← معاف از قفل‌ها",
    "words": "🔤 /filter کلمه ← افزودن کلمه به فیلتر\n/unfilter کلمه ← حذف کلمه\n(قفل «فحش» خودکار روشن می‌شود)",
    "welcome": "💬 از «تنظیمات پیشرفته» ← «خوش آمد» پیام خوش‌آمدگویی را روشن یا خاموش کنید.",
}

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
try:
    with open(DATA_FILE, encoding="utf-8") as f:
        DB = json.load(f)
except Exception:
    DB = {}


def save():
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(DB, f, ensure_ascii=False)
    except Exception as e:
        logging.error("save failed: %s", e)


def chat_db(cid):
    d = DB.setdefault(str(cid), {})
    for k in ("owners", "admins", "special", "muted", "banned", "exempt", "filters"):
        d.setdefault(k, [])
    d.setdefault("warns", {})
    d.setdefault("names", {})
    d.setdefault("welcome", True)
    d.setdefault("max_warns", 3)
    locks = d.setdefault("locks", {})
    for k, _ in ALL_LOCKS:
        locks.setdefault(k, k in DEFAULT_ON)
    return d


def remember(d, u):
    name = u.full_name or str(u.id)
    if u.username:
        name += f" (@{u.username})"
    d["names"][str(u.id)] = name


def label(d, uid):
    return d["names"].get(str(uid), str(uid))


_cache = {}


async def is_admin(context, cid, uid):
    d = chat_db(cid)
    if uid in d["owners"] or uid in d["admins"]:
        return True
    hit = _cache.get((cid, uid))
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    ok = False
    try:
        m = await context.bot.get_chat_member(cid, uid)
        ok = str(getattr(m.status, "value", m.status)).lower() in ADMIN_STATUSES
    except Exception:
        pass
    _cache[(cid, uid)] = (time.time(), ok)
    return ok


def b(text, data):
    return Btn(text, callback_data=data)


def grid(items, per=2):
    return [items[i:i + per] for i in range(0, len(items), per)]


def main_kb(c):
    return Markup([
        [b("قفل ها", f"p:locks:{c}"), b("لیست ها", f"p:lists:{c}")],
        [b("تنظیمات پیشرفته", f"p:adv:{c}"), b("راهنما", f"p:help:{c}")],
        [b("• بستن", f"p:close:{c}")],
    ])


def back_row(c, to="main"):
    return [b("◄ بازگشت", f"p:{to}:{c}")]


def locks_kb(d, c, page):
    items = LOCKS1 if page == 1 else LOCKS2
    btns = [b(("✓ " if d["locks"][k] else "") + name, f"t:{k}:{c}") for k, name in items]
    nav = [b("صفحه بعد ►", f"p:locks2:{c}")] if page == 1 else [b("◄ صفحه قبل", f"p:locks:{c}")]
    return Markup(grid(btns) + [nav, back_row(c)])


def lists_text(d):
    return (
        "📋 لیست‌ها\n\n"
        f"مالکین : {len(d['owners'])}\nمدیران : {len(d['admins'])}\n"
        f"ویژه ها : {len(d['special'])}\nسکوت شدگان : {len(d['muted'])}\n"
        f"بن شدگان : {len(d['banned'])}\nاخطار گرفتگان : {len(d['warns'])}\n"
        f"معاف شدگان : {len(d['exempt'])}\nکلمات فیلتر : {len(d['filters'])}"
    )


def list_text(d, key):
    title = dict(LISTS)[key]
    if key == "warns":
        items = [f"{label(d, u)} : {n}" for u, n in d["warns"].items()]
    elif key == "filters":
        items = list(d["filters"])
    else:
        items = [label(d, u) for u in d[key]]
    body = "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1)) or "خالی است."
    return f"📋 {title}\n\n{body}"


def adv_text(d):
    return (
        "〰 تنظیمات پیشرفته :\n\n"
        f"خوش آمدگویی : {'فعال' if d['welcome'] else 'غیرفعال'}\n"
        f"حداکثر اخطار : {d['max_warns']}"
    )


async def show(query, context, cid, text, markup):
    msg = query.message
    if msg is not None:
        try:
            await context.bot.edit_message_text(
                text, chat_id=cid, message_id=msg.message_id, reply_markup=markup
            )
            return
        except Exception as e:
            logging.warning("edit failed: %s", e)
        try:
            await msg.delete()
        except Exception:
            pass
    await context.bot.send_message(cid, text, reply_markup=markup)


async def safe_answer(q, text=None, alert=False):
    try:
        await q.answer(text, show_alert=alert)
    except Exception as e:
        logging.warning("answer failed: %s", e)


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    parts = (q.data or "").split(":")
    if len(parts) < 3:
        return
    kind, arg = parts[0], parts[1]
    try:
        cid = int(parts[2])
    except ValueError:
        return
    if not await is_admin(context, cid, q.from_user.id):
        await safe_answer(q, "فقط مدیران می‌توانند از پنل استفاده کنند.", True)
        return
    d = chat_db(cid)
    await safe_answer(q)

    if kind == "p":
        if arg == "main":
            await show(q, context, cid, PANEL_TEXT, main_kb(cid))
        elif arg in ("locks", "locks2"):
            page = 1 if arg == "locks" else 2
            title = "اول" if page == 1 else "دوم"
            await show(q, context, cid,
                       f"پنل تنظیمات گروه :\nپنل اصلی ← قفلها ← بخش {title}",
                       locks_kb(d, cid, page))
        elif arg == "lists":
            btns = [b(name, f"l:{k}:{cid}") for k, name in LISTS]
            await show(q, context, cid, lists_text(d), Markup(grid(btns) + [back_row(cid)]))
        elif arg == "adv":
            btns = [b(name, f"a:{k}:{cid}") for k, name in ADV]
            await show(q, context, cid, adv_text(d), Markup(grid(btns) + [back_row(cid)]))
        elif arg == "help":
            btns = [b(name, f"h:{k}:{cid}") for k, name in HELP_ITEMS]
            await show(q, context, cid, "📚 راهنمای ربات صفحه اصلی :",
                       Markup(grid(btns) + [back_row(cid)]))
        elif arg == "close":
            try:
                await q.message.delete()
            except Exception:
                await show(q, context, cid, "پنل بسته شد.", None)

    elif kind == "t":
        if arg in d["locks"]:
            d["locks"][arg] = not d["locks"][arg]
            save()
            page = 1 if arg in dict(LOCKS1) else 2
            title = "اول" if page == 1 else "دوم"
            await show(q, context, cid,
                       f"پنل تنظیمات گروه :\nپنل اصلی ← قفلها ← بخش {title}",
                       locks_kb(d, cid, page))

    elif kind == "l":
        if arg in LIST_SOON:
            await safe_answer(q, SOON, True)
        elif arg in dict(LISTS):
            await show(q, context, cid, list_text(d, arg), Markup([back_row(cid, "lists")]))

    elif kind == "a":
        if arg == "welcome":
            d["welcome"] = not d["welcome"]
            save()
        elif arg == "warns":
            d["max_warns"] = 2 if d["max_warns"] >= 5 else d["max_warns"] + 1
            save()
        else:
            await safe_answer(q, SOON, True)
            return
        btns = [b(name, f"a:{k}:{cid}") for k, name in ADV]
        await show(q, context, cid, adv_text(d), Markup(grid(btns) + [back_row(cid)]))

    elif kind == "h":
        await show(q, context, cid, HELP.get(arg, SOON), Markup([back_row(cid, "help")]))


#END
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "سلام! 👋 ربات را داخل گروه ادمین کنید و «پنل» بنویسید."
    )


async def panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    logging.info("PANEL from=%s chat=%s type=%s", user.id, chat.id, chat.type)
    if chat.type not in GROUP_TYPES:
        await msg.reply_text("این دستور فقط داخل گروه کار می‌کند.")
        return
    d = chat_db(chat.id)
    if not d["owners"] and not d["admins"]:
        remember(d, user)
        d["owners"].append(user.id)
        save()
    if not await is_admin(context, chat.id, user.id):
        await msg.reply_text("فقط مدیران می‌توانند از پنل استفاده کنند.")
        return
    await msg.reply_text(PANEL_TEXT, reply_markup=main_kb(chat.id))


async def help_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if chat.type not in GROUP_TYPES or not await is_admin(context, chat.id, user.id):
        return
    btns = [b(name, f"h:{k}:{chat.id}") for k, name in HELP_ITEMS]
    await msg.reply_text("📚 راهنمای ربات صفحه اصلی :",
                         reply_markup=Markup(grid(btns) + [back_row(chat.id)]))


CMDS = {
    "mute": ("muted", True), "unmute": ("muted", False),
    "ban": ("banned", True), "unban": ("banned", False),
    "addadmin": ("admins", True), "deladmin": ("admins", False),
    "special": ("special", True), "unspecial": ("special", False),
    "exempt": ("exempt", True), "unexempt": ("exempt", False),
}


async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if chat.type not in GROUP_TYPES or not await is_admin(context, chat.id, user.id):
        return
    cmd = msg.text.split()[0][1:].split("@")[0].lower()
    key, add = CMDS[cmd]
    target = msg.reply_to_message.from_user if msg.reply_to_message else None
    if not target:
        await msg.reply_text("روی پیام کاربر ریپلای کنید و دستور را بفرستید.")
        return
    d = chat_db(chat.id)
    remember(d, target)
    lst = d[key]
    if add and target.id not in lst:
        lst.append(target.id)
    if not add and target.id in lst:
        lst.remove(target.id)
    if key == "banned":
        try:
            if add:
                await context.bot.ban_chat_member(chat.id, target.id)
            else:
                await context.bot.unban_chat_member(chat.id, target.id, only_if_banned=True)
        except Exception as e:
            logging.warning("ban api failed: %s", e)
    save()
    await msg.reply_text(f"✅ انجام شد: {label(d, target.id)}")


async def warn_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if chat.type not in GROUP_TYPES or not await is_admin(context, chat.id, user.id):
        return
    target = msg.reply_to_message.from_user if msg.reply_to_message else None
    if not target:
        await msg.reply_text("روی پیام کاربر ریپلای کنید و دستور را بفرستید.")
        return
    d = chat_db(chat.id)
    remember(d, target)
    cmd = msg.text.split()[0][1:].split("@")[0].lower()
    key = str(target.id)
    if cmd == "unwarn":
        d["warns"].pop(key, None)
        save()
        await msg.reply_text("✅ اخطارهای کاربر پاک شد.")
        return
    n = d["warns"].get(key, 0) + 1
    d["warns"][key] = n
    text = f"⚠️ اخطار {n} از {d['max_warns']} برای {label(d, target.id)}"
    if n >= d["max_warns"]:
        d["warns"].pop(key, None)
        if target.id not in d["banned"]:
            d["banned"].append(target.id)
        try:
            await context.bot.ban_chat_member(chat.id, target.id)
        except Exception as e:
            logging.warning("ban api failed: %s", e)
        text += "\n🚫 به‌دلیل رسیدن به حداکثر اخطار بن شد."
    save()
    await msg.reply_text(text)


async def filter_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if chat.type not in GROUP_TYPES or not await is_admin(context, chat.id, user.id):
        return
    word = " ".join(context.args).strip().lower()
    if not word:
        await msg.reply_text("کلمه را بعد از دستور بنویسید. مثال: /filter کلمه")
        return
    d = chat_db(chat.id)
    cmd = msg.text.split()[0][1:].split("@")[0].lower()
    if cmd == "filter":
        if word not in d["filters"]:
            d["filters"].append(word)
        d["locks"]["swear"] = True
        await msg.reply_text("✅ به فیلتر اضافه شد.")
    else:
        if word in d["filters"]:
            d["filters"].remove(word)
        await msg.reply_text("✅ از فیلتر حذف شد.")
    save()


def mention(u):
    return f"@{u.username}" if u.username else u.full_name


async def install(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    cid = msg.chat_id
    d = chat_db(cid)
    try:
        for a in await context.bot.get_chat_administrators(cid):
            u = a.user
            if u.is_bot:
                continue
            remember(d, u)
            status = str(getattr(a.status, "value", a.status)).lower()
            target = d["owners"] if status in ("creator", "owner") else d["admins"]
            if u.id not in target:
                target.append(u.id)
    except Exception as e:
        logging.warning("get admins failed: %s", e)
    adder = msg.from_user
    if adder and not adder.is_bot and not d["owners"]:
        remember(d, adder)
        d["owners"].append(adder.id)
    save()
    owners = "\n".join(f"▸ {label(d, u)}" for u in d["owners"]) or "▸ ثبت نشد"
    admins = "\n".join(f"▸ {label(d, u)}" for u in d["admins"]) or "▸ ثبت نشد"
    await msg.reply_text(
        "🔰 ربات با موفقیت در گروه نصب شد\n\n"
        f"➕ مالک گروه:\n{owners}\n\n"
        f"➕ ادمین های گروه:\n{admins}\n\n"
        "🛠 بطور پیشفرض قفل های زیر در گروه شما فعال شد :\n\n"
        "✅ قفل لینک فعال\n✅ قفل فایل فعال\n✅ قفل سرویس کوارک فعال\n"
        "✅ قفل ورود ربات فعال\n✅ قفل اد کننده ربات فعال\n"
        "✅ قفل دستورات عمومی فعال\n✅ خوش آمدگویی فعال\n\n"
        "📚 برای مشاهده راهنما کلمه «راهنما» را ارسال نمایید\n"
        "⚙️ برای دریافت پنل تنظیمات کلمه «پنل» را ارسال نمایید"
    )


async def on_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    cid = msg.chat_id
    if any(u.id == context.bot.id for u in msg.new_chat_members):
        await install(update, context)
        return
    d = chat_db(cid)
    adder = msg.from_user
    adder_ok = bool(adder) and await is_admin(context, cid, adder.id)
    for u in msg.new_chat_members:
        if u.is_bot and (d["locks"]["bot"] or d["locks"]["addbot"]) and not adder_ok:
            try:
                await context.bot.ban_chat_member(cid, u.id)
            except Exception as e:
                logging.warning("kick bot failed: %s", e)
            continue
        if u.id in d["banned"]:
            try:
                await context.bot.ban_chat_member(cid, u.id)
            except Exception:
                pass
            continue
        if d["welcome"] and not u.is_bot:
            await msg.reply_text(f"🌹 {mention(u)} به گروه خوش آمدی!")


LINK_RE = re.compile(r"(https?://|www\.|t\.me/|\b[\w-]+\.(?:com|ir|org|net|me|io|info|xyz)\b)", re.I)
USER_RE = re.compile(r"@\w{3,}")
TAG_RE = re.compile(r"#\w+")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


async def enforce(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat, user = update.effective_message, update.effective_chat, update.effective_user
    if msg is None or chat is None or user is None or chat.type not in GROUP_TYPES:
        return
    if user.id == context.bot.id:
        return
    d = chat_db(chat.id)
    L = d["locks"]

    async def kill():
        try:
            await msg.delete()
        except Exception as e:
            logging.warning("delete failed: %s", e)

    if (msg.new_chat_members or msg.left_chat_member or msg.pinned_message
            or msg.new_chat_title or msg.new_chat_photo or msg.delete_chat_photo):
        if L["service"]:
            await kill()
        return

    if await is_admin(context, chat.id, user.id) or user.id in d["special"] or user.id in d["exempt"]:
        return

    if user.id in d["muted"] or user.id in d["banned"]:
        await kill()
        return

    text = (msg.text or msg.caption or "")
    low = text.lower()
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    types = {str(getattr(e.type, "value", e.type)) for e in ents}
    edited = update.edited_message is not None
    forwarded = getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None)

    checks = [
        L["link"] and (LINK_RE.search(text) or "url" in types),
        L["hyperlink"] and "text_link" in types,
        L["username"] and USER_RE.search(text),
        L["hashtag"] and TAG_RE.search(text),
        L["text"] and msg.text and not msg.text.startswith("/"),
        L["emoji"] and EMOJI_RE.search(text),
        L["swear"] and any(w in low for w in d["filters"]),
        L["forward"] and forwarded,
        L["button"] and msg.reply_markup,
        L["game"] and (msg.game or msg.dice),
        L["hidden"] and msg.sender_chat,
        L["bot"] and user.is_bot,
        L["edit"] and edited,
        L["editmedia"] and edited and (msg.photo or msg.video or msg.document or msg.animation or msg.audio),
        L["file"] and msg.document and not msg.animation,
        L["photo"] and msg.photo,
        L["video"] and (msg.video or msg.video_note),
        L["sticker"] and msg.sticker,
        L["gif"] and msg.animation,
        L["voice"] and (msg.voice or msg.audio),
        L["contact"] and msg.contact,
        L["location"] and msg.location,
        L["cmds"] and text.startswith("/"),
    ]
    if any(checks):
        await kill()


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
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("panel", panel))
    app.add_handler(CommandHandler(list(CMDS), list_cmd))
    app.add_handler(CommandHandler(["warn", "unwarn"], warn_cmd))
    app.add_handler(CommandHandler(["filter", "unfilter"], filter_cmd))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(r"^\s*پنل\s*$"), panel))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(r"^\s*راهنما\s*$"), help_text))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_members))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, enforce), group=1)
    app.add_error_handler(on_error)
    app.run_polling(
        allowed_updates=["message", "edited_message", "callback_query"],
        bootstrap_retries=-1,
    )


if __name__ == "__main__":
    main()


#END
def mention(u):
    return f"@{u.username}" if u.username else u.full_name


async def install(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    cid = msg.chat_id
    d = chat_db(cid)
    try:
        for a in await context.bot.get_chat_administrators(cid):
            u = a.user
            if u.is_bot:
                continue
            remember(d, u)
            status = str(getattr(a.status, "value", a.status)).lower()
            target = d["owners"] if status in ("creator", "owner") else d["admins"]
            if u.id not in target:
                target.append(u.id)
    except Exception as e:
        logging.warning("get admins failed: %s", e)
    adder = msg.from_user
    if adder and not adder.is_bot and not d["owners"]:
        remember(d, adder)
        d["owners"].append(adder.id)
    save()
    owners = "\n".join(f"▸ {label(d, u)}" for u in d["owners"]) or "▸ ثبت نشد"
    admins = "\n".join(f"▸ {label(d, u)}" for u in d["admins"]) or "▸ ثبت نشد"
    await msg.reply_text(
        "🔰 ربات با موفقیت در گروه نصب شد\n\n"
        f"➕ مالک گروه:\n{owners}\n\n"
        f"➕ ادمین های گروه:\n{admins}\n\n"
        "🛠 بطور پیشفرض قفل های زیر در گروه شما فعال شد :\n\n"
        "✅ قفل لینک فعال\n✅ قفل فایل فعال\n✅ قفل سرویس کوارک فعال\n"
        "✅ قفل ورود ربات فعال\n✅ قفل اد کننده ربات فعال\n"
        "✅ قفل دستورات عمومی فعال\n✅ خوش آمدگویی فعال\n\n"
        "📚 برای مشاهده راهنما کلمه «راهنما» را ارسال نمایید\n"
        "⚙️ برای دریافت پنل تنظیمات کلمه «پنل» را ارسال نمایید"
    )


async def on_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    cid = msg.chat_id
    if any(u.id == context.bot.id for u in msg.new_chat_members):
        await install(update, context)
        return
    d = chat_db(cid)
    adder = msg.from_user
    adder_ok = bool(adder) and await is_admin(context, cid, adder.id)
    for u in msg.new_chat_members:
        if u.is_bot and (d["locks"]["bot"] or d["locks"]["addbot"]) and not adder_ok:
            try:
                await context.bot.ban_chat_member(cid, u.id)
            except Exception as e:
                logging.warning("kick bot failed: %s", e)
            continue
        if u.id in d["banned"]:
            try:
                await context.bot.ban_chat_member(cid, u.id)
            except Exception:
                pass
            continue
        if d["welcome"] and not u.is_bot:
            text = d["welcome_text"].replace("{name}", mention(u))
            text = text.replace("{group}", msg.chat.title or "")
            await msg.reply_text(text)


LINK_RE = re.compile(r"(https?://|www\.|t\.me/|\b[\w-]+\.(?:com|ir|org|net|me|io|info|xyz)\b)", re.I)
USER_RE = re.compile(r"@\w{3,}")
TAG_RE = re.compile(r"#\w+")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


async def enforce(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat, user = update.effective_message, update.effective_chat, update.effective_user
    if msg is None or chat is None or user is None or chat.type not in GROUP_TYPES:
        return
    if user.id == context.bot.id:
        return
    d = chat_db(chat.id)
    L = d["locks"]

    async def kill():
        try:
            await msg.delete()
        except Exception as e:
            logging.warning("delete failed: %s", e)

    if (msg.new_chat_members or msg.left_chat_member or msg.pinned_message
            or msg.new_chat_title or msg.new_chat_photo or msg.delete_chat_photo):
        if L["service"]:
            await kill()
        return

    if await is_admin(context, chat.id, user.id) or user.id in d["special"] or user.id in d["exempt"]:
        return

    if user.id in d["muted"] or user.id in d["banned"]:
        await kill()
        return

    if d["flood"] and update.edited_message is None:
        now = time.time()
        fkey = (chat.id, user.id)
        hist = [t for t in FLOOD.get(fkey, []) if now - t < FLOOD_SECS]
        hist.append(now)
        FLOOD[fkey] = hist
        if len(hist) > d["flood"]:
            FLOOD[fkey] = []
            await kill()
            await add_warn(context, chat.id, user, d, "ارسال پیام رگباری")
            return

    text = (msg.text or msg.caption or "")
    low = text.lower()
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    types = {str(getattr(e.type, "value", e.type)) for e in ents}
    edited = update.edited_message is not None
    forwarded = getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None)

    checks = [
        L["link"] and (LINK_RE.search(text) or "url" in types),
        L["hyperlink"] and "text_link" in types,
        L["username"] and USER_RE.search(text),
        L["hashtag"] and TAG_RE.search(text),
        L["text"] and msg.text and not msg.text.startswith("/"),
        L["emoji"] and EMOJI_RE.search(text),
        L["swear"] and any(w in low for w in d["filters"]),
        L["forward"] and forwarded,
        L["button"] and msg.reply_markup,
        L["game"] and (msg.game or msg.dice),
        L["hidden"] and msg.sender_chat,
        L["bot"] and user.is_bot,
        L["edit"] and edited,
        L["editmedia"] and edited and (msg.photo or msg.video or msg.document or msg.animation or msg.audio),
        L["file"] and msg.document and not msg.animation,
        L["photo"] and msg.photo,
        L["video"] and (msg.video or msg.video_note),
        L["sticker"] and msg.sticker,
        L["gif"] and msg.animation,
        L["voice"] and (msg.voice or msg.audio),
        L["contact"] and msg.contact,
        L["location"] and msg.location,
        L["cmds"] and text.startswith("/"),
    ]
    if any(checks):
        await kill()


async def auto_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat = update.effective_message, update.effective_chat
    if msg is None or chat is None or chat.type not in GROUP_TYPES or not msg.text:
        return
    d = chat_db(chat.id)
    answer = d["autoreply"].get(msg.text.strip().lower())
    if answer:
        await msg.reply_text(answer)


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
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("panel", panel))
    app.add_handler(CommandHandler(list(CMDS), list_cmd))
    app.add_handler(CommandHandler(["warn", "unwarn"], warn_cmd))
    app.add_handler(CommandHandler(["filter", "unfilter"], filter_cmd))
    app.add_handler(CommandHandler(["setreply", "delreply"], reply_cmd))
    app.add_handler(CommandHandler("setwelcome", welcome_cmd))
    app.add_handler(CommandHandler("clean", clean_cmd))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(r"^\s*پنل\s*$"), panel))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(r"^\s*راهنما\s*$"), help_text))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_members))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, enforce), group=1)
    app.add_handler(
        MessageHandler(filters.TEXT & filters.ChatType.GROUPS & ~filters.COMMAND, auto_reply),
        group=2,
    )
    app.add_error_handler(on_error)
    app.run_polling(
        allowed_updates=["message", "edited_message", "callback_query"],
        bootstrap_retries=-1,
    )


if __name__ == "__main__":
    main()


#END
