import asyncio
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ChatType
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    ChatMemberHandler,
    ContextTypes,
    MessageHandler,
    TypeHandler,
    filters,
)

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

try:
    import config
except ImportError:
    raise SystemExit("فایل config.py ساخته نشده است.")

TOKEN = config.TOKEN
ADD_LINK = getattr(config, "ADD_LINK", "")
BOT_NAME = "DIGI ANTI"

BASE_URL = "https://k.zetser.ir/bot"
BASE_FILE_URL = "https://k.zetser.ir/file/bot"

GROUP_TYPES = (ChatType.GROUP, ChatType.SUPERGROUP)
ADMIN_STATUSES = {"administrator", "creator", "owner", "admin"}
OWNER_STATUSES = {"creator", "owner"}
ROLES = ("owners", "admins", "special", "exempt")
PANEL_TEXT = "• لطفا بخش مورد نظر را انتخاب کنید :"
SOON = "🚧 این بخش در مرحله‌ی بعد اضافه می‌شود."
DEFAULT_WELCOME = "🌹 {name} به گروه خوش آمدی!"
DEFAULT_GOODBYE = "👋 {name} از گروه رفت."
NEED_TARGET = "روی پیام کاربر ریپلای کنید، یا بعد از دستور یوزرنیم/آیدی بنویسید. مثال: /ban @user"

START_TEXT = (
    f"🛡 سلام! به {BOT_NAME} خوش اومدی ✨\n\n"
    "من نگهبان حرفه‌ای گروهت هستم و کاملاً رایگانم 💚\n\n"
    "🚀 شروع خیلی ساده‌ست:\n"
    "1️⃣ با دکمه‌ی پایین منو به گروهت اضافه کن\n"
    "2️⃣ دسترسی‌های مدیریتی (حذف پیام و محدود کردن اعضا) رو بهم بده\n"
    "3️⃣ پیام فعال‌شدن تو گروه میاد ✅\n\n"
    "📖 برای دیدن راهنما و امکانات، داخل گروه کلمه‌ی «پنل» رو بفرست"
)

ICONS = ["▫️", "🗑", "⚠️", "🔇", "🚫"]
MODE_NAMES = ["خاموش", "حذف", "اخطار", "سکوت", "بن"]
WARN_ACT_NAMES = {"mute24": "سکوت ۲۴ ساعته", "ban": "بن"}

