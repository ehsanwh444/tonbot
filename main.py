import asyncio
import base64
import io
import json
import logging
import os
import random
import re
import time
import zlib
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton as Btn
from telegram import InlineKeyboardMarkup as Markup
from telegram import Update
from telegram.constants import ChatType
from telegram.ext import (
    ApplicationBuilder, ApplicationHandlerStop, CallbackQueryHandler,
    ChatMemberHandler, ContextTypes, MessageHandler, TypeHandler, filters,
)

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

try:
    import config
except ImportError:
    raise SystemExit("فایل config.py ساخته نشده است.")

TOKEN = config.TOKEN
ADD_LINK = getattr(config, "ADD_LINK", "https://k.zetser.ir/digianti1bot?startgroup=true")
OWNER_ID = int(getattr(config, "OWNER_ID", 1780244296))
BOT_NAME = "DIGI ANTI"
BASE_URL = "https://k.zetser.ir/bot"
BASE_FILE_URL = "https://k.zetser.ir/file/bot"

GROUP_TYPES = (ChatType.GROUP, ChatType.SUPERGROUP)
ADMIN_STATUSES = {"administrator", "creator", "owner", "admin"}
OWNER_STATUSES = {"creator", "owner"}
ROLES = ("owners", "admins", "special", "exempt")
ROLE_NAMES = {"owners": "مالک", "admins": "ادمین", "special": "عضو ویژه", "exempt": "معاف"}
PANEL_TEXT = "• لطفا بخش مورد نظر را انتخاب کنید :"
CLOSED_TEXT = "✅ پنل با موفقیت بسته شد."
NO_ADMIN = "فقط مدیران می‌توانند از پنل استفاده کنند."
DEFAULT_WELCOME = "🌹 {name} به گروه خوش آمدی!"
DEFAULT_GOODBYE = "👋 {name} از گروه رفت."
DEFAULT_FADD_TEXT = "{name} برای چت باید {n} نفر به گروه اضافه کنید. اد شده: {have}"
NEED_TARGET = (
    "کاربر شناسایی نشد. روی پیام او ریپلای کنید (او باید بعد از روشن شدن ربات حداقل یک پیام داده باشد)، "
    "یا یوزرنیم/آیدی بنویسید. مثال: بن @user"
)
START_TEXT = (
    f"🛡 سلام! به {BOT_NAME} خوش اومدی ✨\n\n"
    "من نگهبان حرفه‌ای گروهت هستم و کاملاً رایگانم 💚\n\n"
    "🚀 شروع خیلی ساده‌ست:\n"
    "1️⃣ با دکمه‌ی پایین منو به گروهت اضافه کن\n"
    "2️⃣ دسترسی‌های مدیریتی (حذف پیام و محدود کردن اعضا) رو بهم بده\n"
    "3️⃣ پیام فعال‌شدن تو گروه میاد ✅\n\n"
    "📖 برای دیدن راهنما و امکانات، داخل گروه کلمه‌ی «پنل» رو بفرست"
)
LOCKS_LEGEND = "▫️ خاموش  🗑 حذف  ⚠️ اخطار  🔇 سکوت  🚫 بن\nهر دکمه را بزنید تا حالت بعدی انتخاب شود."
ICONS = ["▫️", "🗑", "⚠️", "🔇", "🚫"]
MODE_NAMES = ["خاموش", "حذف", "اخطار", "سکوت", "بن"]
WARN_ACT_NAMES = {"mute24": "سکوت ۲۴ ساعته", "ban": "بن"}

EN = {
    "قفل ها": "🔒 Locks", "سختگیرانه": "✂️ Strict", "لیست ها": "📋 Lists",
    "تنظیمات پیشرفته": "⚙️ Advanced", "راهنما": "📖 Help", "• بستن": "• Close",
    "◄ بازگشت": "◄ Back", "◄ صفحه قبل": "◄ Prev", "صفحه بعد ►": "Next ►",
    PANEL_TEXT: "• Please choose a section :", CLOSED_TEXT: "✅ Panel closed successfully.",
    LOCKS_LEGEND: "▫️ Off  🗑 Delete  ⚠️ Warn  🔇 Mute  🚫 Ban\nTap a button to switch to the next mode.",
}

LOCKS = [
    ("link", "لینک", "Link"), ("hyperlink", "هایپر لینک", "Hyperlink"), ("mention", "منشن", "Mention"),
    ("hashtag", "هشتگ", "Hashtag"), ("text", "نوشتار", "Text"), ("photo", "عکس", "Photo"),
    ("video", "ویدیو", "Video"), ("videonote", "ویدیو مسیج", "Video note"), ("sticker", "استیکر", "Sticker"),
    ("gif", "گیف", "GIF"), ("voice", "ویس", "Voice"), ("audio", "موزیک", "Music"),
    ("file", "فایل", "File"), ("contact", "مخاطب", "Contact"), ("location", "لوکیشن", "Location"),
    ("game", "بازی", "Game"), ("poll", "نظرسنجی", "Poll"), ("buttons", "دکمه شیشه‌ای", "Inline buttons"),
    ("forward", "فوروارد", "Forward"), ("edit", "ویرایش پیام", "Edit message"), ("editmedia", "ویرایش رسانه", "Edit media"),
    ("service", "سرویس کوارک", "Service msgs"), ("emoji", "ایموجی", "Emoji"), ("phone", "شماره تلفن", "Phone number"),
    ("english", "حروف انگلیسی", "English text"), ("persian", "حروف فارسی", "Persian text"),
    ("long", "پیام طولانی", "Long message"), ("bot", "ربات", "Bots"), ("hidden", "هویت مخفی", "Hidden identity"),
]
LOCK_FA = {k: fa for k, fa, _ in LOCKS}
LOCK_EN = {k: en for k, _, en in LOCKS}
LOCK_PAGE = {k: i // 10 + 1 for i, (k, _, _) in enumerate(LOCKS)}
DEFAULT_LOCKS = {"link": 1, "hyperlink": 1, "file": 1, "bot": 1, "service": 1}

STRICT = [
    ("flood_n", "تعداد پیام رگباری (۰=خاموش)", 0, 30, 1),
    ("flood_s", "بازه‌ی رگباری (ثانیه)", 2, 60, 1),
    ("repeat_n", "پیام تکراری (۰=خاموش)", 0, 10, 1),
    ("warn_max", "سقف اخطار", 1, 20, 1),
    ("mute_min", "مدت سکوت مجازات (دقیقه)", 1, 1440, 10),
    ("long_len", "حداکثر طول پیام", 100, 4000, 100),
    ("calm_n", "حالت آرام: پیام در دقیقه (۰=خاموش)", 0, 500, 10),
    ("calm_s", "حالت آرام: فاصله‌ی پیام (ثانیه)", 2, 60, 1),
    ("calm_m", "حالت آرام: مدت (دقیقه)", 1, 60, 1),
]
FADD = [
    ("fadd_n", "تعداد اد لازم (۰=خاموش)", 0, 20, 1),
    ("fadd_m", "مهلت قبل از اجبار (دقیقه)", 0, 1440, 10),
]
CAP = [("cap_s", "مهلت احراز هویت (ثانیه)", 30, 600, 30)]
TRE = [("tr_n", "تعداد حذف مجاز", 1, 10, 1), ("tr_m", "بازه (دقیقه)", 1, 60, 1)]
NUMROWS, NUMPAGE = {}, {}
for _rows, _page in ((STRICT, "strict"), (FADD, "fadd"), (CAP, "cap"), (TRE, "treason")):
    for _r in _rows:
        NUMROWS[_r[0]] = _r
        NUMPAGE[_r[0]] = _page

LISTS = [
    ("owners", "مالکین"), ("admins", "مدیران"), ("special", "اعضای ویژه"),
    ("exempt", "لیست معاف"), ("muted", "سکوت شده‌ها"), ("banned", "بن شده‌ها"),
    ("warns", "لیست اخطار"), ("filters", "کلمات فیلتر"), ("autoreply", "پاسخ‌های خودکار"),
]
ADV = [
    ("welcome", "💬 خوش آمد", "💬 Welcome"), ("goodbye", "👋 خداحافظی", "👋 Goodbye"),
    ("night", "🌙 قفل شب", "🌙 Night lock"), ("svc", "🧹 پاکسازی ورود/خروج", "🧹 Clean join/leave"),
    ("forceadd", "🔮 اد اجباری", "🔮 Forced add"), ("forcejoin", "📮 عضویت اجباری", "📮 Forced join"),
    ("captcha", "🔎 احراز هویت", "🔎 Captcha"), ("treason", "🔰 ضد خیانت", "🔰 Anti-treason"),
    ("stats", "📊 آمار", "📊 Stats"), ("calm", "🤫 حالت آرام", "🤫 Calm mode"),
    ("sched", "⏱ پیام زمان‌دار", "⏱ Scheduled"), ("backup", "💾 بک‌آپ", "💾 Backup"),
    ("lang", "🌐 زبان", "🌐 Language"),
]
ADVPAGE = {
    "forceadd": "fadd", "forcejoin": "fj", "captcha": "cap", "treason": "treason",
    "stats": "stats", "calm": "strict", "sched": "sched", "backup": "backup",
}
NIGHTS = [None, (0, 7), (23, 7), (1, 8)]
SVCS = [0, 10, 30, 60]

HELP_ITEMS = [
    ("members", "مدیریت اعضا"), ("warns", "اخطارها"), ("spam", "ضد اسپم"),
    ("locks", "قفل‌ها"), ("filters", "فیلتر کلمات"), ("roles", "مقام‌ها"),
    ("entry", "ورود به گروه"), ("treason", "ضد خیانت"), ("stats", "آمار"),
    ("tools", "ابزارها"), ("panel", "پنل دکمه‌ای"), ("sched", "زمان‌دار و بک‌آپ"),
]
HELP = {
    "members": "👮 روی پیام کاربر ریپلای کنید و بنویسید:\nبن | حذف بن | سیک (اخراج)\nسکوت [مدت] ← مثلا: سکوت 30 دقیقه\nحذف سکوت | حذف پیام\n\nانگلیسی: /ban /unban /kick /mute 30m /unmute /del\nبدون ریپلای هم می‌شود: بن @user\nمدیرها در برابر این دستورها محافظت می‌شوند.",
    "warns": "⚠️ اخطار | حذف اخطار | حذف همه اخطار (با ریپلای)\nانگلیسی: /warn /unwarn /clearwarns\nسقف اخطار و مجازات آن (سکوت ۲۴ ساعته یا بن) از «پنل ← سختگیرانه».",
    "spam": "🛡 از «پنل ← سختگیرانه» با ➖ و ➕: ضد رگباری، ضد پیام تکراری، حداکثر طول پیام و حالت آرام خودکار (وقتی گروه شلوغ شد، هر عضو فقط هر چند ثانیه یک پیام می‌تواند بدهد).",
    "locks": "🔒 ۲۹ قفل از «پنل ← قفل ها». هر قفل پنج حالت دارد:\n▫️ خاموش ← 🗑 حذف ← ⚠️ اخطار ← 🔇 سکوت ← 🚫 بن\nقفل شب: «تنظیمات پیشرفته ← قفل شب» (به وقت ایران).",
    "filters": "🔤 /filter کلمه [اقدام]\nاقدام: delete، warn، mute یا ban (بدون اقدام = حذف)\n/unfilter کلمه ← حذف فیلتر\nلیست: «پنل ← لیست ها ← کلمات فیلتر»",
    "roles": "👑 روی پیام کاربر ریپلای کنید و بنویسید:\nمالک | ادمین | ویژه | معاف ← اعطای مقام\nحذف مالک | حذف ادمین | حذف ویژه | حذف معاف ← عزل\nمقام موقت: ادمین 7 روز\nافزودن مالک و ادمین فقط با مالک است.\nانگلیسی: /addowner /addadmin /special /exempt و /delowner /deladmin /unspecial /unexempt",
    "entry": "🚪 /setwelcome متن | /setgoodbye متن (با {name} و {group})\nقفل «ربات»: رباتِ اضافه‌شده توسط غیرمدیر حذف می‌شود.\n\n🔮 اد اجباری: «تنظیمات پیشرفته ← اد اجباری». متن دلخواه: /setaddtext متن (با {name} {n} {have})\n📮 عضویت اجباری: /setjoin @کانال (ربات باید ادمین کانال باشد)\n🔎 احراز هویت: عضو جدید باید ایموجی خواسته‌شده را بزند، وگرنه حذف می‌شود.\n\nاین سه مورد به پیام ورود عضو از طرف کوارک نیاز دارند.",
    "treason": "🔰 ضد خیانت: ادمینی که در چند دقیقه چند نفر را حذف کند از مدیران ربات برکنار می‌شود. تنظیم از «تنظیمات پیشرفته ← ضد خیانت».",
    "stats": "📊 آمار ۲۴ ساعت، هفته و ماه، فعال‌ترین‌ها و دعوت‌ها از «تنظیمات پیشرفته ← آمار».\nآمار یک نفر: آمار (با ریپلای) یا /stat",
    "tools": "🧰 /setrules متن، قوانین | سنجاق و حذف سنجاق (با ریپلای)\nپاکسازی 50 ← پاک کردن ۵۰ پیام آخر\nگزارش (با ریپلای) ← خبر به مدیران\n/setreply کلمه | جواب و /delreply کلمه\nپینگ | آیدی | ساعت",
    "panel": "🎛 کلمه‌ی «پنل» را داخل گروه بفرستید: قفل‌ها، سختگیرانه، لیست‌ها، تنظیمات پیشرفته و راهنما. بعد از کار، «بستن» را بزنید.",
    "sched": "⏱ /schedule 14:30 | متن ← هر روز ساعت ۱۴:۳۰ (وقت ایران) ارسال می‌شود\n/unschedule 1 ← حذف\n\n💾 «تنظیمات پیشرفته ← بک‌آپ»: تنظیمات و یک کد به پیوی شما می‌آید (اول ربات را در پیوی استارت کنید). برای بازگردانی، دکمه‌ی بازگردانی را بزنید و کد را در پیوی بفرستید.\n\n🌐 زبان گروه: «تنظیمات پیشرفته ← زبان»",
}

PV_DEFAULT = [("pv_add", f"➕ افزودن {BOT_NAME} به گروه"), ("pv_help", "📖 راهنمای دستورات")]
G_DEFAULT = [
    ("g_locks", "قفل ها"), ("g_strict", "سختگیرانه"), ("g_lists", "لیست ها"),
    ("g_adv", "تنظیمات پیشرفته"), ("g_help", "راهنما"), ("g_close", "• بستن"),
]

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data2.json")
try:
    with open(DATA_FILE, encoding="utf-8") as f:
        DB = json.load(f)
except Exception:
    DB = {}
G = DB.setdefault("_g", {})
G.setdefault("start_text", START_TEXT)
G.setdefault("labels", {})
G.setdefault("hidden", [])
G.setdefault("btns", {})
G["btns"].setdefault("pv", [])
G["btns"].setdefault("g", [])
G.setdefault("nid", 1)
G.setdefault("off", False)
for _k in ("users", "gbans", "bgroups"):
    G.setdefault(_k, [])

MSGC = [0]
FLOOD, REPEAT, WELCOMED, REMIND, JOIN_CACHE, TREASONH = {}, {}, {}, {}, {}, {}
GROUPMSGS, CALM, CALMLAST, CALM_ANN, PENDING, _cache = {}, {}, {}, {}, {}, {}
TASKS = set()
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
UNITS = {"s": 1, "ثانیه": 1, "m": 60, "دقیقه": 60, "h": 3600, "ساعت": 3600, "d": 86400, "روز": 86400}
DUR_RE = re.compile(r"^(\d+)([A-Za-z\u0600-\u06FF]*)$")


def save():
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(DB, f, ensure_ascii=False)
    except Exception as e:
        logging.error("save failed: %s", e)


def groups():
    return [k for k in DB if k.lstrip("-").isdigit()]


def chat_db(cid):
    d = DB.setdefault(str(cid), {})
    roles = d.setdefault("roles", {})
    for r in ROLES:
        roles.setdefault(r, {})
    d.setdefault("banned", [])
    d.setdefault("sched", [])
    for k in ("warns", "names", "unames", "autoreply", "muted", "filters", "adds",
              "addedset", "joined", "st", "ustat", "authors"):
        d.setdefault(k, {})
    defaults = {
        "title": "", "lang": "fa", "welcome": True, "goodbye": False,
        "welcome_text": DEFAULT_WELCOME, "goodbye_text": DEFAULT_GOODBYE, "rules": "",
        "warn_max": 3, "warn_act": "mute24", "mute_min": 60,
        "flood_n": 0, "flood_s": 5, "flood_act": 2, "repeat_n": 0, "repeat_act": 2,
        "long_len": 500, "night": 0, "svc": 0,
        "fadd_n": 0, "fadd_m": 0, "fadd_all": False, "fadd_since": 0, "fadd_text": DEFAULT_FADD_TEXT,
        "fj_ch": "", "fj_on": False, "cap_on": False, "cap_s": 120,
        "tr_on": False, "tr_n": 3, "tr_m": 5, "calm_n": 0, "calm_s": 10, "calm_m": 5,
    }
    for k, v in defaults.items():
        d.setdefault(k, v)
    locks = d.setdefault("locks", {})
    for k, _, _ in LOCKS:
        locks.setdefault(k, DEFAULT_LOCKS.get(k, 0))
    return d


class Who:
    def __init__(self, uid, name="", username=None):
        self.id = int(uid)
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
    task = asyncio.create_task(coro)
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)