LOCKS = [
    ("link", "لینک"), ("hyperlink", "هایپر لینک"), ("mention", "منشن"),
    ("hashtag", "هشتگ"), ("text", "نوشتار"), ("photo", "عکس"),
    ("video", "ویدیو"), ("videonote", "ویدیو مسیج"), ("sticker", "استیکر"),
    ("gif", "گیف"), ("voice", "ویس"), ("audio", "موزیک"),
    ("file", "فایل"), ("contact", "مخاطب"), ("location", "لوکیشن"),
    ("game", "بازی"), ("poll", "نظرسنجی"), ("buttons", "دکمه شیشه‌ای"),
    ("forward", "فوروارد"), ("edit", "ویرایش پیام"), ("editmedia", "ویرایش رسانه"),
    ("service", "سرویس کوارک"), ("emoji", "ایموجی"), ("phone", "شماره تلفن"),
    ("english", "حروف انگلیسی"), ("persian", "حروف فارسی"), ("long", "پیام طولانی"),
    ("bot", "ربات"), ("hidden", "هویت مخفی"),
]
LOCK_NAME = dict(LOCKS)
LOCK_PAGE = {k: i // 10 + 1 for i, (k, _) in enumerate(LOCKS)}
DEFAULT_LOCKS = {"link": 1, "hyperlink": 1, "file": 1, "bot": 1, "service": 1}

STRICT = [
    ("flood_n", "تعداد پیام رگباری (۰=خاموش)", 0, 30, 1),
    ("flood_s", "بازه‌ی رگباری (ثانیه)", 2, 60, 1),
    ("repeat_n", "پیام تکراری (۰=خاموش)", 0, 10, 1),
    ("warn_max", "سقف اخطار", 1, 20, 1),
    ("mute_min", "مدت سکوت مجازات (دقیقه)", 1, 1440, 10),
    ("long_len", "حداکثر طول پیام", 100, 4000, 100),
]

LISTS = [
    ("owners", "مالکین"), ("admins", "مدیران"), ("special", "اعضای ویژه"),
    ("exempt", "لیست معاف"), ("muted", "سکوت شده‌ها"), ("banned", "بن شده‌ها"),
    ("warns", "لیست اخطار"), ("filters", "کلمات فیلتر"),
    ("autoreply", "پاسخ‌های خودکار"),
]

ADV = [
    ("welcome", "💬 خوش آمد"), ("goodbye", "👋 خداحافظی"),
    ("night", "🌙 قفل شب"), ("svc", "🧹 پاکسازی ورود/خروج"),
    ("forceadd", "🔮 اد اجباری"), ("forcejoin", "📮 عضویت اجباری"),
    ("captcha", "🔎 احراز هویت"), ("treason", "🔰 ضد خیانت"),
    ("stats", "📊 آمار"), ("calm", "🤫 حالت آرام"),
    ("sched", "⏱ پیام زمان‌دار"), ("backup", "💾 بک‌آپ"),
    ("lang", "🌐 زبان"),
]
NIGHTS = [None, (0, 7), (23, 7), (1, 8)]
SVCS = [0, 10, 30, 60]

HELP_ITEMS = [
    ("members", "مدیریت اعضا"), ("warns", "اخطارها"), ("spam", "ضد اسپم"),
    ("locks", "قفل‌ها"), ("filters", "فیلتر کلمات"), ("roles", "مقام‌ها"),
    ("entry", "ورود به گروه"), ("treason", "ضد خیانت"), ("stats", "آمار"),
    ("tools", "ابزارها"), ("panel", "پنل دکمه‌ای"), ("sched", "پیام زمان‌دار"),
]
HELP = {
    "members": "👮 مدیریت اعضا (با ریپلای یا یوزرنیم/آیدی):\n/ban ← بن\n/unban ← حذف بن\n/kick ← اخراج (سیک)\n/mute 30m ← سکوت مدت‌دار (s ثانیه، m دقیقه، h ساعت، d روز؛ بدون مدت = همیشگی)\n/unmute ← حذف سکوت\n/del ← حذف پیام ریپلای‌شده\n\nفارسی: بن، حذف بن، سیک، سکوت، حذف سکوت، حذف پیام\nمدیرها در برابر این دستورها محافظت می‌شوند.",
    "warns": "⚠️ اخطارها:\n/warn ← اخطار\n/unwarn ← حذف یک اخطار\n/clearwarns ← حذف همه‌ی اخطارها\n\nسقف اخطار (۱ تا ۲۰) و مجازات رسیدن به سقف (سکوت ۲۴ ساعته یا بن) از «پنل ← سختگیرانه» تنظیم می‌شود.",
    "spam": "🛡 ضد اسپم:\nاز «پنل ← سختگیرانه» تعداد پیام و بازه‌ی رگباری، ضد پیام تکراری و مجازاتشان (اخطار، سکوت، بن) را با ➖ و ➕ تنظیم کنید.\nضدلینک هم یکی از قفل‌هاست.\nحالت آرام خودکار: مرحله‌ی بعد",
    "locks": "🔒 قفل‌ها: ۲۹ نوع قفل از «پنل ← قفل ها». هر قفل پنج حالت دارد:\n▫️ خاموش ← 🗑 حذف ← ⚠️ اخطار ← 🔇 سکوت ← 🚫 بن\nبا هر بار زدن، حالت بعدی انتخاب می‌شود.\nقفل شب: «پنل ← تنظیمات پیشرفته ← قفل شب» (به وقت ایران)",
    "filters": "🔤 /filter کلمه [اقدام]\nاقدام: delete (حذف)، warn (اخطار)، mute (سکوت) یا ban (بن). بدون اقدام یعنی حذف.\n/unfilter کلمه ← حذف فیلتر\nلیست: «پنل ← لیست ها ← کلمات فیلتر»",
    "roles": "👑 مقام‌ها (با ریپلای یا یوزرنیم، با مدت اختیاری برای مقام موقت):\n/addowner و /delowner ← مالک\n/addadmin و /deladmin ← مدیر (فقط مالک)\n/special و /unspecial ← عضو ویژه\n/exempt و /unexempt ← معاف از قفل‌ها\nمثال: /addadmin @user 7d ← مدیر موقت برای ۷ روز",
    "entry": "🚪 ورود به گروه:\n/setwelcome متن و /setgoodbye متن (با {name} و {group})\nروشن و خاموش: «تنظیمات پیشرفته ← خوش آمد / خداحافظی»\nقفل «ربات»: ربات اضافه‌شده توسط غیرمدیر حذف می‌شود.\nپاکسازی پیام ورود و خروج: «تنظیمات پیشرفته ← پاکسازی ورود/خروج»\n\nاد اجباری، عضویت اجباری و احراز هویت: مرحله‌ی بعد",
    "treason": "🔰 ضد خیانت ادمین: مرحله‌ی بعد",
    "stats": "📊 آمار ۲۴ ساعت، هفته و ماه: مرحله‌ی بعد.\nفعلا /me مشخصات شما را نشان می‌دهد.",
    "tools": "🧰 ابزارها:\n/setrules متن ← ثبت قوانین، /rules ← نمایش\n/pin و /unpin ← سنجاق (با ریپلای)\n/clean 50 ← پاکسازی ۵۰ پیام آخر\n/report ← گزارش به مدیران (با ریپلای)\n/setreply کلمه | جواب و /delreply کلمه\n/ping ← سرعت ربات\n/id ← شناسه، /time ← ساعت",
    "panel": "🎛 کلمه‌ی «پنل» را داخل گروه بفرستید: قفل‌ها، سختگیرانه، لیست‌ها، تنظیمات پیشرفته و راهنما.",
    "sched": "⏱ پیام زمان‌دار: مرحله‌ی بعد",
}

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data2.json")
try:
    with open(DATA_FILE, encoding="utf-8") as f:
        DB = json.load(f)
except Exception:
    DB = {}

MSG_AUTHORS = {}
FLOOD = {}
REPEAT = {}
WELCOMED = {}
TASKS = set()
_cache = {}


def save():
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(DB, f, ensure_ascii=False)
    except Exception as e:
        logging.error("save failed: %s", e)


def chat_db(cid):
    d = DB.setdefault(str(cid), {})
    roles = d.setdefault("roles", {})
    for r in ROLES:
        roles.setdefault(r, {})
    d.setdefault("banned", [])
    for k in ("warns", "names", "unames", "autoreply", "muted", "filters"):
        d.setdefault(k, {})
    d.setdefault("welcome", True)
    d.setdefault("goodbye", False)
    d.setdefault("welcome_text", DEFAULT_WELCOME)
    d.setdefault("goodbye_text", DEFAULT_GOODBYE)
    d.setdefault("rules", "")
    d.setdefault("warn_max", 3)
    d.setdefault("warn_act", "mute24")
    d.setdefault("mute_min", 60)
    d.setdefault("flood_n", 0)
    d.setdefault("flood_s", 5)
    d.setdefault("flood_act", 2)
    d.setdefault("repeat_n", 0)
    d.setdefault("repeat_act", 2)
    d.setdefault("long_len", 500)
    d.setdefault("night", 0)
    d.setdefault("svc", 0)
    locks = d.setdefault("locks", {})
    for k, _ in LOCKS:
        locks.setdefault(k, DEFAULT_LOCKS.get(k, 0))
    return d


class Who:
    def __init__(self, uid, name="", username=None):
        self.id = uid
        self.full_name = name or str(uid)
        self.username = username
        self.is_bot = False


def remember(d, u):
    name = u.full_name or str(u.id)
    if u.username:
        name += f" (@{u.username})"
        d["unames"][u.username.lower()] = u.id
    if d["names"].get(str(u.id)) != name:
        d["names"][str(u.id)] = name
        return True
    return False


def label(d, uid):
    return d["names"].get(str(uid), str(uid))


def mention(u):
    return f"@{u.username}" if u.username else u.full_name


def spawn(coro):
    t = asyncio.create_task(coro)
    TASKS.add(t)
    t.add_done_callback(TASKS.discard)


def cycle(order, cur):
    cur = cur if cur in order else order[0]
    return order[(order.index(cur) + 1) % len(order)]


def onoff(v):
    return "روشن" if v else "خاموش"


DUR_RE = re.compile(r"^(\d+)([smhd])$", re.I)


def parse_dur(tok):
    m = DUR_RE.match(tok)
    if not m:
        return None
    return int(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2).lower()]


def fmt_dur(sec):
    sec = int(sec)
    if sec >= 86400:
        return f"{sec // 86400} روز"
    if sec >= 3600:
        return f"{sec // 3600} ساعت"
    if sec >= 60:
        return f"{sec // 60} دقیقه"
    return f"{sec} ثانیه"


def role_has(d, role, uid):
    r = d["roles"][role]
    k = str(uid)
    if k not in r:
        return False
    exp = r[k]
    if exp and exp < time.time():
        del r[k]
        return False
    return True


def role_uids(d, role):
    return [int(k) for k in list(d["roles"][role]) if role_has(d, role, int(k))]


def is_muted(d, uid):
    k = str(uid)
    if k not in d["muted"]:
        return False
    exp = d["muted"][k]
    if exp and exp < time.time():
        del d["muted"][k]
        return False
    return True


async def api_status(context, cid, uid):
    hit = _cache.get((cid, uid))
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    st = ""
    try:
        m = await context.bot.get_chat_member(cid, uid)
        st = str(getattr(m.status, "value", m.status)).lower()
    except Exception:
        pass
    _cache[(cid, uid)] = (time.time(), st)
    return st


async def is_admin(context, cid, uid):
    d = chat_db(cid)
    if role_has(d, "owners", uid) or role_has(d, "admins", uid):
        return True
    return (await api_status(context, cid, uid)) in ADMIN_STATUSES


async def is_owner(context, cid, uid):
    d = chat_db(cid)
    if role_has(d, "owners", uid):
        return True
    return (await api_status(context, cid, uid)) in OWNER_STATUSES


def night_active(d):
    p = NIGHTS[d["night"]] if d["night"] < len(NIGHTS) else None
    if not p:
        return False
    h = datetime.now(timezone(timedelta(minutes=210))).hour
    lo, hi = p
    return (lo <= h < hi) if lo < hi else (h >= lo or h < hi)


def b(text, data):
    return Btn(text, callback_data=data)


def grid(items, per=2):
    return [items[i:i + per] for i in range(0, len(items), per)]


def back_row(c, to="main"):
    return [b("◄ بازگشت", f"p:{to}:{c}")]


def main_kb(c):
    return Markup([
        [b("قفل ها", f"p:locks1:{c}"), b("سختگیرانه", f"p:strict:{c}")],
        [b("لیست ها", f"p:lists:{c}"), b("تنظیمات پیشرفته", f"p:adv:{c}")],
        [b("راهنما", f"p:help:{c}"), b("• بستن", f"p:close:{c}")],
    ])


def locks_kb(d, c, page):
    items = LOCKS[(page - 1) * 10: page * 10]
    btns = [b(f"{ICONS[d['locks'][k]]} {name}", f"k:{k}:{c}") for k, name in items]
    nav = []
    if page > 1:
        nav.append(b("◄ صفحه قبل", f"p:locks{page - 1}:{c}"))
    if page < 3:
        nav.append(b("صفحه بعد ►", f"p:locks{page + 1}:{c}"))
    return Markup(grid(btns) + [nav, back_row(c)])


def strict_kb(d, c):
    rows = []
    for key, name, lo, hi, step in STRICT:
        rows.append([
            b("➖", f"n:{key}-:{c}"),
            b(f"{name}: {d[key]}", f"n:{key}=:{c}"),
            b("➕", f"n:{key}+:{c}"),
        ])
    rows.append([b(f"مجازات رگباری: {MODE_NAMES[d['flood_act']]}", f"c:flood_act:{c}")])
    rows.append([b(f"مجازات تکراری: {MODE_NAMES[d['repeat_act']]}", f"c:repeat_act:{c}")])
    rows.append([b(f"مجازات سقف اخطار: {WARN_ACT_NAMES[d['warn_act']]}", f"c:warn_act:{c}")])
    rows.append(back_row(c))
    return Markup(rows)


def lists_kb(c):
    btns = [b(name, f"l:{k}:{c}") for k, name in LISTS]
    return Markup(grid(btns) + [back_row(c)])


def adv_kb(c):
    btns = [b(name, f"a:{k}:{c}") for k, name in ADV]
    return Markup(grid(btns) + [back_row(c)])


def help_kb(c):
    btns = [b(name, f"h:{k}:{c}") for k, name in HELP_ITEMS]
    return Markup(grid(btns) + [back_row(c)])


def locks_text(page):
    return (
        f"پنل تنظیمات گروه :\nپنل اصلی ← قفلها ← بخش {page}\n\n"
        "▫️ خاموش  🗑 حذف  ⚠️ اخطار  🔇 سکوت  🚫 بن\n"
        "هر دکمه را بزنید تا حالت بعدی انتخاب شود."
    )


def strict_text(d):
    return "✂️ منوی سختگیرانه\n\nبا ➖ و ➕ مقدارها را عوض کنید و با دکمه‌های پایین نوع مجازات را انتخاب کنید."


def adv_text(d):
    night = NIGHTS[d["night"]] if d["night"] < len(NIGHTS) else None
    night_s = f"{night[0]}:00 تا {night[1]}:00" if night else "خاموش"
    svc = f"{d['svc']} ثانیه" if d["svc"] else "خاموش"
    return (
        "〰 تنظیمات پیشرفته :\n\n"
        f"خوش آمدگویی : {onoff(d['welcome'])}\n"
        f"خداحافظی : {onoff(d['goodbye'])}\n"
        f"قفل شب : {night_s}\n"
        f"پاکسازی ورود/خروج : {svc}"
    )


def lists_text(d):
    return (
        "📋 لیست‌ها\n\n"
        f"مالکین : {len(role_uids(d, 'owners'))}\n"
        f"مدیران : {len(role_uids(d, 'admins'))}\n"
        f"ویژه ها : {len(role_uids(d, 'special'))}\n"
        f"معاف شدگان : {len(role_uids(d, 'exempt'))}\n"
        f"سکوت شدگان : {len(d['muted'])}\n"
        f"بن شدگان : {len(d['banned'])}\n"
        f"اخطار گرفتگان : {len(d['warns'])}\n"
        f"کلمات فیلتر : {len(d['filters'])}\n"
        f"پاسخ خودکار : {len(d['autoreply'])}"
    )