def cycle(order, cur):
    cur = cur if cur in order else order[0]
    return order[(order.index(cur) + 1) % len(order)]


def onoff(v):
    return "روشن" if v else "خاموش"


def t(d, s):
    return EN.get(s, s) if d.get("lang") == "en" else s


def split_dur(args):
    args = [a.translate(FA_DIGITS) for a in args]
    out, dur, i = [], None, 0
    while i < len(args):
        m = DUR_RE.match(args[i])
        if m and dur is None:
            unit = m.group(2).lower()
            if unit == "" and i + 1 < len(args) and args[i + 1].lower() in UNITS:
                dur = int(m.group(1)) * UNITS[args[i + 1].lower()]
                i += 2
                continue
            if unit in UNITS:
                dur = int(m.group(1)) * UNITS[unit]
                i += 1
                continue
        out.append(args[i])
        i += 1
    return dur, out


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
    if r[k] and r[k] < time.time():
        del r[k]
        return False
    return True


def role_uids(d, role):
    return [int(k) for k in list(d["roles"][role]) if role_has(d, role, int(k))]


def is_muted(d, uid):
    k = str(uid)
    if k not in d["muted"]:
        return False
    if d["muted"][k] and d["muted"][k] < time.time():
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
    return (p[0] <= h < p[1]) if p[0] < p[1] else (h >= p[0] or h < p[1])