def list_text(d, key):
    title = dict(LISTS)[key]
    now = time.time()
    if key in ROLES:
        items = []
        for uid in role_uids(d, key):
            exp = d["roles"][key].get(str(uid), 0)
            extra = f" ⏳ {fmt_dur(exp - now)}" if exp else ""
            items.append(label(d, uid) + extra)
    elif key == "muted":
        items = []
        for k, exp in d["muted"].items():
            extra = f" ⏳ {fmt_dur(exp - now)}" if exp and exp > now else ""
            items.append(label(d, k) + extra)
    elif key == "banned":
        items = [label(d, u) for u in d["banned"]]
    elif key == "warns":
        items = [f"{label(d, u)} : {n}" for u, n in d["warns"].items()]
    elif key == "filters":
        items = [f"{w} ({MODE_NAMES[m]})" for w, m in d["filters"].items()]
    else:
        items = [f"{k} ← {v[:40]}" for k, v in d["autoreply"].items()]
    body = "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1)) or "خالی است."
    return f"📋 {title}\n\n{body}"


#END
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
    note = None
    try:
        if kind == "p":
            if arg == "main":
                await show(q, context, cid, PANEL_TEXT, main_kb(cid))
            elif arg.startswith("locks"):
                page = int(arg[5:] or 1)
                await show(q, context, cid, locks_text(page), locks_kb(d, cid, page))
            elif arg == "strict":
                await show(q, context, cid, strict_text(d), strict_kb(d, cid))
            elif arg == "lists":
                await show(q, context, cid, lists_text(d), lists_kb(cid))
            elif arg == "adv":
                await show(q, context, cid, adv_text(d), adv_kb(cid))
            elif arg == "help":
                await show(q, context, cid, "📚 راهنمای ربات صفحه اصلی :", help_kb(cid))
            elif arg == "close":
                try:
                    await q.message.delete()
                except Exception:
                    await show(q, context, cid, "پنل بسته شد.", None)

        elif kind == "k":
            if arg in d["locks"]:
                d["locks"][arg] = (d["locks"][arg] + 1) % 5
                save()
                page = LOCK_PAGE[arg]
                await show(q, context, cid, locks_text(page), locks_kb(d, cid, page))

        elif kind == "n":
            sign, key = arg[-1], arg[:-1]
            row = next((r for r in STRICT if r[0] == key), None)
            if row and sign in "+-":
                _, _, lo, hi, step = row
                d[key] = max(lo, min(hi, d[key] + (step if sign == "+" else -step)))
                save()
                await show(q, context, cid, strict_text(d), strict_kb(d, cid))

        elif kind == "c":
            if arg in ("flood_act", "repeat_act"):
                d[arg] = cycle([2, 3, 4], d[arg])
            elif arg == "warn_act":
                d[arg] = cycle(["mute24", "ban"], d[arg])
            save()
            await show(q, context, cid, strict_text(d), strict_kb(d, cid))

        elif kind == "l":
            if arg in dict(LISTS):
                await show(q, context, cid, list_text(d, arg), Markup([back_row(cid, "lists")]))

        elif kind == "a":
            if arg in ("welcome", "goodbye"):
                d[arg] = not d[arg]
            elif arg == "night":
                d["night"] = (d["night"] + 1) % len(NIGHTS)
            elif arg == "svc":
                d["svc"] = cycle(SVCS, d["svc"])
            else:
                note = SOON
            if not note:
                save()
                await show(q, context, cid, adv_text(d), adv_kb(cid))

        elif kind == "h":
            await show(q, context, cid, HELP.get(arg, SOON), Markup([back_row(cid, "help")]))
    finally:
        await safe_answer(q, note, bool(note))


def start_kb():
    if ADD_LINK:
        add = Btn(f"➕ افزودن {BOT_NAME} به گروه", url=ADD_LINK)
    else:
        add = b(f"➕ افزودن {BOT_NAME} به گروه", "x:add:0")
    return Markup([[add], [b("📖 راهنمای دستورات", "x:help:0")]])


def pv_help_kb():
    btns = [b(name, f"x:{k}:0") for k, name in HELP_ITEMS]
    return Markup(grid(btns) + [[b("◄ بازگشت", "x:back:0")]])


async def show_pv(q, context, text, markup):
    msg = q.message
    try:
        await context.bot.edit_message_text(
            text, chat_id=msg.chat_id, message_id=msg.message_id, reply_markup=markup
        )
    except Exception as e:
        logging.warning("pv edit failed: %s", e)
        await context.bot.send_message(msg.chat_id, text, reply_markup=markup)


async def on_pv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    arg = (q.data or "").split(":")[1]
    await safe_answer(q)
    if arg == "add":
        uname = context.bot.username or ""
        await context.bot.send_message(
            q.message.chat_id,
            "➕ برای افزودن ربات به گروه:\n"
            "1️⃣ داخل گروه، گزینه‌ی افزودن عضو را بزنید\n"
            f"2️⃣ یوزرنیم ربات (@{uname}) را جستجو و اضافه کنید\n"
            "3️⃣ ربات را ادمین کنید (دسترسی حذف پیام و محدود کردن اعضا)\n"
            "4️⃣ پیام فعال‌شدن توی گروه میاد ✅",
        )
    elif arg == "help":
        await show_pv(q, context, "📚 راهنمای دستورات :", pv_help_kb())
    elif arg == "back":
        await show_pv(q, context, START_TEXT, start_kb())
    elif arg in HELP:
        await show_pv(q, context, HELP[arg], Markup([[b("◄ بازگشت", "x:help:0")]]))


#END
ALIASES = {
    "بن": "ban", "حذف بن": "unban", "سیک": "kick", "اخراج": "kick",
    "سکوت": "mute", "حذف سکوت": "unmute", "اخطار": "warn",
    "حذف اخطار": "unwarn", "حذف همه اخطار": "clearwarns", "حذف پیام": "del",
    "قوانین": "rules", "پینگ": "ping", "پنل": "panel", "راهنما": "help",
    "سنجاق": "pin", "حذف سنجاق": "unpin", "آیدی": "id", "ایدی": "id",
    "ساعت": "time", "پاکسازی": "clean", "گزارش": "report",
}
EXACT_ONLY = {"پنل", "راهنما", "قوانین", "پینگ", "آیدی", "ایدی", "ساعت", "گزارش"}
NEEDS_TARGET = {
    "ban", "unban", "kick", "mute", "unmute", "warn", "unwarn", "clearwarns", "del",
    "addowner", "delowner", "addadmin", "deladmin", "special", "unspecial",
    "exempt", "unexempt",
}
ROLECMDS = {
    "addowner": ("owners", True), "delowner": ("owners", False),
    "addadmin": ("admins", True), "deladmin": ("admins", False),
    "special": ("special", True), "unspecial": ("special", False),
    "exempt": ("exempt", True), "unexempt": ("exempt", False),
}
ACTION_WORDS = {
    "delete": 1, "حذف": 1, "warn": 2, "اخطار": 2,
    "mute": 3, "سکوت": 3, "ban": 4, "بن": 4,
}


def parse_cmd(text):
    t = text.strip()
    if t.startswith("/"):
        parts = t.split(None, 1)
        cmd = parts[0][1:].split("@")[0].lower()
        return cmd, (parts[1] if len(parts) > 1 else "")
    for alias in sorted(ALIASES, key=len, reverse=True):
        if alias in EXACT_ONLY:
            if t == alias:
                return ALIASES[alias], ""
        elif t == alias or t.startswith(alias + " "):
            return ALIASES[alias], t[len(alias):].strip()
    return None, ""


def resolve_target(msg, d, args):
    r = msg.reply_to_message
    if r is not None:
        if r.from_user is not None:
            return r.from_user
        hit = MSG_AUTHORS.get((msg.chat_id, r.message_id))
        if hit:
            return Who(*hit)
    for a in args or []:
        a2 = a.lstrip("@").lower()
        if a2.isdigit():
            return Who(int(a2), d["names"].get(a2, a2))
        if a2 in d["unames"]:
            uid = d["unames"][a2]
            return Who(uid, d["names"].get(str(uid), a2), a2)
    return None


async def ctx_target(update, context, d, args, protect=True):
    msg = update.effective_message
    t = resolve_target(msg, d, [a for a in args if parse_dur(a) is None])
    if not t:
        await msg.reply_text(NEED_TARGET)
        return None
    if protect and await is_admin(context, msg.chat_id, t.id):
        await msg.reply_text("🛡 مدیرها در برابر این دستور محافظت می‌شوند.")
        return None
    remember(d, t)
    return t


async def do_ban(context, cid, user, d, kick=False):
    if not kick and user.id not in d["banned"]:
        d["banned"].append(user.id)
    try:
        await context.bot.ban_chat_member(cid, user.id)
        if kick:
            await context.bot.unban_chat_member(cid, user.id, only_if_banned=True)
    except Exception as e:
        logging.warning("ban failed: %s", e)


async def add_warn(context, cid, user, d, reason=""):
    remember(d, user)
    key = str(user.id)
    n = d["warns"].get(key, 0) + 1
    text = f"⚠️ اخطار {n} از {d['warn_max']} برای {label(d, user.id)}"
    if reason:
        text += f"\nدلیل: {reason}"
    if n >= d["warn_max"]:
        d["warns"].pop(key, None)
        if d["warn_act"] == "ban":
            await do_ban(context, cid, user, d)
            text += "\n🚫 به‌دلیل رسیدن به سقف اخطار بن شد."
        else:
            d["muted"][key] = time.time() + 86400
            text += "\n🔇 به‌دلیل رسیدن به سقف اخطار ۲۴ ساعت سکوت شد."
    else:
        d["warns"][key] = n
    save()
    await context.bot.send_message(cid, text)


async def punish(context, cid, user, d, mode, reason):
    remember(d, user)
    if mode == 2:
        await add_warn(context, cid, user, d, reason)
    elif mode == 3:
        d["muted"][str(user.id)] = time.time() + d["mute_min"] * 60
        save()
        await context.bot.send_message(
            cid, f"🔇 {label(d, user.id)} به مدت {d['mute_min']} دقیقه سکوت شد.\nدلیل: {reason}"
        )
    elif mode == 4:
        await do_ban(context, cid, user, d)
        save()
        await context.bot.send_message(cid, f"🚫 {label(d, user.id)} بن شد.\nدلیل: {reason}")


async def c_ban(update, context, d, cmd, rest, args):
    msg = update.effective_message
    t = await ctx_target(update, context, d, args)
    if not t:
        return
    await do_ban(context, msg.chat_id, t, d)
    save()
    await msg.reply_text(f"🚫 {label(d, t.id)} بن شد.")


async def c_unban(update, context, d, cmd, rest, args):
    msg = update.effective_message
    t = await ctx_target(update, context, d, args, protect=False)
    if not t:
        return
    if t.id in d["banned"]:
        d["banned"].remove(t.id)
    try:
        await context.bot.unban_chat_member(msg.chat_id, t.id, only_if_banned=True)
    except Exception as e:
        logging.warning("unban failed: %s", e)
    save()
    await msg.reply_text(f"✅ بن {label(d, t.id)} برداشته شد.")


async def c_kick(update, context, d, cmd, rest, args):
    msg = update.effective_message
    t = await ctx_target(update, context, d, args)
    if not t:
        return
    await do_ban(context, msg.chat_id, t, d, kick=True)
    await msg.reply_text(f"👢 {label(d, t.id)} از گروه اخراج شد.")


async def c_mute(update, context, d, cmd, rest, args):
    msg = update.effective_message
    t = await ctx_target(update, context, d, args)
    if not t:
        return
    dur = next((parse_dur(a) for a in args if parse_dur(a)), None)
    d["muted"][str(t.id)] = time.time() + dur if dur else 0
    save()
    extra = f" ({fmt_dur(dur)})" if dur else " (همیشگی)"
    await msg.reply_text(f"🔇 {label(d, t.id)} سکوت شد{extra}.")


async def c_unmute(update, context, d, cmd, rest, args):
    msg = update.effective_message
    t = await ctx_target(update, context, d, args, protect=False)
    if not t:
        return
    d["muted"].pop(str(t.id), None)
    save()
    await msg.reply_text(f"🔊 سکوت {label(d, t.id)} برداشته شد.")


async def c_warn(update, context, d, cmd, rest, args):
    t = await ctx_target(update, context, d, args)
    if t:
        await add_warn(context, update.effective_message.chat_id, t, d)


async def c_unwarn(update, context, d, cmd, rest, args):
    msg = update.effective_message
    t = await ctx_target(update, context, d, args, protect=False)
    if not t:
        return
    k = str(t.id)
    n = d["warns"].get(k, 0) - 1
    if n > 0:
        d["warns"][k] = n
    else:
        d["warns"].pop(k, None)
    save()
    await msg.reply_text(f"✅ یک اخطار {label(d, t.id)} حذف شد.")