def bump(d, key, n=1):
    idx = str(int(time.time() // 3600))
    st = d["st"]
    bucket = st.setdefault(idx, {})
    bucket[key] = bucket.get(key, 0) + n
    if len(st) > 760:
        cut = int(idx) - 744
        for k in [k for k in st if int(k) < cut]:
            del st[k]


def sum_stats(d, hours):
    now = int(time.time() // 3600)
    tot = {}
    for k, v in d["st"].items():
        if int(k) > now - hours:
            for kk, n in v.items():
                tot[kk] = tot.get(kk, 0) + n
    return tot


def b(text, data):
    return Btn(text, callback_data=data)


def grid(items, per=2):
    return [items[i:i + per] for i in range(0, len(items), per)]


def back_row(d, c, to="main"):
    return [b(t(d, "◄ بازگشت"), f"p:{to}:{c}")]


#END
def lname(d, k):
    return LOCK_EN[k] if d["lang"] == "en" else LOCK_FA[k]


def custom_btn(c, cid):
    if c["kind"] == "url":
        return Btn(c["text"], url=c["val"])
    return b(c["text"], f"u:{c['id']}:{cid}")


def main_kb(d, c):
    pages = {"g_locks": "locks1", "g_strict": "strict", "g_lists": "lists", "g_adv": "adv", "g_help": "help"}
    items = []
    for key, default in G_DEFAULT:
        if key in G["hidden"] or key == "g_close":
            continue
        items.append(b(G["labels"].get(key) or t(d, default), f"p:{pages[key]}:{c}"))
    rows = grid(items)
    for cb in G["btns"]["g"]:
        if cb["key"] not in G["hidden"]:
            rows.append([custom_btn(cb, c)])
    if "g_close" not in G["hidden"]:
        rows.append([b(G["labels"].get("g_close") or t(d, "• بستن"), f"p:close:{c}")])
    return Markup(rows)


def locks_text(d, page):
    if d["lang"] == "en":
        head = f"Group settings panel:\nMain ← Locks ← Part {page}"
    else:
        head = f"پنل تنظیمات گروه :\nپنل اصلی ← قفلها ← بخش {page}"
    return head + "\n\n" + t(d, LOCKS_LEGEND)


def locks_kb(d, c, page):
    items = LOCKS[(page - 1) * 10: page * 10]
    btns = [b(f"{ICONS[d['locks'][k]]} {lname(d, k)}", f"k:{k}:{c}") for k, _, _ in items]
    nav = []
    if page > 1:
        nav.append(b(t(d, "◄ صفحه قبل"), f"p:locks{page - 1}:{c}"))
    if page < 3:
        nav.append(b(t(d, "صفحه بعد ►"), f"p:locks{page + 1}:{c}"))
    return Markup(grid(btns) + [nav, back_row(d, c)])


def nums_rows(d, c, rows):
    return [[b("➖", f"n:{k}-:{c}"), b(f"{name}: {d[k]}", f"n:{k}=:{c}"), b("➕", f"n:{k}+:{c}")]
            for k, name, _, _, _ in rows]


def strict_text(d):
    return "✂️ منوی سختگیرانه\n\nبا ➖ و ➕ مقدارها را عوض کنید و با دکمه‌های پایین نوع مجازات را انتخاب کنید."


def strict_kb(d, c):
    rows = nums_rows(d, c, STRICT)
    rows.append([b(f"مجازات رگباری: {MODE_NAMES[d['flood_act']]}", f"c:flood_act:{c}")])
    rows.append([b(f"مجازات تکراری: {MODE_NAMES[d['repeat_act']]}", f"c:repeat_act:{c}")])
    rows.append([b(f"مجازات سقف اخطار: {WARN_ACT_NAMES[d['warn_act']]}", f"c:warn_act:{c}")])
    rows.append(back_row(d, c))
    return Markup(rows)


def lists_text(d):
    return (
        "📋 لیست‌ها\n\n"
        f"مالکین : {len(role_uids(d, 'owners'))}\nمدیران : {len(role_uids(d, 'admins'))}\n"
        f"ویژه ها : {len(role_uids(d, 'special'))}\nمعاف شدگان : {len(role_uids(d, 'exempt'))}\n"
        f"سکوت شدگان : {len(d['muted'])}\nبن شدگان : {len(d['banned'])}\n"
        f"اخطار گرفتگان : {len(d['warns'])}\nکلمات فیلتر : {len(d['filters'])}\n"
        f"پاسخ خودکار : {len(d['autoreply'])}"
    )


def lists_kb(d, c):
    btns = [b(name, f"l:{k}:{c}") for k, name in LISTS]
    return Markup(grid(btns) + [back_row(d, c)])


def list_text(d, key):
    title = dict(LISTS)[key]
    now = time.time()
    if key in ROLES:
        items = []
        for uid in role_uids(d, key):
            exp = d["roles"][key].get(str(uid), 0)
            items.append(label(d, uid) + (f" ⏳ {fmt_dur(exp - now)}" if exp else ""))
    elif key == "muted":
        items = [label(d, k) + (f" ⏳ {fmt_dur(e - now)}" if e and e > now else "") for k, e in d["muted"].items()]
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


def adv_text(d):
    p = NIGHTS[d["night"]] if d["night"] < len(NIGHTS) else None
    night = f"{p[0]}:00 تا {p[1]}:00" if p else "خاموش"
    return (
        "〰 تنظیمات پیشرفته :\n\n"
        f"خوش آمدگویی : {onoff(d['welcome'])}\nخداحافظی : {onoff(d['goodbye'])}\n"
        f"قفل شب : {night}\nپاکسازی ورود/خروج : {str(d['svc']) + ' ثانیه' if d['svc'] else 'خاموش'}\n"
        f"اد اجباری : {str(d['fadd_n']) + ' نفر' if d['fadd_n'] else 'خاموش'}\n"
        f"عضویت اجباری : {onoff(d['fj_on'])}\nاحراز هویت : {onoff(d['cap_on'])}\n"
        f"ضد خیانت : {onoff(d['tr_on'])}\nحالت آرام : {str(d['calm_n']) + ' پیام/دقیقه' if d['calm_n'] else 'خاموش'}\n"
        f"زبان : {'English' if d['lang'] == 'en' else 'فارسی'}"
    )


def adv_kb(d, c):
    en = d["lang"] == "en"
    btns = [b(e if en else f, f"a:{k}:{c}") for k, f, e in ADV]
    return Markup(grid(btns) + [back_row(d, c)])


def help_kb(d, c):
    btns = [b(name, f"h:{k}:{c}") for k, name in HELP_ITEMS]
    return Markup(grid(btns) + [back_row(d, c)])


def fadd_text(d):
    return (
        "🔮 اد اجباری\n\n"
        f"تعداد لازم: {d['fadd_n'] if d['fadd_n'] else 'خاموش'}\nمهلت: {d['fadd_m']} دقیقه\n"
        f"حالت: {'همه‌ی اعضا' if d['fadd_all'] else 'فقط اعضای جدید'}\n\n"
        "متن دلخواه: /setaddtext متن\n(با {name} {n} {have})\n\nمتن فعلی:\n" + d["fadd_text"]
    )


def fadd_kb(d, c):
    rows = nums_rows(d, c, FADD)
    rows.append([b(f"حالت: {'همه' if d['fadd_all'] else 'جدید'}", f"c:fadd_all:{c}")])
    rows.append(back_row(d, c, "adv"))
    return Markup(rows)


def fj_text(d):
    return (
        "📮 عضویت اجباری\n\n"
        f"کانال: {d['fj_ch'] or 'تنظیم نشده'}\nوضعیت: {onoff(d['fj_on'])}\n\n"
        "تنظیم کانال: /setjoin @کانال\nخاموش کردن: /setjoin off\nربات باید ادمین کانال باشد."
    )


def fj_kb(d, c):
    return Markup([[b(f"عضویت اجباری: {onoff(d['fj_on'])}", f"c:fj_on:{c}")], back_row(d, c, "adv")])


def cap_text(d):
    return f"🔎 احراز هویت\n\nوضعیت: {onoff(d['cap_on'])}\nعضو جدید باید ایموجی خواسته‌شده را بزند، وگرنه حذف می‌شود."


def cap_kb(d, c):
    return Markup([[b(f"احراز هویت: {onoff(d['cap_on'])}", f"c:cap_on:{c}")]] + nums_rows(d, c, CAP) + [back_row(d, c, "adv")])


def tre_text(d):
    return (
        f"🔰 ضد خیانت ادمین\n\nوضعیت: {onoff(d['tr_on'])}\n"
        f"ادمینی که در {d['tr_m']} دقیقه {d['tr_n']} نفر را حذف کند برکنار می‌شود."
    )


def tre_kb(d, c):
    return Markup([[b(f"ضد خیانت: {onoff(d['tr_on'])}", f"c:tr_on:{c}")]] + nums_rows(d, c, TRE) + [back_row(d, c, "adv")])


def stats_kb(d, c):
    return Markup([
        [b("📅 ۲۴ ساعت", f"s:24:{c}"), b("📆 هفته", f"s:168:{c}"), b("🗓 ماه", f"s:720:{c}")],
        [b("🏆 فعال‌ترین‌ها", f"s:top:{c}"), b("🔗 دعوت‌ها", f"s:inv:{c}")],
        back_row(d, c, "adv"),
    ])


def stats_text(d, hours, title):
    s = sum_stats(d, hours)
    return (
        f"📊 آمار {title}\n\nپیام‌ها : {s.get('msgs', 0)}\nپیام‌های پاک‌شده : {s.get('deleted', 0)}\n"
        f"ورود اعضا : {s.get('joins', 0)}\nخروج اعضا : {s.get('leaves', 0)}\n"
        f"اخطارها : {s.get('warns', 0)}\nبن‌ها : {s.get('bans', 0)}"
    )


def top_text(d):
    items = sorted(d["ustat"].items(), key=lambda x: -x[1].get("m", 0))[:10]
    body = "\n".join(f"{i}. {label(d, u)} : {v.get('m', 0)}" for i, (u, v) in enumerate(items, 1))
    return "🏆 فعال‌ترین‌ها\n\n" + (body or "هنوز آماری نیست.")


def inv_text(d):
    items = sorted(d["adds"].items(), key=lambda x: -x[1])[:10]
    body = "\n".join(f"{i}. {label(d, u)} : {n}" for i, (u, n) in enumerate(items, 1))
    return "🔗 بیشترین دعوت‌ها\n\n" + (body or "هنوز دعوتی ثبت نشده است.")


def sched_text(d):
    body = "\n".join(f"{i}. {x['time']} ← {x['text'][:40]}" for i, x in enumerate(d["sched"], 1)) or "خالی است."
    return f"⏱ پیام زمان‌دار (هر روز، وقت ایران)\n\n{body}\n\nافزودن: /schedule 14:30 | متن"


def sched_kb(d, c):
    rows = [[b(f"🗑 حذف {i + 1} ({x['time']})", f"z:del{i}:{c}")] for i, x in enumerate(d["sched"])]
    return Markup(rows + [back_row(d, c, "adv")])


def backup_text(d):
    return "💾 بک‌آپ تنظیمات\n\nگرفتن بک‌آپ: تنظیمات و یک کد به پیوی شما می‌آید (اول ربات را در پیوی استارت کنید).\nبازگردانی: دکمه را بزنید و کد را در پیوی ربات بفرستید."


def backup_kb(d, c):
    return Markup([[b("💾 گرفتن بک‌آپ", f"r:bk:{c}")], [b("♻️ بازگردانی", f"r:rs:{c}")], back_row(d, c, "adv")])


BACKUP_KEYS = [
    "locks", "welcome", "goodbye", "welcome_text", "goodbye_text", "rules", "warn_max", "warn_act",
    "mute_min", "flood_n", "flood_s", "flood_act", "repeat_n", "repeat_act", "long_len", "night", "svc",
    "filters", "autoreply", "sched", "fadd_n", "fadd_m", "fadd_all", "fadd_text", "fj_ch", "fj_on",
    "cap_on", "cap_s", "tr_on", "tr_n", "tr_m", "calm_n", "calm_s", "calm_m", "lang",
]


def make_backup(d):
    raw = json.dumps({k: d[k] for k in BACKUP_KEYS}, ensure_ascii=False).encode()
    return "DGA1:" + base64.urlsafe_b64encode(zlib.compress(raw)).decode()


def load_backup(d, code):
    data = json.loads(zlib.decompress(base64.urlsafe_b64decode(code.strip()[5:])))
    n = 0
    for k in BACKUP_KEYS:
        if k in data and type(data[k]) == type(d[k]):
            d[k] = data[k]
            n += 1
    return n


async def send_backup(context, cid, uid, d):
    code = make_backup(d)
    summary = f"💾 بک‌آپ تنظیمات گروه «{d['title'] or cid}»\nقفل‌های فعال: {sum(1 for v in d['locks'].values() if v)}\nکلمات فیلتر: {len(d['filters'])}\nپاسخ خودکار: {len(d['autoreply'])}"
    try:
        if len(code) < 3500:
            await context.bot.send_message(uid, summary + "\n\n" + code)
        else:
            bio = io.BytesIO(code.encode())
            await context.bot.send_document(uid, bio, filename="backup.txt", caption=summary)
        return True
    except Exception as e:
        logging.warning("backup send failed: %s", e)
        return False


async def show(query, context, cid, text, markup):
    msg = query.message
    if msg is not None:
        try:
            await context.bot.edit_message_text(text, chat_id=cid, message_id=msg.message_id, reply_markup=markup)
            return
        except Exception as e:
            logging.warning("edit failed: %s", e)
        try:
            await msg.delete()
        except Exception:
            pass
    await context.bot.send_message(cid, text, reply_markup=markup)


async def close_panel(q, context, cid, d):
    text = t(d, CLOSED_TEXT)
    msg = q.message
    if msg is not None:
        try:
            await context.bot.edit_message_text(text, chat_id=cid, message_id=msg.message_id)
            return
        except Exception as e:
            logging.warning("close edit failed: %s", e)
        try:
            await context.bot.edit_message_reply_markup(chat_id=cid, message_id=msg.message_id, reply_markup=None)
        except Exception:
            pass
    await context.bot.send_message(cid, text)


async def safe_answer(q, text=None, alert=False):
    try:
        await q.answer(text, show_alert=alert)
    except Exception as e:
        logging.warning("answer failed: %s", e)


async def render(q, context, cid, d, page):
    if page == "main":
        text, kb = t(d, PANEL_TEXT), main_kb(d, cid)
    elif page.startswith("locks"):
        n = max(1, min(3, int(page[5:] or 1)))
        text, kb = locks_text(d, n), locks_kb(d, cid, n)
    elif page == "strict":
        text, kb = strict_text(d), strict_kb(d, cid)
    elif page == "lists":
        text, kb = lists_text(d), lists_kb(d, cid)
    elif page == "adv":
        text, kb = adv_text(d), adv_kb(d, cid)
    elif page == "help":
        text, kb = "📚 راهنمای ربات صفحه اصلی :", help_kb(d, cid)
    elif page == "fadd":
        text, kb = fadd_text(d), fadd_kb(d, cid)
    elif page == "fj":
        text, kb = fj_text(d), fj_kb(d, cid)
    elif page == "cap":
        text, kb = cap_text(d), cap_kb(d, cid)
    elif page == "treason":
        text, kb = tre_text(d), tre_kb(d, cid)
    elif page == "stats":
        text, kb = "📊 آمار گروه", stats_kb(d, cid)
    elif page == "sched":
        text, kb = sched_text(d), sched_kb(d, cid)
    elif page == "backup":
        text, kb = backup_text(d), backup_kb(d, cid)
    else:
        return
    await show(q, context, cid, text, kb)


#END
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
        await safe_answer(q, NO_ADMIN, True)
        return
    d = chat_db(cid)
    note = None
    try:
        if kind == "p":
            if arg == "close":
                await close_panel(q, context, cid, d)
            else:
                await render(q, context, cid, d, arg)
        elif kind == "k":
            if arg in d["locks"]:
                d["locks"][arg] = (d["locks"][arg] + 1) % 5
                save()
                await render(q, context, cid, d, f"locks{LOCK_PAGE[arg]}")
        elif kind == "n":
            sign, key = arg[-1], arg[:-1]
            row = NUMROWS.get(key)
            if row and sign in "+-":
                _, _, lo, hi, step = row
                old = d[key]
                d[key] = max(lo, min(hi, old + (step if sign == "+" else -step)))
                if key == "fadd_n" and old == 0 and d[key] > 0:
                    d["fadd_since"] = time.time()
                save()
                await render(q, context, cid, d, NUMPAGE[key])
        elif kind == "c":
            page = "strict"
            if arg in ("flood_act", "repeat_act"):
                d[arg] = cycle([2, 3, 4], d[arg])
            elif arg == "warn_act":
                d[arg] = cycle(["mute24", "ban"], d[arg])
            elif arg == "fadd_all":
                d[arg], page = not d[arg], "fadd"
            elif arg == "fj_on":
                page = "fj"
                if not d["fj_ch"]:
                    note = "ابتدا کانال را تنظیم کنید: /setjoin @کانال"
                else:
                    d[arg] = not d[arg]
            elif arg == "cap_on":
                d[arg], page = not d[arg], "cap"
            elif arg == "tr_on":
                d[arg], page = not d[arg], "treason"
            if not note:
                save()
                await render(q, context, cid, d, page)
        elif kind == "l":
            if arg in dict(LISTS):
                await show(q, context, cid, list_text(d, arg), Markup([back_row(d, cid, "lists")]))
        elif kind == "a":
            if arg in ("welcome", "goodbye"):
                d[arg] = not d[arg]
            elif arg == "night":
                d["night"] = (d["night"] + 1) % len(NIGHTS)
            elif arg == "svc":
                d["svc"] = cycle(SVCS, d["svc"])
            elif arg == "lang":
                d["lang"] = "en" if d["lang"] == "fa" else "fa"
            elif arg in ADVPAGE:
                await render(q, context, cid, d, ADVPAGE[arg])
                return
            save()
            await render(q, context, cid, d, "adv")
        elif kind == "h":
            await show(q, context, cid, HELP.get(arg, "—"), Markup([back_row(d, cid, "help")]))
        elif kind == "s":
            titles = {"24": "۲۴ ساعت اخیر", "168": "هفته‌ی اخیر", "720": "ماه اخیر"}
            if arg in titles:
                text = stats_text(d, int(arg), titles[arg])
            elif arg == "top":
                text = top_text(d)
            else:
                text = inv_text(d)
            await show(q, context, cid, text, Markup([back_row(d, cid, "stats")]))
        elif kind == "z":
            if arg.startswith("del") and arg[3:].isdigit() and int(arg[3:]) < len(d["sched"]):
                d["sched"].pop(int(arg[3:]))
                save()
            await render(q, context, cid, d, "sched")
        elif kind == "r":
            if arg == "bk":
                ok = await send_backup(context, cid, q.from_user.id, d)
                note = "✅ بک‌آپ به پیوی شما ارسال شد." if ok else "ابتدا ربات را در پیوی استارت کنید و دوباره بزنید."
            elif arg == "rs":
                context.user_data["await"] = {"step": "restore", "cid": cid}
                try:
                    await context.bot.send_message(q.from_user.id, "♻️ کد بک‌آپ را همین‌جا بفرستید (برای لغو: /cancel)")
                    note = "کد را در پیوی ربات بفرستید."
                except Exception:
                    context.user_data.pop("await", None)
                    note = "ابتدا ربات را در پیوی استارت کنید و دوباره بزنید."
    finally:
        await safe_answer(q, note, bool(note))


async def on_custom(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    parts = (q.data or "").split(":")
    try:
        bid, cid = int(parts[1]), int(parts[2])
    except (IndexError, ValueError):
        return
    c = next((x for sc in ("pv", "g") for x in G["btns"][sc] if x["id"] == bid), None)
    if c is None:
        await safe_answer(q, "این دکمه حذف شده است.", True)
        return
    if cid == 0:
        await safe_answer(q)
        await context.bot.send_message(q.message.chat_id, c["val"])
        return
    if not await is_admin(context, cid, q.from_user.id):
        await safe_answer(q, NO_ADMIN, True)
        return
    await safe_answer(q)
    d = chat_db(cid)
    await show(q, context, cid, c["val"], Markup([back_row(d, cid)]))


async def on_join(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    parts = (q.data or "").split(":")
    try:
        cid, uid = int(parts[2]), int(parts[3])
    except (IndexError, ValueError):
        return
    if q.from_user.id != uid:
        await safe_answer(q, "این دکمه برای شما نیست.", True)
        return
    d = chat_db(cid)
    JOIN_CACHE.pop((d["fj_ch"], uid), None)
    if await is_joined(context, d, uid):
        await safe_answer(q, "✅ تایید شد.")
        try:
            await q.message.delete()
        except Exception:
            pass
    else:
        await safe_answer(q, "هنوز عضو کانال نشده‌اید.", True)


ALIASES = {
    "بن": "ban", "حذف بن": "unban", "سیک": "kick", "اخراج": "kick",
    "سکوت": "mute", "حذف سکوت": "unmute", "اخطار": "warn", "حذف اخطار": "unwarn",
    "حذف همه اخطار": "clearwarns", "حذف پیام": "del",
    "مالک": "addowner", "حذف مالک": "delowner", "ادمین": "addadmin", "مدیر": "addadmin",
    "ارتقا": "addadmin", "حذف ادمین": "deladmin", "حذف مدیر": "deladmin", "عزل": "deladmin",
    "ویژه": "special", "عضو ویژه": "special", "حذف ویژه": "unspecial",
    "معاف": "exempt", "حذف معاف": "unexempt",
    "قوانین": "rules", "پینگ": "ping", "پنل": "panel", "راهنما": "help",
    "سنجاق": "pin", "حذف سنجاق": "unpin", "آیدی": "id", "ایدی": "id", "ساعت": "time",
    "پاکسازی": "clean", "گزارش": "report", "آمار": "stat",
}
EXACT_ONLY = {"پنل", "راهنما", "قوانین", "پینگ", "آیدی", "ایدی", "ساعت", "گزارش", "آمار"}
NEEDS_TARGET = {
    "ban", "unban", "kick", "mute", "unmute", "warn", "unwarn", "clearwarns",
    "addowner", "delowner", "addadmin", "deladmin", "special", "unspecial", "exempt", "unexempt",
}
ROLECMDS = {
    "addowner": ("owners", True), "delowner": ("owners", False),
    "addadmin": ("admins", True), "deladmin": ("admins", False),
    "special": ("special", True), "unspecial": ("special", False),
    "exempt": ("exempt", True), "unexempt": ("exempt", False),
}
ACTION_WORDS = {"delete": 1, "حذف": 1, "warn": 2, "اخطار": 2, "mute": 3, "سکوت": 3, "ban": 4, "بن": 4}


def parse_cmd(text):
    s = text.strip()
    if s.startswith("/"):
        parts = s.split(None, 1)
        return parts[0][1:].split("@")[0].lower(), (parts[1] if len(parts) > 1 else "")
    s = s.translate(FA_DIGITS)
    for alias in sorted(ALIASES, key=len, reverse=True):
        if alias in EXACT_ONLY:
            if s == alias:
                return ALIASES[alias], ""
        elif s == alias or s.startswith(alias + " "):
            return ALIASES[alias], s[len(alias):].strip()
    return None, ""


def resolve_target(msg, d, args):
    r = msg.reply_to_message
    if r is not None:
        if r.from_user is not None:
            return r.from_user
        hit = d["authors"].get(str(r.message_id))
        if hit:
            return Who(hit[0], hit[1], hit[2])
        logging.warning("REPLY WITHOUT USER: %s", str(r.to_dict())[:400])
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
    target = resolve_target(msg, d, args)
    if not target:
        await msg.reply_text(NEED_TARGET)
        return None
    if protect and await is_admin(context, msg.chat_id, target.id):
        await msg.reply_text("🛡 مدیرها در برابر این دستور محافظت می‌شوند.")
        return None
    remember(d, target)
    return target


async def do_ban(context, cid, user, d, kick=False):
    if not kick:
        if user.id not in d["banned"]:
            d["banned"].append(user.id)
        bump(d, "bans")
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
    bump(d, "warns")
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
        await context.bot.send_message(cid, f"🔇 {label(d, user.id)} به مدت {d['mute_min']} دقیقه سکوت شد.\nدلیل: {reason}")
    elif mode == 4:
        await do_ban(context, cid, user, d)
        save()
        await context.bot.send_message(cid, f"🚫 {label(d, user.id)} بن شد.\nدلیل: {reason}")


#END
async def c_ban(update, context, d, cmd, rest, args):
    tg = await ctx_target(update, context, d, args)
    if tg:
        await do_ban(context, update.effective_message.chat_id, tg, d)
        save()
        await update.effective_message.reply_text(f"🚫 {label(d, tg.id)} بن شد.")


async def c_unban(update, context, d, cmd, rest, args):
    msg = update.effective_message
    tg = await ctx_target(update, context, d, args, protect=False)
    if not tg:
        return
    if tg.id in d["banned"]:
        d["banned"].remove(tg.id)
    try:
        await context.bot.unban_chat_member(msg.chat_id, tg.id, only_if_banned=True)
    except Exception as e:
        logging.warning("unban failed: %s", e)
    save()
    await msg.reply_text(f"✅ بن {label(d, tg.id)} برداشته شد.")


async def c_kick(update, context, d, cmd, rest, args):
    tg = await ctx_target(update, context, d, args)
    if tg:
        await do_ban(context, update.effective_message.chat_id, tg, d, kick=True)
        await update.effective_message.reply_text(f"👢 {label(d, tg.id)} از گروه اخراج شد.")


async def c_mute(update, context, d, cmd, rest, args):
    dur, targs = split_dur(args)
    tg = await ctx_target(update, context, d, targs)
    if not tg:
        return
    d["muted"][str(tg.id)] = time.time() + dur if dur else 0
    save()
    extra = f" ({fmt_dur(dur)})" if dur else " (همیشگی)"
    await update.effective_message.reply_text(f"🔇 {label(d, tg.id)} سکوت شد{extra}.")


async def c_unmute(update, context, d, cmd, rest, args):
    tg = await ctx_target(update, context, d, args, protect=False)
    if tg:
        d["muted"].pop(str(tg.id), None)
        save()
        await update.effective_message.reply_text(f"🔊 سکوت {label(d, tg.id)} برداشته شد.")


async def c_warn(update, context, d, cmd, rest, args):
    tg = await ctx_target(update, context, d, args)
    if tg:
        await add_warn(context, update.effective_message.chat_id, tg, d)


async def c_unwarn(update, context, d, cmd, rest, args):
    tg = await ctx_target(update, context, d, args, protect=False)
    if not tg:
        return
    k = str(tg.id)
    n = d["warns"].get(k, 0) - 1
    if cmd == "clearwarns" or n <= 0:
        d["warns"].pop(k, None)
    else:
        d["warns"][k] = n
    save()
    await update.effective_message.reply_text(f"✅ اخطار {label(d, tg.id)} پاک شد.")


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
        await msg.reply_text("فقط مالک می‌تواند مالک و ادمین را تغییر دهد.")
        return
    dur, targs = split_dur(args)
    tg = await ctx_target(update, context, d, targs, protect=False)
    if not tg:
        return
    extra = ""
    if add:
        d["roles"][role][str(tg.id)] = time.time() + dur if dur else 0
        if dur:
            extra = f" (موقت: {fmt_dur(dur)})"
        text = f"✅ {label(d, tg.id)} به «{ROLE_NAMES[role]}» اضافه شد{extra}."
    else:
        d["roles"][role].pop(str(tg.id), None)
        text = f"✅ {label(d, tg.id)} از «{ROLE_NAMES[role]}» حذف شد."
    _cache.pop((msg.chat_id, tg.id), None)
    save()
    await msg.reply_text(text)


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
    mode, words = 1, args
    if len(args) > 1 and args[-1].lower() in ACTION_WORDS:
        mode, words = ACTION_WORDS[args[-1].lower()], args[:-1]
    d["filters"][" ".join(words).lower()] = mode
    save()
    await msg.reply_text(f"✅ به فیلتر اضافه شد (اقدام: {MODE_NAMES[mode]}).")


async def c_text(update, context, d, cmd, rest, args):
    msg = update.effective_message
    key = {"setwelcome": "welcome_text", "setgoodbye": "goodbye_text", "setrules": "rules", "setaddtext": "fadd_text"}[cmd]
    if not rest.strip():
        await msg.reply_text("بعد از دستور متن را بنویسید. می‌توانید {name} و {group} بگذارید.")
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
    nums = [a.translate(FA_DIGITS) for a in args if a.translate(FA_DIGITS).isdigit()]
    if msg.reply_to_message:
        ids = list(range(msg.reply_to_message.message_id, top + 1))
    elif nums:
        ids = list(range(top - min(int(nums[0]), 200), top + 1))
    else:
        await msg.reply_text("مثال: پاکسازی 50 یا روی یک پیام ریپلای کنید و بنویسید پاکسازی.")
        return
    deleted = 0
    for mid in [i for i in ids[-201:] if i > 0]:
        try:
            await context.bot.delete_message(msg.chat_id, mid)
            deleted += 1
        except Exception:
            pass
    bump(d, "deleted", deleted)
    await context.bot.send_message(msg.chat_id, f"🧹 {deleted} پیام پاک شد.")


async def c_report(update, context, d, cmd, rest, args):
    msg, user = update.effective_message, update.effective_user
    remember(d, user)
    tg = resolve_target(msg, d, args)
    mods = " ، ".join(label(d, u) for u in role_uids(d, "owners") + role_uids(d, "admins")) or "مدیران"
    await context.bot.send_message(msg.chat_id, f"🚨 گزارش از {label(d, user.id)} علیه {label(d, tg.id) if tg else 'نامشخص'}\nمدیران: {mods}")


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
    elif d["autoreply"].pop(rest.strip().lower(), None) is not None:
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
    msg, user = update.effective_message, update.effective_user
    remember(d, user)
    if cmd == "id":
        text = f"🆔 {user.id}"
        tg = resolve_target(msg, d, [])
        if tg:
            text += f"\n🆔 کاربر ریپلای‌شده: {tg.id}"
        await msg.reply_text(text)
    else:
        now = datetime.now(timezone(timedelta(minutes=210)))
        await msg.reply_text("🕒 " + now.strftime("%H:%M  %Y-%m-%d"))


async def c_stat(update, context, d, cmd, rest, args):
    msg = update.effective_message
    tg = resolve_target(msg, d, args) or update.effective_user
    k = str(tg.id)
    await msg.reply_text(
        f"📊 {label(d, tg.id)}\nپیام‌ها : {d['ustat'].get(k, {}).get('m', 0)}\n"
        f"دعوت‌ها : {d['adds'].get(k, 0)}\nاخطار : {d['warns'].get(k, 0)}/{d['warn_max']}"
    )


async def c_panel(update, context, d, cmd, rest, args):
    msg, user = update.effective_message, update.effective_user
    if not role_uids(d, "owners") and not role_uids(d, "admins"):
        remember(d, user)
        d["roles"]["owners"][str(user.id)] = 0
        save()
    if not await is_admin(context, msg.chat_id, user.id):
        await msg.reply_text(NO_ADMIN)
        return
    await msg.reply_text(t(d, PANEL_TEXT), reply_markup=main_kb(d, msg.chat_id))


async def c_help(update, context, d, cmd, rest, args):
    msg = update.effective_message
    await msg.reply_text("📚 راهنمای ربات صفحه اصلی :", reply_markup=help_kb(d, msg.chat_id))


async def c_setjoin(update, context, d, cmd, rest, args):
    msg = update.effective_message
    arg = args[0] if args else ""
    if arg == "off":
        d["fj_on"] = False
        save()
        await msg.reply_text("✅ عضویت اجباری خاموش شد.")
    elif arg:
        d["fj_ch"] = arg if (arg.startswith("@") or arg.lstrip("-").isdigit()) else "@" + arg
        d["fj_on"] = True
        save()
        await msg.reply_text(f"✅ عضویت اجباری در {d['fj_ch']} روشن شد. ربات باید ادمین آن کانال باشد.")
    else:
        await msg.reply_text("مثال: /setjoin @کانال یا /setjoin off")


async def c_sched(update, context, d, cmd, rest, args):
    msg = update.effective_message
    if cmd == "unschedule":
        n = rest.strip().translate(FA_DIGITS)
        if n.isdigit() and 1 <= int(n) <= len(d["sched"]):
            d["sched"].pop(int(n) - 1)
            save()
            await msg.reply_text("✅ حذف شد.")
        else:
            await msg.reply_text("مثال: /unschedule 1")
        return
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*\|\s*(.+)$", rest.translate(FA_DIGITS), re.S)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        await msg.reply_text("مثال: /schedule 14:30 | متن پیام")
        return
    d["sched"].append({"time": f"{int(m.group(1)):02d}:{m.group(2)}", "text": m.group(3).strip(), "last": ""})
    save()
    await msg.reply_text("✅ ثبت شد؛ هر روز در این ساعت (وقت ایران) ارسال می‌شود.")


COMMANDS = {
    "ban": (c_ban, 1), "unban": (c_unban, 1), "kick": (c_kick, 1), "mute": (c_mute, 1),
    "unmute": (c_unmute, 1), "warn": (c_warn, 1), "unwarn": (c_unwarn, 1), "clearwarns": (c_unwarn, 1),
    "del": (c_del, 1), "filter": (c_filter, 1), "unfilter": (c_filter, 1),
    "setwelcome": (c_text, 1), "setgoodbye": (c_text, 1), "setrules": (c_text, 1), "setaddtext": (c_text, 1),
    "pin": (c_pin, 1), "unpin": (c_pin, 1), "clean": (c_clean, 1),
    "setreply": (c_reply, 1), "delreply": (c_reply, 1), "help": (c_help, 1),
    "setjoin": (c_setjoin, 1), "schedule": (c_sched, 1), "unschedule": (c_sched, 1),
    "panel": (c_panel, 0), "rules": (c_rules, 0), "report": (c_report, 0), "ping": (c_ping, 0),
    "id": (c_info, 0), "time": (c_info, 0), "stat": (c_stat, 0), "me": (c_stat, 0),
}
for _n in ROLECMDS:
    COMMANDS[_n] = (c_role, 1)


OWNER_TEXT = "👑 پنل مالک ربات"
OWNER_CMDS = {"gban", "ungban", "bangroup", "unbangroup"}


def owner_kb():
    return Markup([
        [b("📊 آمار کلی", "o:stats"), b("👥 گروه‌ها", "o:groups")],
        [b("📢 پیام همگانی", "o:bc"), b("💾 بک‌آپ", "o:backup")],
        [b("🔘 دکمه‌های پیوی", "o:pvb"), b("🎛 دکمه‌های پنل گروه", "o:gb")],
        [b("✏️ متن استارت", "o:stext"), b("🚫 بن‌های سراسری", "o:bans")],
        [b(f"⏻ ربات: {'خاموش' if G['off'] else 'روشن'}", "o:power")],
    ])


def owner_stats_text():
    gs = groups()
    msgs = dele = users = 0
    for k in gs:
        d = chat_db(int(k))
        s = sum_stats(d, 24)
        msgs += s.get("msgs", 0)
        dele += s.get("deleted", 0)
        users += len(d["names"])
    return (
        f"📊 آمار کلی\n\nگروه‌ها : {len(gs)}\nکاربران ثبت‌شده در گروه‌ها : {users}\n"
        f"کاربران پیوی : {len(G['users'])}\nپیام‌های ۲۴ ساعت اخیر : {msgs}\n"
        f"پیام‌های پاک‌شده (۲۴ ساعت) : {dele}\nکاربران بن سراسری : {len(G['gbans'])}\n"
        f"گروه‌های بن‌شده : {len(G['bgroups'])}"
    )


def all_buttons(scope):
    base = PV_DEFAULT if scope == "pv" else G_DEFAULT
    items = [(k, G["labels"].get(k) or default, "default", None) for k, default in base]
    items += [(c["key"], c["text"], c["kind"], c) for c in G["btns"][scope]]
    return items


def find_btn(scope, key):
    return next((it for it in all_buttons(scope) if it[0] == key), None)


def btn_list_kb(scope):
    rows = []
    for key, lab, kind, _ in all_buttons(scope):
        mark = "🙈 " if key in G["hidden"] else ""
        icon = {"url": " 🔗", "text": " 💬"}.get(kind, "")
        rows.append([b(f"{mark}{lab}{icon}", f"o:bi:{scope}:{key}")])
    rows.append([b("➕ افزودن دکمه", f"o:ba:{scope}")])
    rows.append([b("♻️ بازگشت به پیش‌فرض", f"o:br:{scope}")])
    rows.append([b("◄ بازگشت", "o:main")])
    return Markup(rows)


def btn_item_text(item):
    key, lab, kind, c = item
    kinds = {"default": "پیش‌فرض", "url": "لینک", "text": "پاسخ متنی"}
    lines = [f"🔘 دکمه: {lab}", f"نوع: {kinds[kind]}", f"وضعیت: {'مخفی' if key in G['hidden'] else 'نمایان'}"]
    if c:
        lines.append(("آدرس: " if kind == "url" else "متن جواب: ") + c["val"][:200])
    return "\n".join(lines)


def btn_item_kb(scope, item):
    key, lab, kind, c = item
    rows = [[b("✏️ تغییر نام", f"o:bn:{scope}:{key}"), b("🙈 مخفی / نمایش", f"o:bh:{scope}:{key}")]]
    if c:
        rows.append([b("🔗 تغییر لینک" if kind == "url" else "💬 تغییر متن جواب", f"o:bv:{scope}:{key}")])
        rows.append([b("⬆️", f"o:bu:{scope}:{key}"), b("⬇️", f"o:bd:{scope}:{key}"), b("🗑 حذف", f"o:bx:{scope}:{key}")])
    rows.append([b("◄ بازگشت", "o:pvb" if scope == "pv" else "o:gb")])
    return Markup(rows)


def start_kb():
    rows = []
    for key, default in PV_DEFAULT:
        if key in G["hidden"]:
            continue
        text = G["labels"].get(key) or default
        rows.append([Btn(text, url=ADD_LINK) if key == "pv_add" else b(text, "x:help:0")])
    for c in G["btns"]["pv"]:
        if c["key"] not in G["hidden"]:
            rows.append([custom_btn(c, 0)])
    return Markup(rows)


def pv_help_kb():
    btns = [b(name, f"x:{k}:0") for k, name in HELP_ITEMS]
    return Markup(grid(btns) + [[b("◄ بازگشت", "x:back:0")]])


async def show_pv(q, context, text, markup):
    msg = q.message
    try:
        await context.bot.edit_message_text(text, chat_id=msg.chat_id, message_id=msg.message_id, reply_markup=markup)
    except Exception as e:
        logging.warning("pv edit failed: %s", e)
        await context.bot.send_message(msg.chat_id, text, reply_markup=markup)


#END
async def on_pv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    arg = (q.data or "").split(":")[1]
    await safe_answer(q)
    if arg == "help":
        await show_pv(q, context, "📚 راهنمای دستورات :", pv_help_kb())
    elif arg == "back":
        await show_pv(q, context, G["start_text"], start_kb())
    elif arg in HELP:
        await show_pv(q, context, HELP[arg], Markup([[b("◄ بازگشت", "x:help:0")]]))


async def broadcast(context, targets, text):
    ok = 0
    for tg in targets:
        try:
            await context.bot.send_message(int(tg), text)
            ok += 1
        except Exception:
            pass
        await asyncio.sleep(0.1)
    try:
        await context.bot.send_message(OWNER_ID, f"📢 پیام همگانی برای {ok} از {len(targets)} مقصد ارسال شد.")
    except Exception:
        pass


async def pv_state(update, context):
    msg, user = update.effective_message, update.effective_user
    st = context.user_data.get("await")
    if not st:
        return False
    text = msg.text.strip()
    if text.lower() in ("/cancel", "لغو"):
        context.user_data.pop("await", None)
        await msg.reply_text("لغو شد.")
        return True
    step = st["step"]
    if step == "restore":
        context.user_data.pop("await", None)
        cid = st["cid"]
        if not await is_admin(context, cid, user.id):
            await msg.reply_text("شما مدیر آن گروه نیستید.")
            return True
        try:
            n = load_backup(chat_db(cid), text)
            save()
            await msg.reply_text(f"✅ بازگردانی انجام شد ({n} مورد).")
        except Exception:
            await msg.reply_text("❌ کد بک‌آپ معتبر نیست.")
        return True
    if user.id != OWNER_ID:
        context.user_data.pop("await", None)
        return False
    ud = context.user_data
    if step == "stext":
        G["start_text"] = text
        ud.pop("await", None)
        save()
        await msg.reply_text("✅ متن استارت ثبت شد.", reply_markup=Markup([[b("◄ پنل مالک", "o:main")]]))
    elif step == "bc":
        ud["bc"] = text
        ud.pop("await", None)
        await msg.reply_text(
            f"پیش‌نمایش:\n\n{text}\n\nارسال به:",
            reply_markup=Markup([[b("👥 همه‌ی گروه‌ها", "o:bcg")], [b("👤 کاربران پیوی", "o:bcu")], [b("❌ لغو", "o:bcx")]]),
        )
    elif step == "btn_text":
        st["text"], st["step"] = text, "btn_kind"
        await msg.reply_text("نوع دکمه را انتخاب کنید:", reply_markup=Markup([[b("🔗 لینک", "o:bk:url"), b("💬 متن جواب", "o:bk:text")]]))
    elif step in ("btn_val", "setval"):
        val = text
        kind = st.get("kind")
        if step == "setval":
            c = (find_btn(st["scope"], st["key"]) or (0, 0, 0, None))[3]
            kind = c["kind"] if c else None
        if kind == "url":
            if "://" not in val:
                val = "https://" + val
            if " " in val:
                await msg.reply_text("لینک نباید فاصله داشته باشد. دوباره بفرستید:")
                return True
        if step == "btn_val":
            cid_ = G["nid"]
            G["nid"] += 1
            G["btns"][st["scope"]].append({"id": cid_, "key": f"c{cid_}", "text": st["text"], "kind": kind, "val": val})
            note = "✅ دکمه اضافه شد."
        else:
            c = (find_btn(st["scope"], st["key"]) or (0, 0, 0, None))[3]
            if c:
                c["val"] = val
            note = "✅ ثبت شد."
        ud.pop("await", None)
        save()
        back = "o:pvb" if st["scope"] == "pv" else "o:gb"
        await msg.reply_text(note, reply_markup=Markup([[b("◄ بازگشت به دکمه‌ها", back)]]))
    elif step == "rename":
        item = find_btn(st["scope"], st["key"])
        if item:
            if item[3]:
                item[3]["text"] = text
            else:
                G["labels"][st["key"]] = text
        ud.pop("await", None)
        save()
        back = "o:pvb" if st["scope"] == "pv" else "o:gb"
        await msg.reply_text("✅ نام دکمه عوض شد.", reply_markup=Markup([[b("◄ بازگشت به دکمه‌ها", back)]]))
    return True


async def owner_cmd(update, context, cmd, args):
    msg = update.effective_message
    if not args or not args[0].lstrip("-").isdigit():
        await msg.reply_text("مثال: /gban 12345")
        return
    val = int(args[0])
    if cmd == "gban" and val not in G["gbans"]:
        G["gbans"].append(val)
    elif cmd == "ungban" and val in G["gbans"]:
        G["gbans"].remove(val)
    elif cmd == "bangroup":
        if str(val) not in G["bgroups"]:
            G["bgroups"].append(str(val))
        try:
            await context.bot.leave_chat(val)
        except Exception:
            pass
    elif cmd == "unbangroup" and str(val) in G["bgroups"]:
        G["bgroups"].remove(str(val))
    save()
    await msg.reply_text("✅ انجام شد.")


async def on_owner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != OWNER_ID:
        await safe_answer(q, "این بخش مخصوص مالک ربات است.", True)
        return
    await safe_answer(q)
    parts = (q.data or "").split(":")
    act, a = parts[1], parts[2:]
    chat_id = q.message.chat_id
    ud = context.user_data
    home = Markup([[b("◄ بازگشت", "o:main")]])

    async def ask(state, prompt):
        ud["await"] = state
        await context.bot.send_message(chat_id, prompt + "\n(برای لغو: /cancel)")

    async def item_view(scope, key):
        item = find_btn(scope, key)
        if item:
            await show_pv(q, context, btn_item_text(item), btn_item_kb(scope, item))

    if act == "main":
        await show_pv(q, context, OWNER_TEXT, owner_kb())
    elif act == "stats":
        await show_pv(q, context, owner_stats_text(), home)
    elif act == "groups":
        rows = [[b(f"{DB[k].get('title') or k} ({k})", f"o:g:{k}")] for k in groups()[:40]]
        await show_pv(q, context, f"👥 گروه‌ها ({len(groups())})", Markup(rows + [[b("◄ بازگشت", "o:main")]]))
    elif act == "g":
        d = chat_db(int(a[0]))
        text = (f"👥 {d['title'] or a[0]}\nآیدی: {a[0]}\nکاربران ثبت‌شده: {len(d['names'])}\n"
                f"قفل‌های فعال: {sum(1 for v in d['locks'].values() if v)}\nمالکین: {len(role_uids(d, 'owners'))}")
        await show_pv(q, context, text, Markup([
            [b("🚪 خروج ربات", f"o:leave:{a[0]}"), b("🚫 بن گروه", f"o:bang:{a[0]}")],
            [b("◄ بازگشت", "o:groups")],
        ]))
    elif act in ("leave", "bang"):
        if act == "bang" and a[0] not in G["bgroups"]:
            G["bgroups"].append(a[0])
            save()
        try:
            await context.bot.leave_chat(int(a[0]))
        except Exception:
            pass
        await show_pv(q, context, "✅ انجام شد.", Markup([[b("◄ گروه‌ها", "o:groups")]]))
    elif act == "bc":
        await ask({"step": "bc"}, "📢 متن پیام همگانی را بفرستید:")
    elif act in ("bcg", "bcu"):
        text = ud.pop("bc", "")
        if text:
            spawn(broadcast(context, groups() if act == "bcg" else G["users"], text))
            await show_pv(q, context, "⏳ ارسال شروع شد؛ نتیجه را برایتان می‌فرستم.", home)
    elif act == "bcx":
        ud.pop("bc", None)
        await show_pv(q, context, OWNER_TEXT, owner_kb())
    elif act == "backup":
        try:
            bio = io.BytesIO(json.dumps(DB, ensure_ascii=False, indent=1).encode())
            await context.bot.send_document(chat_id, bio, filename="backup.json", caption="💾 بک‌آپ کامل داده‌ها")
        except Exception as e:
            logging.warning("owner backup failed: %s", e)
            await context.bot.send_message(chat_id, "ارسال فایل انجام نشد.")
    elif act in ("pvb", "gb"):
        scope = "pv" if act == "pvb" else "g"
        title = "🔘 دکمه‌های پیوی" if scope == "pv" else "🎛 دکمه‌های پنل گروه"
        await show_pv(q, context, f"{title}\n\nبرای ویرایش هر دکمه روی آن بزنید.", btn_list_kb(scope))
    elif act == "bi":
        await item_view(a[0], a[1])
    elif act == "ba":
        await ask({"step": "btn_text", "scope": a[0]}, "متن دکمه را بفرستید:")
    elif act == "bk":
        st = ud.get("await")
        if st and st.get("step") == "btn_kind":
            st["kind"], st["step"] = a[0], "btn_val"
            await context.bot.send_message(chat_id, ("لینک را بفرستید (مثلا https://...):" if a[0] == "url" else "متن جواب را بفرستید:") + "\n(برای لغو: /cancel)")
    elif act == "bn":
        await ask({"step": "rename", "scope": a[0], "key": a[1]}, "نام جدید دکمه را بفرستید:")
    elif act == "bv":
        await ask({"step": "setval", "scope": a[0], "key": a[1]}, "مقدار جدید (لینک یا متن) را بفرستید:")
    elif act == "bh":
        if a[1] in G["hidden"]:
            G["hidden"].remove(a[1])
        else:
            G["hidden"].append(a[1])
        save()
        await item_view(a[0], a[1])
    elif act in ("bu", "bd"):
        lst = G["btns"][a[0]]
        i = next((n for n, x in enumerate(lst) if x["key"] == a[1]), None)
        j = None if i is None else (i - 1 if act == "bu" else i + 1)
        if i is not None and 0 <= j < len(lst):
            lst[i], lst[j] = lst[j], lst[i]
            save()
        await item_view(a[0], a[1])
    elif act == "bx":
        G["btns"][a[0]] = [x for x in G["btns"][a[0]] if x["key"] != a[1]]
        if a[1] in G["hidden"]:
            G["hidden"].remove(a[1])
        save()
        await show_pv(q, context, "🗑 حذف شد.", btn_list_kb(a[0]))
    elif act == "br":
        base = PV_DEFAULT if a[0] == "pv" else G_DEFAULT
        keys = {k for k, _ in base} | {c["key"] for c in G["btns"][a[0]]}
        for k in keys:
            G["labels"].pop(k, None)
        G["hidden"] = [k for k in G["hidden"] if k not in keys]
        G["btns"][a[0]] = []
        save()
        await show_pv(q, context, "♻️ به حالت پیش‌فرض برگشت.", btn_list_kb(a[0]))
    elif act == "stext":
        await ask({"step": "stext"}, f"متن فعلی:\n\n{G['start_text']}\n\nمتن جدید استارت را بفرستید:")
    elif act == "power":
        G["off"] = not G["off"]
        save()
        await show_pv(q, context, OWNER_TEXT, owner_kb())
    elif act == "bans":
        text = (f"🚫 بن‌های سراسری\n\nکاربران: {', '.join(map(str, G['gbans'])) or 'ندارد'}\n"
                f"گروه‌ها: {', '.join(G['bgroups']) or 'ندارد'}\n\n"
                "/gban آیدی | /ungban آیدی\n/bangroup آیدی | /unbangroup آیدی")
        await show_pv(q, context, text, home)


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if user.id not in G["users"]:
        G["users"].append(user.id)
        save()
    if await pv_state(update, context):
        return
    text = msg.text.strip()
    cmd, rest = parse_cmd(text)
    if user.id == OWNER_ID and (text == "مالک" or cmd in ("owner", "panel")):
        await msg.reply_text(OWNER_TEXT, reply_markup=owner_kb())
    elif user.id == OWNER_ID and cmd in OWNER_CMDS:
        await owner_cmd(update, context, cmd, rest.split())
    elif cmd == "start":
        await msg.reply_text(G["start_text"], reply_markup=start_kb())
    elif cmd == "help":
        await msg.reply_text("📚 راهنمای دستورات :", reply_markup=pv_help_kb())
    elif cmd == "id":
        await msg.reply_text(f"🆔 {user.id}")
    elif cmd == "ping":
        await msg.reply_text("🏓 آنلاینم!")


async def on_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat, user = update.effective_message, update.effective_chat, update.effective_user
    if msg is None or not msg.text or user is None or user.is_bot:
        return
    if chat.type == ChatType.PRIVATE:
        await handle_pv(update, context)
        return
    if chat.type not in GROUP_TYPES:
        return
    cmd, rest = parse_cmd(msg.text)
    if cmd is None or cmd not in COMMANDS:
        return
    d = chat_db(chat.id)
    args = rest.split()
    func, level = COMMANDS[cmd]
    slash = msg.text.strip().startswith("/")
    if level >= 1:
        if not await is_admin(context, chat.id, user.id):
            return
        if not slash and cmd in NEEDS_TARGET and not msg.reply_to_message and not any(
            a.startswith("@") or a.translate(FA_DIGITS).isdigit() for a in args
        ):
            return
    try:
        await func(update, context, d, cmd, rest, args)
    except Exception:
        logging.exception("command %s failed", cmd)
        await msg.reply_text("⚠️ خطایی رخ داد. دوباره امتحان کنید.")


CAP_EMOJIS = ["🍎", "🍌", "🍇", "🍒", "🚗", "⚽", "🐶", "🌙", "⭐", "🎈", "🍕", "🔔"]


async def delayed_delete(msg, secs):
    await asyncio.sleep(secs)
    try:
        await msg.delete()
    except Exception:
        pass


async def delayed_delete_id(context, cid, mid, secs):
    await asyncio.sleep(secs)
    try:
        await context.bot.delete_message(cid, mid)
    except Exception:
        pass


async def remind(context, cid, uid, text, kb=None, ttl=15):
    key = (cid, uid)
    if time.time() - REMIND.get(key, 0) > 60:
        REMIND[key] = time.time()
        try:
            m = await context.bot.send_message(cid, text, reply_markup=kb)
            spawn(delayed_delete_id(context, cid, m.message_id, ttl))
        except Exception as e:
            logging.warning("remind failed: %s", e)


async def is_joined(context, d, uid):
    ch = d["fj_ch"]
    hit = JOIN_CACHE.get((ch, uid))
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    ok = True
    try:
        m = await context.bot.get_chat_member(int(ch) if ch.lstrip("-").isdigit() else ch, uid)
        ok = str(getattr(m.status, "value", m.status)).lower() not in ("left", "kicked")
    except Exception as e:
        logging.warning("join check failed: %s", e)
    JOIN_CACHE[(ch, uid)] = (time.time(), ok)
    return ok


def count_add(d, adder, joiner_id):
    k = str(joiner_id)
    if k in d["addedset"]:
        return
    d["addedset"][k] = adder.id
    d["adds"][str(adder.id)] = d["adds"].get(str(adder.id), 0) + 1
    remember(d, adder)


async def start_captcha(context, cid, u, d):
    opts = random.sample(CAP_EMOJIS, 6)
    ans = random.choice(opts)
    PENDING[(cid, u.id)] = {"ans": ans, "tries": 0, "mid": None}
    kb = Markup(grid([b(e, f"v:{cid}:{u.id}:{e}") for e in opts], 3))
    m = await context.bot.send_message(
        cid, f"{mention(u)} برای ورود، ایموجی «{ans}» را انتخاب کنید ({d['cap_s']} ثانیه فرصت دارید).", reply_markup=kb
    )
    PENDING[(cid, u.id)]["mid"] = m.message_id
    spawn(captcha_timeout(context, cid, u.id, d["cap_s"]))


async def captcha_fail(context, cid, uid):
    st = PENDING.pop((cid, uid), None)
    if not st:
        return
    try:
        await context.bot.ban_chat_member(cid, uid)
        await context.bot.unban_chat_member(cid, uid, only_if_banned=True)
    except Exception as e:
        logging.warning("captcha kick failed: %s", e)
    try:
        await context.bot.delete_message(cid, st["mid"])
    except Exception:
        pass


async def captcha_timeout(context, cid, uid, secs):
    await asyncio.sleep(secs)
    await captcha_fail(context, cid, uid)


async def on_verify(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    parts = (q.data or "").split(":", 3)
    try:
        cid, uid, emo = int(parts[1]), int(parts[2]), parts[3]
    except (IndexError, ValueError):
        return
    if q.from_user.id != uid:
        await safe_answer(q, "این دکمه برای شما نیست.", True)
        return
    st = PENDING.get((cid, uid))
    if not st:
        await safe_answer(q)
        return
    if emo == st["ans"]:
        PENDING.pop((cid, uid), None)
        await safe_answer(q, "✅ تایید شد.")
        try:
            await q.message.delete()
        except Exception:
            pass
    else:
        st["tries"] += 1
        if st["tries"] >= 2:
            await safe_answer(q, "❌ اشتباه بود.", True)
            await captcha_fail(context, cid, uid)
        else:
            await safe_answer(q, "❌ اشتباه است؛ یک فرصت دیگر دارید.", True)


#END
async def welcome_user(context, cid, u, d, title=""):
    key = (cid, u.id)
    now = time.time()
    if now - WELCOMED.get(key, 0) < 60:
        return
    WELCOMED[key] = now
    remember(d, u)
    d["joined"].setdefault(str(u.id), now)
    bump(d, "joins")
    save()
    try:
        if d["welcome"]:
            text = d["welcome_text"].replace("{name}", mention(u)).replace("{group}", title or "")
            await context.bot.send_message(cid, text)
        if d["cap_on"]:
            await start_captcha(context, cid, u, d)
    except Exception as e:
        logging.warning("welcome failed: %s", e)


async def notify_owner(context, text):
    try:
        await context.bot.send_message(OWNER_ID, text)
    except Exception:
        pass


async def install(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    cid = msg.chat_id
    d = chat_db(cid)
    d["title"] = msg.chat.title or d["title"]
    try:
        for a in await context.bot.get_chat_administrators(cid):
            u = a.user
            if u.is_bot:
                continue
            remember(d, u)
            role = "owners" if str(getattr(a.status, "value", a.status)).lower() in OWNER_STATUSES else "admins"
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
        f"🔰 {BOT_NAME} با موفقیت در گروه نصب شد\n\n➕ مالک گروه:\n{owners}\n\n➕ ادمین های گروه:\n{admins}\n\n"
        "🛠 بطور پیشفرض قفل های زیر فعال شد :\n\n✅ قفل لینک\n✅ قفل هایپر لینک\n✅ قفل فایل\n✅ قفل ربات\n"
        "✅ قفل سرویس کوارک\n✅ خوش آمدگویی\n\n📚 برای مشاهده راهنما کلمه «راهنما» را ارسال نمایید\n"
        "⚙️ برای دریافت پنل تنظیمات کلمه «پنل» را ارسال نمایید",
    )
    await notify_owner(context, f"➕ ربات به گروه «{d['title'] or cid}» اضافه شد.\nآیدی: {cid}")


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
        if u.id in G["gbans"] or u.id in d["banned"] or (u.is_bot and d["locks"]["bot"] and not adder_ok):
            try:
                await context.bot.ban_chat_member(cid, u.id)
            except Exception as e:
                logging.warning("auto ban failed: %s", e)
            continue
        if adder and adder.id != u.id and not u.is_bot:
            count_add(d, adder, u.id)
        if not u.is_bot:
            await welcome_user(context, cid, u, d, msg.chat.title or "")
    save()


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
        d = chat_db(cm.chat.id)
        if cm.from_user and cm.from_user.id != u.id and not cm.from_user.is_bot:
            count_add(d, cm.from_user, u.id)
        await welcome_user(context, cm.chat.id, u, d, cm.chat.title)


async def treason_check(context, cid, actor, d):
    if not d["tr_on"] or not await is_admin(context, cid, actor.id) or await is_owner(context, cid, actor.id):
        return
    now = time.time()
    hist = [x for x in TREASONH.get((cid, actor.id), []) if now - x < d["tr_m"] * 60] + [now]
    TREASONH[(cid, actor.id)] = hist
    if len(hist) >= d["tr_n"]:
        TREASONH[(cid, actor.id)] = []
        d["roles"]["admins"].pop(str(actor.id), None)
        _cache.pop((cid, actor.id), None)
        try:
            await context.bot.promote_chat_member(
                cid, actor.id, can_delete_messages=False, can_restrict_members=False,
                can_invite_users=False, can_pin_messages=False, can_change_info=False, can_promote_members=False,
            )
        except Exception as e:
            logging.warning("demote failed: %s", e)
        save()
        await context.bot.send_message(cid, f"🔰 ضد خیانت: {label(d, actor.id)} به‌دلیل حذف پی‌درپی اعضا برکنار شد.")


def calm_touch(cid, d):
    n = d["calm_n"]
    if not n:
        return False
    now = time.time()
    dq = GROUPMSGS.setdefault(cid, [])
    dq.append(now)
    while dq and now - dq[0] > 60:
        dq.pop(0)
    if len(dq) > n:
        was = CALM.get(cid, 0) > now
        CALM[cid] = now + d["calm_m"] * 60
        CALM_ANN[cid] = True
        return not was
    return False


LINK_RE = re.compile(r"(https?://|www\.|t\.me/|\b[\w-]+\.(?:com|ir|org|net|me|io|info|xyz)\b)", re.I)
USER_RE = re.compile(r"@\w{3,}")
TAG_RE = re.compile(r"#\w+")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
PHONE_RE = re.compile(r"(\+?\d[\d\s\-]{8,}\d)")
EN_RE = re.compile(r"[A-Za-z]")
FA_RE = re.compile(r"[\u0600-\u06FF]")


async def enforce(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat, user = update.effective_message, update.effective_chat, update.effective_user
    if msg is None or chat is None or user is None or chat.type not in GROUP_TYPES or user.id == context.bot.id:
        return
    d = chat_db(chat.id)
    L = d["locks"]
    edited = update.edited_message is not None
    if chat.title and d["title"] != chat.title:
        d["title"] = chat.title

    async def kill():
        bump(d, "deleted")
        try:
            await msg.delete()
        except Exception as e:
            logging.warning("delete failed: %s", e)

    service = bool(msg.new_chat_members or msg.left_chat_member or msg.pinned_message
                   or msg.new_chat_title or msg.new_chat_photo or msg.delete_chat_photo)
    if service:
        gone = msg.left_chat_member
        if gone and not gone.is_bot:
            bump(d, "leaves")
            if d["goodbye"]:
                text = d["goodbye_text"].replace("{name}", mention(gone)).replace("{group}", chat.title or "")
                try:
                    await context.bot.send_message(chat.id, text)
                except Exception as e:
                    logging.warning("goodbye failed: %s", e)
            actor = msg.from_user
            if actor and actor.id != gone.id and not actor.is_bot:
                await treason_check(context, chat.id, actor, d)
        if L["service"]:
            await kill()
        elif d["svc"] and (msg.new_chat_members or gone):
            spawn(delayed_delete(msg, d["svc"]))
        return

    new_user = str(user.id) not in d["names"]
    first = d["joined"].setdefault(str(user.id), time.time())
    if not edited:
        bump(d, "msgs")
        us = d["ustat"].setdefault(str(user.id), {"m": 0})
        us["m"] = us.get("m", 0) + 1
    if remember(d, user):
        save()
    MSGC[0] += 1
    if MSGC[0] % 25 == 0:
        save()

    if not edited and calm_touch(chat.id, d):
        await context.bot.send_message(chat.id, f"🤫 حالت آرام فعال شد: هر عضو هر {d['calm_s']} ثانیه فقط یک پیام می‌تواند بدهد.")

    if await is_admin(context, chat.id, user.id):
        return
    if new_user and d["welcome"] and not user.is_bot and not edited:
        await welcome_user(context, chat.id, user, d, chat.title)
    if role_has(d, "special", user.id) or role_has(d, "exempt", user.id):
        return
    if (chat.id, user.id) in PENDING or is_muted(d, user.id) or user.id in d["banned"] or night_active(d):
        await kill()
        return

    now = time.time()
    if CALM.get(chat.id, 0) > now:
        ck = (chat.id, user.id)
        if now - CALMLAST.get(ck, 0) < d["calm_s"]:
            await kill()
            return
        CALMLAST[ck] = now

    if d["fj_on"] and d["fj_ch"] and not await is_joined(context, d, user.id):
        await kill()
        await remind(context, chat.id, user.id,
                     f"{mention(user)} برای ارسال پیام باید عضو {d['fj_ch']} شوید و دکمه‌ی زیر را بزنید.",
                     Markup([[b("✅ عضو شدم", f"j:ok:{chat.id}:{user.id}")]]), 60)
        return

    need, have = d["fadd_n"], d["adds"].get(str(user.id), 0)
    if need and have < need:
        skip = (not d["fadd_all"] and first < d["fadd_since"]) or (now - first < d["fadd_m"] * 60)
        if not skip:
            await kill()
            text = d["fadd_text"].replace("{name}", mention(user)).replace("{n}", str(need)).replace("{have}", str(have))
            await remind(context, chat.id, user.id, text)
            return

    text = msg.text or msg.caption or ""
    low = text.lower()

    if d["flood_n"] and not edited:
        fkey = (chat.id, user.id)
        hist = [x for x in FLOOD.get(fkey, []) if now - x < d["flood_s"]] + [now]
        FLOOD[fkey] = hist
        if len(hist) > d["flood_n"]:
            FLOOD[fkey] = []
            await kill()
            await punish(context, chat.id, user, d, d["flood_act"], "ارسال پیام رگباری")
            return

    if d["repeat_n"] and text and not edited:
        last, count = REPEAT.get((chat.id, user.id), ("", 0))
        count = count + 1 if last == low else 1
        REPEAT[(chat.id, user.id)] = (low, count)
        if count >= d["repeat_n"]:
            REPEAT[(chat.id, user.id)] = ("", 0)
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
        "link": bool(LINK_RE.search(text) or "url" in types), "hyperlink": "text_link" in types,
        "mention": bool(USER_RE.search(text)), "hashtag": bool(TAG_RE.search(text)),
        "text": bool(msg.text and not msg.text.startswith("/")), "photo": bool(msg.photo),
        "video": bool(msg.video), "videonote": bool(msg.video_note), "sticker": bool(msg.sticker),
        "gif": bool(msg.animation), "voice": bool(msg.voice), "audio": bool(msg.audio),
        "file": bool(msg.document and not msg.animation), "contact": bool(msg.contact),
        "location": bool(msg.location), "game": bool(msg.game or msg.dice), "poll": bool(msg.poll),
        "buttons": bool(msg.reply_markup), "forward": bool(forwarded), "edit": edited,
        "editmedia": bool(edited and (msg.photo or msg.video or msg.document or msg.animation or msg.audio)),
        "emoji": bool(EMOJI_RE.search(text)), "phone": bool(PHONE_RE.search(text)),
        "english": bool(EN_RE.search(text)), "persian": bool(FA_RE.search(text)),
        "long": len(text) > d["long_len"], "bot": bool(user.is_bot), "hidden": bool(msg.sender_chat),
    }
    for key, name, _ in LOCKS:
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


async def gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user, chat, msg = update.effective_user, update.effective_chat, update.effective_message
    in_group = chat is not None and chat.type in GROUP_TYPES
    if in_group and user is not None and msg is not None and (update.message or update.edited_message):
        d = chat_db(chat.id)
        d["authors"][str(msg.message_id)] = [user.id, user.full_name or str(user.id), user.username]
        if len(d["authors"]) > 3000:
            for k in list(d["authors"])[:500]:
                d["authors"].pop(k, None)
    if user is None or user.id == OWNER_ID:
        return
    if in_group and str(chat.id) in G["bgroups"]:
        try:
            await context.bot.leave_chat(chat.id)
        except Exception:
            pass
        raise ApplicationHandlerStop
    if G["off"]:
        raise ApplicationHandlerStop
    if user.id in G["gbans"]:
        if in_group and msg is not None:
            try:
                await msg.delete()
            except Exception:
                pass
            try:
                await context.bot.ban_chat_member(chat.id, user.id)
            except Exception:
                pass
        raise ApplicationHandlerStop


async def debug_updates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = update.effective_message
    if m is None or not m.text:
        logging.info("UPDATE: %s", str(update.to_dict())[:500])


async def scheduler(app):
    while True:
        await asyncio.sleep(20)
        try:
            now = time.time()
            ir = datetime.now(timezone(timedelta(minutes=210)))
            hm, day = ir.strftime("%H:%M"), ir.strftime("%Y-%m-%d")
            for cid, until in list(CALM.items()):
                if until < now and CALM_ANN.get(cid):
                    CALM_ANN[cid] = False
                    await app.bot.send_message(cid, "✅ حالت آرام خاموش شد.")
            for key in groups():
                for item in DB[key].get("sched", []):
                    if item["time"] == hm and item.get("last") != day:
                        item["last"] = day
                        save()
                        await app.bot.send_message(int(key), item["text"])
        except Exception as e:
            logging.warning("scheduler: %s", e)


async def post_init(app):
    spawn(scheduler(app))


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
        .post_init(post_init)
        .build()
    )
    app.add_handler(TypeHandler(Update, gate), group=-2)
    app.add_handler(TypeHandler(Update, debug_updates), group=-1)
    app.add_handler(MessageHandler(filters.TEXT, on_command))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_members))
    app.add_handler(CallbackQueryHandler(on_pv, pattern=r"^x:"))
    app.add_handler(CallbackQueryHandler(on_owner, pattern=r"^o:"))
    app.add_handler(CallbackQueryHandler(on_custom, pattern=r"^u:"))
    app.add_handler(CallbackQueryHandler(on_join, pattern=r"^j:"))
    app.add_handler(CallbackQueryHandler(on_verify, pattern=r"^v:"))
    app.add_handler(CallbackQueryHandler(on_button, pattern=r"^[pknclahszr]:"))
    app.add_handler(ChatMemberHandler(on_chat_member, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, enforce), group=1)
    app.add_handler(
        MessageHandler(filters.TEXT & filters.ChatType.GROUPS & ~filters.COMMAND, auto_reply), group=2
    )
    app.add_error_handler(on_error)
    app.run_polling(
        allowed_updates=["message", "edited_message", "callback_query", "chat_member"],
        bootstrap_retries=-1,
    )


if __name__ == "__main__":
    main()


#END