async def c_clearwarns(update, context, d, cmd, rest, args):
    msg = update.effective_message
    t = await ctx_target(update, context, d, args, protect=False)
    if not t:
        return
    d["warns"].pop(str(t.id), None)
    save()
    await msg.reply_text(f"✅ همه‌ی اخطارهای {label(d, t.id)} حذف شد.")


async def c_del(update, context, d, cmd, rest, args):
    msg = update.effective_message
    if not msg.reply_to_message:
        await msg.reply_text("روی پیامی که می‌خواهید حذف شود ریپلای کنید.")
        return
    for mid in (msg.reply_to_message.message_id, msg.message_id):
        try:
            await context.bot.delete_message(msg.chat_id, mid)
        except Exception as e:
            logging.warning("del failed: %s", e)


async def c_role(update, context, d, cmd, rest, args):
    msg = update.effective_message
    role, add = ROLECMDS[cmd]
    if role in ("owners", "admins") and not await is_owner(context, msg.chat_id, msg.from_user.id):
        await msg.reply_text("فقط مالک می‌تواند مالک و مدیر را تغییر دهد.")
        return
    t = await ctx_target(update, context, d, args, protect=False)
    if not t:
        return
    extra = ""
    if add:
        dur = next((parse_dur(a) for a in args if parse_dur(a)), None)
        d["roles"][role][str(t.id)] = time.time() + dur if dur else 0
        if dur:
            extra = f" (موقت: {fmt_dur(dur)})"
    else:
        d["roles"][role].pop(str(t.id), None)
    save()
    await msg.reply_text(f"✅ انجام شد: {label(d, t.id)}{extra}")


async def c_filter(update, context, d, cmd, rest, args):
    msg = update.effective_message
    if not args:
        await msg.reply_text("مثال: /filter کلمه warn")
        return
    if cmd == "unfilter":
        d["filters"].pop(rest.strip().lower(), None)
        save()
        await msg.reply_text("✅ از فیلتر حذف شد.")
        return
    mode = 1
    words = args
    if len(args) > 1 and args[-1].lower() in ACTION_WORDS:
        mode = ACTION_WORDS[args[-1].lower()]
        words = args[:-1]
    d["filters"][" ".join(words).lower()] = mode
    save()
    await msg.reply_text(f"✅ به فیلتر اضافه شد (اقدام: {MODE_NAMES[mode]}).")


async def c_text(update, context, d, cmd, rest, args):
    msg = update.effective_message
    key = {"setwelcome": "welcome_text", "setgoodbye": "goodbye_text", "setrules": "rules"}[cmd]
    if not rest.strip():
        await msg.reply_text("بعد از دستور متن را بنویسید. در خوش‌آمد و خداحافظی می‌توانید {name} و {group} بگذارید.")
        return
    d[key] = rest.strip()
    save()
    await msg.reply_text("✅ ثبت شد.")


async def c_rules(update, context, d, cmd, rest, args):
    await update.effective_message.reply_text(d["rules"] or "قوانینی ثبت نشده است.")


async def c_pin(update, context, d, cmd, rest, args):
    msg = update.effective_message
    try:
        if cmd == "pin":
            if not msg.reply_to_message:
                await msg.reply_text("روی پیام مورد نظر ریپلای کنید.")
                return
            await context.bot.pin_chat_message(msg.chat_id, msg.reply_to_message.message_id)
        else:
            await context.bot.unpin_chat_message(msg.chat_id)
    except Exception as e:
        logging.warning("pin failed: %s", e)
        await msg.reply_text("انجام نشد. ربات باید دسترسی سنجاق داشته باشد.")


async def c_clean(update, context, d, cmd, rest, args):
    msg = update.effective_message
    top = msg.message_id
    if msg.reply_to_message:
        ids = list(range(msg.reply_to_message.message_id, top + 1))
    elif args and args[0].isdigit():
        n = min(int(args[0]), 200)
        ids = list(range(top - n, top + 1))
    else:
        await msg.reply_text("مثال: /clean 50 یا روی یک پیام ریپلای کنید و /clean بفرستید.")
        return
    ids = [i for i in ids[-201:] if i > 0]
    deleted = 0
    for mid in ids:
        try:
            await context.bot.delete_message(msg.chat_id, mid)
            deleted += 1
        except Exception:
            pass
    await context.bot.send_message(msg.chat_id, f"🧹 {deleted} پیام پاک شد.")


async def c_report(update, context, d, cmd, rest, args):
    msg = update.effective_message
    user = update.effective_user
    remember(d, user)
    t = resolve_target(msg, d, args)
    who = label(d, t.id) if t else "نامشخص"
    uids = role_uids(d, "owners") + role_uids(d, "admins")
    mods = " ، ".join(label(d, u) for u in uids) or "مدیران"
    await context.bot.send_message(
        msg.chat_id, f"🚨 گزارش از {label(d, user.id)} علیه {who}\nمدیران: {mods}"
    )


async def c_reply(update, context, d, cmd, rest, args):
    msg = update.effective_message
    if cmd == "setreply":
        if "|" not in rest:
            await msg.reply_text("مثال: /setreply کلمه | جواب")
            return
        key, val = [x.strip() for x in rest.split("|", 1)]
        if not key or not val:
            await msg.reply_text("مثال: /setreply کلمه | جواب")
            return
        d["autoreply"][key.lower()] = val
        save()
        await msg.reply_text("✅ پاسخ خودکار ثبت شد.")
    else:
        if d["autoreply"].pop(rest.strip().lower(), None) is not None:
            save()
            await msg.reply_text("✅ پاسخ خودکار حذف شد.")
        else:
            await msg.reply_text("چنین کلمه‌ای ثبت نشده است.")


async def c_ping(update, context, d, cmd, rest, args):
    t0 = time.time()
    try:
        await context.bot.get_me()
    except Exception:
        pass
    await update.effective_message.reply_text(f"🏓 {int((time.time() - t0) * 1000)} میلی‌ثانیه")


async def c_info(update, context, d, cmd, rest, args):
    msg = update.effective_message
    user = update.effective_user
    remember(d, user)
    if cmd == "id":
        text = f"🆔 {user.id}"
        r = msg.reply_to_message
        if r is not None and r.from_user is not None:
            text += f"\n🆔 کاربر ریپلای‌شده: {r.from_user.id}"
        await msg.reply_text(text)
    elif cmd == "time":
        now = datetime.now(timezone(timedelta(minutes=210)))
        await msg.reply_text("🕒 " + now.strftime("%H:%M  %Y-%m-%d"))
    else:
        role = "مدیر" if await is_admin(context, msg.chat_id, user.id) else "عضو"
        await msg.reply_text(
            f"👤 {label(d, user.id)}\n🆔 {user.id}\nنقش : {role}\n"
            f"اخطار : {d['warns'].get(str(user.id), 0)}/{d['warn_max']}"
        )


async def c_panel(update, context, d, cmd, rest, args):
    msg, user = update.effective_message, update.effective_user
    if not role_uids(d, "owners") and not role_uids(d, "admins"):
        remember(d, user)
        d["roles"]["owners"][str(user.id)] = 0
        save()
    if not await is_admin(context, msg.chat_id, user.id):
        await msg.reply_text("فقط مدیران می‌توانند از پنل استفاده کنند.")
        return
    await msg.reply_text(PANEL_TEXT, reply_markup=main_kb(msg.chat_id))


async def c_help(update, context, d, cmd, rest, args):
    msg = update.effective_message
    await msg.reply_text("📚 راهنمای ربات صفحه اصلی :", reply_markup=help_kb(msg.chat_id))


COMMANDS = {
    "ban": (c_ban, 1), "unban": (c_unban, 1), "kick": (c_kick, 1),
    "mute": (c_mute, 1), "unmute": (c_unmute, 1),
    "warn": (c_warn, 1), "unwarn": (c_unwarn, 1), "clearwarns": (c_clearwarns, 1),
    "del": (c_del, 1),
    "filter": (c_filter, 1), "unfilter": (c_filter, 1),
    "setwelcome": (c_text, 1), "setgoodbye": (c_text, 1), "setrules": (c_text, 1),
    "pin": (c_pin, 1), "unpin": (c_pin, 1), "clean": (c_clean, 1),
    "setreply": (c_reply, 1), "delreply": (c_reply, 1),
    "help": (c_help, 1), "panel": (c_panel, 0),
    "rules": (c_rules, 0), "report": (c_report, 0), "ping": (c_ping, 0),
    "id": (c_info, 0), "me": (c_info, 0), "time": (c_info, 0),
}
for _name in ROLECMDS:
    COMMANDS[_name] = (c_role, 1)


async def on_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat, user = update.effective_message, update.effective_chat, update.effective_user
    if msg is None or not msg.text or user is None or user.is_bot:
        return
    cmd, rest = parse_cmd(msg.text)
    if cmd is None:
        return
    if chat.type == ChatType.PRIVATE:
        if cmd == "start":
            await msg.reply_text(START_TEXT, reply_markup=start_kb())
        elif cmd == "help":
            await msg.reply_text("📚 راهنمای دستورات :", reply_markup=pv_help_kb())
        elif cmd == "id":
            await msg.reply_text(f"🆔 {user.id}")
        elif cmd == "ping":
            await msg.reply_text("🏓 آنلاینم!")
        return
    if chat.type not in GROUP_TYPES or cmd not in COMMANDS:
        return
    d = chat_db(chat.id)
    args = rest.split()
    func, level = COMMANDS[cmd]
    is_slash = msg.text.strip().startswith("/")
    if level >= 1:
        if not await is_admin(context, chat.id, user.id):
            return
        if not is_slash and cmd in NEEDS_TARGET:
            if not msg.reply_to_message and not any(a.startswith("@") or a.isdigit() for a in args):
                return
    await func(update, context, d, cmd, rest, args)


#END
async def delayed_delete(msg, secs):
    await asyncio.sleep(secs)
    try:
        await msg.delete()
    except Exception:
        pass


async def welcome_user(context, cid, u, d, title=""):
    key = (cid, u.id)
    now = time.time()
    if now - WELCOMED.get(key, 0) < 60:
        return
    WELCOMED[key] = now
    remember(d, u)
    save()
    if d["welcome"]:
        text = d["welcome_text"].replace("{name}", mention(u)).replace("{group}", title or "")
        try:
            await context.bot.send_message(cid, text)
        except Exception as e:
            logging.warning("welcome failed: %s", e)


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
            role = "owners" if status in OWNER_STATUSES else "admins"
            d["roles"][role].setdefault(str(u.id), 0)
    except Exception as e:
        logging.warning("get admins failed: %s", e)
    adder = msg.from_user
    if adder and not adder.is_bot and not role_uids(d, "owners"):
        remember(d, adder)
        d["roles"]["owners"][str(adder.id)] = 0
    save()
    owners = "\n".join(f"▸ {label(d, u)}" for u in role_uids(d, "owners")) or "▸ ثبت نشد"
    admins = "\n".join(f"▸ {label(d, u)}" for u in role_uids(d, "admins")) or "▸ ثبت نشد"
    await context.bot.send_message(
        cid,
        f"🔰 {BOT_NAME} با موفقیت در گروه نصب شد\n\n"
        f"➕ مالک گروه:\n{owners}\n\n"
        f"➕ ادمین های گروه:\n{admins}\n\n"
        "🛠 بطور پیشفرض قفل های زیر فعال شد :\n\n"
        "✅ قفل لینک\n✅ قفل هایپر لینک\n✅ قفل فایل\n✅ قفل ربات\n✅ قفل سرویس کوارک\n✅ خوش آمدگویی\n\n"
        "📚 برای مشاهده راهنما کلمه «راهنما» را ارسال نمایید\n"
        "⚙️ برای دریافت پنل تنظیمات کلمه «پنل» را ارسال نمایید",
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
    title = msg.chat.title or ""
    for u in msg.new_chat_members:
        if u.is_bot and d["locks"]["bot"] and not adder_ok:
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
        if not u.is_bot:
            await welcome_user(context, cid, u, d, title)


async def on_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cm = update.chat_member
    if cm is None:
        return
    old = str(getattr(cm.old_chat_member.status, "value", cm.old_chat_member.status))
    new = str(getattr(cm.new_chat_member.status, "value", cm.new_chat_member.status))
    if old in ("left", "kicked") and new in ("member", "restricted"):
        u = cm.new_chat_member.user
        if u.is_bot or u.id == context.bot.id:
            return
        await welcome_user(context, cm.chat.id, u, chat_db(cm.chat.id), cm.chat.title)


LINK_RE = re.compile(r"(https?://|www\.|t\.me/|\b[\w-]+\.(?:com|ir|org|net|me|io|info|xyz)\b)", re.I)
USER_RE = re.compile(r"@\w{3,}")
TAG_RE = re.compile(r"#\w+")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
PHONE_RE = re.compile(r"(\+?\d[\d\s\-]{8,}\d)")
EN_RE = re.compile(r"[A-Za-z]")
FA_RE = re.compile(r"[\u0600-\u06FF]")


async def enforce(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat, user = update.effective_message, update.effective_chat, update.effective_user
    if msg is None or chat is None or user is None or chat.type not in GROUP_TYPES:
        return
    if user.id == context.bot.id:
        return
    d = chat_db(chat.id)
    L = d["locks"]
    edited = update.edited_message is not None

    async def kill():
        try:
            await msg.delete()
        except Exception as e:
            logging.warning("delete failed: %s", e)

    service = bool(msg.new_chat_members or msg.left_chat_member or msg.pinned_message
                   or msg.new_chat_title or msg.new_chat_photo or msg.delete_chat_photo)
    if service:
        gone = msg.left_chat_member
        if gone and d["goodbye"] and not gone.is_bot:
            text = d["goodbye_text"].replace("{name}", mention(gone)).replace("{group}", chat.title or "")
            try:
                await context.bot.send_message(chat.id, text)
            except Exception as e:
                logging.warning("goodbye failed: %s", e)
        if L["service"]:
            await kill()
        elif d["svc"] and (msg.new_chat_members or gone):
            spawn(delayed_delete(msg, d["svc"]))
        return

    new_user = str(user.id) not in d["names"]
    MSG_AUTHORS[(chat.id, msg.message_id)] = (user.id, user.full_name, user.username)
    if len(MSG_AUTHORS) > 5000:
        for _ in range(500):
            MSG_AUTHORS.pop(next(iter(MSG_AUTHORS)))
    if remember(d, user):
        save()

    if await is_admin(context, chat.id, user.id):
        return

    if new_user and d["welcome"] and not user.is_bot and not edited:
        await welcome_user(context, chat.id, user, d, chat.title)

    if role_has(d, "special", user.id) or role_has(d, "exempt", user.id):
        return

    if is_muted(d, user.id) or user.id in d["banned"] or night_active(d):
        await kill()
        return

    text = msg.text or msg.caption or ""
    low = text.lower()

    if d["flood_n"] and not edited:
        now = time.time()
        fkey = (chat.id, user.id)
        hist = [t for t in FLOOD.get(fkey, []) if now - t < d["flood_s"]]
        hist.append(now)
        FLOOD[fkey] = hist
        if len(hist) > d["flood_n"]:
            FLOOD[fkey] = []
            await kill()
            await punish(context, chat.id, user, d, d["flood_act"], "ارسال پیام رگباری")
            return

    if d["repeat_n"] and text and not edited:
        rkey = (chat.id, user.id)
        last, count = REPEAT.get(rkey, ("", 0))
        count = count + 1 if last == low else 1
        REPEAT[rkey] = (low, count)
        if count >= d["repeat_n"]:
            REPEAT[rkey] = ("", 0)
            await kill()
            await punish(context, chat.id, user, d, d["repeat_act"], "ارسال پیام تکراری")
            return

    for word, mode in d["filters"].items():
        if word in low:
            await kill()
            if mode >= 2:
                await punish(context, chat.id, user, d, mode, f"کلمه‌ی فیلترشده: {word}")
            return

    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    types = {str(getattr(e.type, "value", e.type)) for e in ents}
    forwarded = getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None)
    hits = {
        "link": bool(LINK_RE.search(text) or "url" in types),
        "hyperlink": "text_link" in types,
        "mention": bool(USER_RE.search(text)),
        "hashtag": bool(TAG_RE.search(text)),
        "text": bool(msg.text and not msg.text.startswith("/")),
        "photo": bool(msg.photo),
        "video": bool(msg.video),
        "videonote": bool(msg.video_note),
        "sticker": bool(msg.sticker),
        "gif": bool(msg.animation),
        "voice": bool(msg.voice),
        "audio": bool(msg.audio),
        "file": bool(msg.document and not msg.animation),
        "contact": bool(msg.contact),
        "location": bool(msg.location),
        "game": bool(msg.game or msg.dice),
        "poll": bool(msg.poll),
        "buttons": bool(msg.reply_markup),
        "forward": bool(forwarded),
        "edit": edited,
        "editmedia": bool(edited and (msg.photo or msg.video or msg.document or msg.animation or msg.audio)),
        "emoji": bool(EMOJI_RE.search(text)),
        "phone": bool(PHONE_RE.search(text)),
        "english": bool(EN_RE.search(text)),
        "persian": bool(FA_RE.search(text)),
        "long": len(text) > d["long_len"],
        "bot": bool(user.is_bot),
        "hidden": bool(msg.sender_chat),
    }
    for key, name in LOCKS:
        mode = L[key]
        if mode and hits.get(key):
            await kill()
            if mode >= 2:
                await punish(context, chat.id, user, d, mode, f"قفل {name}")
            return


async def auto_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat = update.effective_message, update.effective_chat
    if msg is None or chat is None or chat.type not in GROUP_TYPES or not msg.text:
        return
    answer = chat_db(chat.id)["autoreply"].get(msg.text.strip().lower())
    if answer:
        await msg.reply_text(answer)


async def debug_updates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = update.effective_message
    if m is None or not m.text:
        logging.info("UPDATE: %s", str(update.to_dict())[:500])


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
    app.add_handler(TypeHandler(Update, debug_updates), group=-1)
    app.add_handler(MessageHandler(filters.TEXT, on_command))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_members))
    app.add_handler(CallbackQueryHandler(on_pv, pattern=r"^x:"))
    app.add_handler(CallbackQueryHandler(on_button, pattern=r"^[pknclah]:"))
    app.add_handler(ChatMemberHandler(on_chat_member, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, enforce), group=1)
    app.add_handler(
        MessageHandler(filters.TEXT & filters.ChatType.GROUPS & ~filters.COMMAND, auto_reply),
        group=2,
    )
    app.add_error_handler(on_error)
    app.run_polling(
        allowed_updates=["message", "edited_message", "callback_query", "chat_member"],
        bootstrap_retries=-1,
    )


if __name__ == "__main__":
    main()


#END
