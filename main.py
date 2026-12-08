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
    raise SystemExit("فایل config.py ساخته نشده است.")

BASE_URL = "https://k.zetser.ir/bot"
BASE_FILE_URL = "https://k.zetser.ir/file/bot"

GROUP_TYPES = (ChatType.GROUP, ChatType.SUPERGROUP)
ADMIN_STATUSES = {"administrator", "creator", "owner", "admin"}
PANEL_TEXT = "• لطفا بخش مورد نظر را انتخاب کنید :"
SOON = "🚧 این بخش به‌زودی اضافه می‌شود."
DEFAULT_WELCOME = "🌹 {name} به گروه خوش آمدی!"
FLOOD_SECS = 6
PUNISH_NAMES = {"mute": "سکوت", "ban": "بن", "kick": "حذف از گروه"}

TZS = [(210, "تهران"), (270, "کابل"), (240, "دبی"), (180, "استانبول"), (0, "UTC")]
AUTOLOCKS = [None, (23, 7), (0, 8), (22, 6), (1, 9)]
TEMPS = [0, 30, 60, 300]
ADDS = [0, 1, 3, 5, 10]
LIMITS = [0, 200, 500, 1000]
FLOODS = [0, 3, 5, 7, 10]

FLOOD = {}
MSG_AUTHORS = {}
PENDING = set()
WELCOMED = {}
REMIND = {}
JOIN_CACHE = {}
TREASON = {}
TASKS = set()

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

ADV = [
    ("temp", "⏱ رسانه موقت"), ("treason", "🔰 ضد خیانت"),
    ("verify", "🔎 تایید هویت"), ("forcejoin", "📮 عضویت اجباری"),
    ("forceadd", "🔮 اد اجباری"), ("welcome", "💬 خوش آمد"),
    ("warns", "⚠️ تنظیم اخطار"), ("punish", "⚖️ نوع مجازات"),
    ("tabchi", "📚 ضد تبچی"), ("strict", "✂️ سختگیرانه"),
    ("autolock", "✅ قفل خودکار"), ("flood", "🖋 پیام رگباری"),
    ("limit", "♻️ قفل لیمیت"), ("perms", "⚙️ اختیارات گروه"),
    ("features", "🔒 قفل امکانات"), ("clean", "🧹 پاکسازی گروه"),
    ("tz", "🧭 Time Zone"), ("reports", "📫 گزارشات"),
]
OPTS = [
    ("delcmd", "حذف دستور مدیران بعد از اجرا"),
    ("warnmsg", "نمایش پیام اخطار در گروه"),
]
FEATS = [
    ("chat", "قفل چت (فقط مدیران)"),
    ("media", "قفل همه‌ی رسانه‌ها"),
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
    "locks": "🔒 با «پنل» ← «قفل ها» هر قفل را روشن یا خاموش کنید. قفل‌های روشن پیام‌های ممنوع اعضا را پاک می‌کنند. ربات باید ادمین باشد و اجازه‌ی حذف پیام داشته باشد.\n\nفوروارد مجاز: /allowfwd @منبع و /delfwd @منبع\nیوزرنیم مجاز: /allowuser @نام و /deluser @نام",
    "settings": "⚙️ همه‌ی تنظیمات از «پنل ← تنظیمات پیشرفته» با زدن دکمه‌ها عوض می‌شود. هر بار زدن یک دکمه، مقدار بعدی انتخاب می‌شود و وضعیت بالای صفحه نشان داده می‌شود.",
    "tabchi": "📚 ضد تبچی: اگر عضوی که اولین بار پیام می‌دهد لینک، یوزرنیم، مخاطب یا فوروارد تبلیغاتی بفرستد، پیامش پاک و خودش بن می‌شود.",
    "punish": "⚖️ دستورها با ریپلای روی پیام کاربر، یا با یوزرنیم/آیدی بعد از دستور (مثلا /mute @user):\n/mute و /unmute ← سکوت\n/ban و /unban ← بن\n/warn و /unwarn ← اخطار\n\nنوع مجازات بعد از پر شدن اخطارها از «تنظیمات پیشرفته ← نوع مجازات» عوض می‌شود. «سختگیرانه» هم برای هر قفل‌شکنی اخطار می‌دهد.",
    "userpanel": "👤 دستورهای اعضا:\n/me ← مشخصات و اخطارهای شما\n/id ← شناسه\n/time ← ساعت گروه\n/report ← (با ریپلای) گزارش به مدیران",
    "roles": "👑 با ریپلای یا یوزرنیم:\n/addadmin و /deladmin ← مدیر ربات\n/special و /unspecial ← عضو ویژه\n/exempt و /unexempt ← معاف از قفل‌ها",
    "words": "🔤 /filter کلمه ← افزودن کلمه به فیلتر\n/unfilter کلمه ← حذف کلمه\n(قفل «فحش» خودکار روشن می‌شود)",
    "welcome": "💬 از «تنظیمات پیشرفته ← خوش آمد» روشن و خاموش کنید.\nمتن دلخواه: /setwelcome متن\nداخل متن می‌توانید {name} و {group} بنویسید.\nمثال: /setwelcome سلام {name} به {group} خوش آمدی\n«تایید هویت» هم از همان صفحه روشن می‌شود: عضو جدید باید یک دکمه بزند وگرنه بعد از ۲ دقیقه حذف می‌شود.",
    "forceadd": "🔮 از «تنظیمات پیشرفته ← اد اجباری» تعداد اد لازم را انتخاب کنید (۱، ۳، ۵، ۱۰). تا وقتی کاربر آن تعداد نفر را اد نکرده، پیامش پاک می‌شود. شمارش فقط وقتی کار می‌کند که کوارک پیام ورود عضو را به ربات بدهد.",
    "forcejoin": "📮 /setjoin @کانال ← تنظیم کانال\n/setjoin off ← خاموش\nبعد از تنظیم، از «تنظیمات پیشرفته ← عضویت اجباری» روشن کنید. ربات باید ادمین کانال باشد.",
    "stats": "📊 آمار پیام‌های پاک‌شده، اخطارها، بن‌ها و اعضای جدید از «تنظیمات پیشرفته ← گزارشات» دیده می‌شود.",
    "auto": "🤖 /setreply کلمه | جواب ← ثبت پاسخ خودکار\n/delreply کلمه ← حذف پاسخ\n\n📅 پست زمان‌بندی‌شده (هر روز، با ساعت منطقه‌ی زمانی گروه):\n/schedule 14:30 | متن پیام\n/unschedule 1 ← حذف شماره‌ی ۱",
    "clean": "🧹 /clean 50 ← پاک کردن ۵۰ پیام آخر (حداکثر ۲۰۰)\nیا روی یک پیام ریپلای کنید و /clean بفرستید تا همه‌ی پیام‌ها از آن پیام تا الان پاک شود.",
    "fun": "🎈 /time ← ساعت گروه\n/id ← شناسه\n/me ← مشخصات شما\n/report ← گزارش با ریپلای",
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
    for k in ("owners", "admins", "special", "muted", "banned", "exempt",
              "filters", "fwd", "uname", "sched"):
        d.setdefault(k, [])
    for k in ("warns", "names", "autoreply", "adds", "unames"):
        d.setdefault(k, {})
    d.setdefault("welcome", True)
    d.setdefault("welcome_text", DEFAULT_WELCOME)
    d.setdefault("max_warns", 3)
    d.setdefault("punish", "mute")
    d.setdefault("flood", 0)
    d.setdefault("temp", 0)
    d.setdefault("treason", False)
    d.setdefault("verify", False)
    d.setdefault("forcejoin", "")
    d.setdefault("forcejoin_on", False)
    d.setdefault("forceadd", 0)
    d.setdefault("tabchi", False)
    d.setdefault("strict", False)
    d.setdefault("autolock", 0)
    d.setdefault("limit", 0)
    d.setdefault("tz", 210)
    opts = d.setdefault("opts", {})
    opts.setdefault("delcmd", False)
    opts.setdefault("warnmsg", True)
    feat = d.setdefault("feat", {})
    feat.setdefault("chat", False)
    feat.setdefault("media", False)
    st = d.setdefault("stats", {})
    for k in ("deleted", "warned", "banned", "joined"):
        st.setdefault(k, 0)
    locks = d.setdefault("locks", {})
    for k, _ in ALL_LOCKS:
        locks.setdefault(k, k in DEFAULT_ON)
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


def cycle(order, cur):
    cur = cur if cur in order else order[0]
    return order[(order.index(cur) + 1) % len(order)]


def onoff(v):
    return "روشن" if v else "خاموش"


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


def lists_kb(c):
    btns = [b(name, f"l:{k}:{c}") for k, name in LISTS]
    return Markup(grid(btns) + [back_row(c)])


def adv_kb(c):
    btns = [b(name, f"a:{k}:{c}") for k, name in ADV]
    return Markup(grid(btns) + [back_row(c)])


def help_kb(c):
    btns = [b(name, f"h:{k}:{c}") for k, name in HELP_ITEMS]
    return Markup(grid(btns) + [back_row(c)])


def toggle_kb(d, c, kind, items):
    store = d["opts"] if kind == "o" else d["feat"]
    rows = [[b(("✓ " if store[k] else "") + name, f"{kind}:{k}:{c}")] for k, name in items]
    return Markup(rows + [back_row(c, "adv")])


def lists_text(d):
    return (
        "📋 لیست‌ها\n\n"
        f"مالکین : {len(d['owners'])}\nمدیران : {len(d['admins'])}\n"
        f"ویژه ها : {len(d['special'])}\nسکوت شدگان : {len(d['muted'])}\n"
        f"بن شدگان : {len(d['banned'])}\nاخطار گرفتگان : {len(d['warns'])}\n"
        f"معاف شدگان : {len(d['exempt'])}\nکلمات فیلتر : {len(d['filters'])}\n"
        f"پاسخ خودکار : {len(d['autoreply'])}\nفوروارد مجاز : {len(d['fwd'])}\n"
        f"یوزرنیم مجاز : {len(d['uname'])}\nپست زمان‌بندی : {len(d['sched'])}"
    )


def list_text(d, key):
    title = dict(LISTS)[key]
    if key == "warns":
        items = [f"{label(d, u)} : {n}" for u, n in d["warns"].items()]
    elif key in ("filters", "fwd", "uname"):
        items = list(d[key])
    elif key == "autoreply":
        items = [f"{k} ← {v[:40]}" for k, v in d["autoreply"].items()]
    elif key == "sched":
        items = [f"{x['time']} ← {x['text'][:40]}" for x in d["sched"]]
    else:
        items = [label(d, u) for u in d[key]]
    body = "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1)) or "خالی است."
    return f"📋 {title}\n\n{body}"


def adv_text(d):
    tz = dict(TZS).get(d["tz"], str(d["tz"]))
    al = AUTOLOCKS[d["autolock"]] if d["autolock"] < len(AUTOLOCKS) else None
    autolock = f"{al[0]}:00 تا {al[1]}:00" if al else "خاموش"
    flood = f"{d['flood']} پیام در {FLOOD_SECS} ثانیه" if d["flood"] else "خاموش"
    temp = f"{d['temp']} ثانیه" if d["temp"] else "خاموش"
    fadd = f"{d['forceadd']} نفر" if d["forceadd"] else "خاموش"
    limit = f"{d['limit']} حرف" if d["limit"] else "خاموش"
    fj = (d["forcejoin"] or "تنظیم نشده") + (" (روشن)" if d["forcejoin_on"] else " (خاموش)")
    lines = [
        "〰 تنظیمات پیشرفته :\n",
        f"خوش آمدگویی : {onoff(d['welcome'])}",
        f"تایید هویت : {onoff(d['verify'])}",
        f"حداکثر اخطار : {d['max_warns']}",
        f"نوع مجازات : {PUNISH_NAMES.get(d['punish'], d['punish'])}",
        f"پیام رگباری : {flood}",
        f"رسانه موقت : {temp}",
        f"ضد خیانت : {onoff(d['treason'])}",
        f"عضویت اجباری : {fj}",
        f"اد اجباری : {fadd}",
        f"ضد تبچی : {onoff(d['tabchi'])}",
        f"سختگیرانه : {onoff(d['strict'])}",
        f"قفل خودکار : {autolock}",
        f"قفل لیمیت : {limit}",
        f"منطقه زمانی : {tz}",
    ]
    return "\n".join(lines)


def stats_text(d):
    s = d["stats"]
    return (
        "📫 گزارشات و آمار فعالیت‌ها\n\n"
        f"پیام‌های پاک‌شده : {s['deleted']}\n"
        f"اخطارها : {s['warned']}\n"
        f"بن‌ها : {s['banned']}\n"
        f"اعضای جدید : {s['joined']}\n"
        f"مدیران ربات : {len(d['owners']) + len(d['admins'])}"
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


#END
def adv_action(d, arg):
    if arg in ("welcome", "treason", "verify", "tabchi", "strict"):
        d[arg] = not d[arg]
    elif arg == "warns":
        d["max_warns"] = cycle([2, 3, 4, 5], d["max_warns"])
    elif arg == "punish":
        d["punish"] = cycle(["mute", "ban", "kick"], d["punish"])
    elif arg == "flood":
        d["flood"] = cycle(FLOODS, d["flood"])
    elif arg == "temp":
        d["temp"] = cycle(TEMPS, d["temp"])
    elif arg == "forceadd":
        d["forceadd"] = cycle(ADDS, d["forceadd"])
    elif arg == "limit":
        d["limit"] = cycle(LIMITS, d["limit"])
    elif arg == "tz":
        d["tz"] = cycle([z for z, _ in TZS], d["tz"])
    elif arg == "autolock":
        d["autolock"] = (d["autolock"] + 1) % len(AUTOLOCKS)
    elif arg == "forcejoin":
        if not d["forcejoin"]:
            return "ابتدا کانال را تنظیم کنید: /setjoin @کانال (ربات باید ادمین کانال باشد)"
        d["forcejoin_on"] = not d["forcejoin_on"]
    elif arg == "clean":
        return "برای پاکسازی بنویسید: /clean 50 یا روی یک پیام ریپلای کنید و /clean بفرستید."
    else:
        return SOON
    return None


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
            elif arg in ("locks", "locks2"):
                page = 1 if arg == "locks" else 2
                title = "اول" if page == 1 else "دوم"
                await show(q, context, cid,
                           f"پنل تنظیمات گروه :\nپنل اصلی ← قفلها ← بخش {title}",
                           locks_kb(d, cid, page))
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
            if arg in dict(LISTS):
                await show(q, context, cid, list_text(d, arg), Markup([back_row(cid, "lists")]))

        elif kind == "a":
            if arg == "perms":
                await show(q, context, cid, "⚙️ اختیارات گروه :", toggle_kb(d, cid, "o", OPTS))
            elif arg == "features":
                await show(q, context, cid, "🔒 قفل امکانات :", toggle_kb(d, cid, "f", FEATS))
            elif arg == "reports":
                await show(q, context, cid, stats_text(d), Markup([back_row(cid, "adv")]))
            else:
                note = adv_action(d, arg)
                if not note:
                    save()
                    await show(q, context, cid, adv_text(d), adv_kb(cid))

        elif kind == "o":
            if arg in d["opts"]:
                d["opts"][arg] = not d["opts"][arg]
                save()
            await show(q, context, cid, "⚙️ اختیارات گروه :", toggle_kb(d, cid, "o", OPTS))

        elif kind == "f":
            if arg in d["feat"]:
                d["feat"][arg] = not d["feat"][arg]
                save()
            await show(q, context, cid, "🔒 قفل امکانات :", toggle_kb(d, cid, "f", FEATS))

        elif kind == "h":
            await show(q, context, cid, HELP.get(arg, SOON), Markup([back_row(cid, "help")]))
    finally:
        await safe_answer(q, note, bool(note))


async def on_verify(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    parts = (q.data or "").split(":")
    try:
        cid = int(parts[2])
        uid = int(parts[3])
    except (IndexError, ValueError):
        return
    if q.from_user.id != uid:
        await safe_answer(q, "این دکمه برای شما نیست.", True)
        return
    PENDING.discard((cid, uid))
    await safe_answer(q, "✅ تایید شد.")
    try:
        await q.message.delete()
    except Exception:
        pass


#END
def cmd_name(msg):
    return msg.text.split()[0][1:].split("@")[0].lower()


def resolve_target(msg, d, args):
    r = msg.reply_to_message
    if r is not None:
        if r.from_user is not None:
            return r.from_user
        hit = MSG_AUTHORS.get((msg.chat_id, r.message_id))
        if hit:
            return Who(*hit)
        logging.warning("reply without user: %s", r)
    for a in args or []:
        a2 = a.lstrip("@").lower()
        if a2.isdigit():
            return Who(int(a2), d["names"].get(a2, a2))
        if a2 in d["unames"]:
            uid = d["unames"][a2]
            return Who(uid, d["names"].get(str(uid), a2), a2)
    return None


async def admin_ctx(update, context):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if msg is None or user is None or chat.type not in GROUP_TYPES:
        return None
    if not await is_admin(context, chat.id, user.id):
        return None
    return chat, user, msg, chat_db(chat.id)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "سلام! 👋 ربات را داخل گروه ادمین کنید و «پنل» بنویسید."
    )


async def panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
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
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    await msg.reply_text("📚 راهنمای ربات صفحه اصلی :", reply_markup=help_kb(chat.id))


CMDS = {
    "mute": ("muted", True), "unmute": ("muted", False),
    "ban": ("banned", True), "unban": ("banned", False),
    "addadmin": ("admins", True), "deladmin": ("admins", False),
    "special": ("special", True), "unspecial": ("special", False),
    "exempt": ("exempt", True), "unexempt": ("exempt", False),
}
NEED_TARGET = "روی پیام کاربر ریپلای کنید، یا بعد از دستور یوزرنیم/آیدی بنویسید. مثال: /mute @user"


async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    key, add = CMDS[cmd_name(msg)]
    target = resolve_target(msg, d, context.args)
    if not target:
        await msg.reply_text(NEED_TARGET)
        return
    remember(d, target)
    lst = d[key]
    if add and target.id not in lst:
        lst.append(target.id)
    if not add and target.id in lst:
        lst.remove(target.id)
    if key == "banned":
        try:
            if add:
                d["stats"]["banned"] += 1
                await context.bot.ban_chat_member(chat.id, target.id)
            else:
                await context.bot.unban_chat_member(chat.id, target.id, only_if_banned=True)
        except Exception as e:
            logging.warning("ban api failed: %s", e)
    save()
    await msg.reply_text(f"✅ انجام شد: {label(d, target.id)}")


async def add_warn(context, cid, user, d, reason=""):
    remember(d, user)
    key = str(user.id)
    n = d["warns"].get(key, 0) + 1
    d["stats"]["warned"] += 1
    text = f"⚠️ اخطار {n} از {d['max_warns']} برای {label(d, user.id)}"
    if reason:
        text += f"\nدلیل: {reason}"
    if n >= d["max_warns"]:
        d["warns"].pop(key, None)
        act = d["punish"]
        if act == "mute":
            if user.id not in d["muted"]:
                d["muted"].append(user.id)
            text += "\n🔇 سکوت شد."
        else:
            if act == "ban" and user.id not in d["banned"]:
                d["banned"].append(user.id)
            d["stats"]["banned"] += 1
            try:
                await context.bot.ban_chat_member(cid, user.id)
                if act == "kick":
                    await context.bot.unban_chat_member(cid, user.id, only_if_banned=True)
            except Exception as e:
                logging.warning("ban api failed: %s", e)
            text += "\n🚫 بن شد." if act == "ban" else "\n👢 از گروه حذف شد."
    else:
        d["warns"][key] = n
    save()
    if d["opts"]["warnmsg"] or n >= d["max_warns"]:
        await context.bot.send_message(cid, text)


async def warn_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    target = resolve_target(msg, d, context.args)
    if not target:
        await msg.reply_text(NEED_TARGET)
        return
    if cmd_name(msg) == "unwarn":
        d["warns"].pop(str(target.id), None)
        save()
        await msg.reply_text("✅ اخطارهای کاربر پاک شد.")
        return
    await add_warn(context, chat.id, target, d)


async def filter_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    word = " ".join(context.args).strip().lower()
    if not word:
        await msg.reply_text("کلمه را بعد از دستور بنویسید. مثال: /filter کلمه")
        return
    if cmd_name(msg) == "filter":
        if word not in d["filters"]:
            d["filters"].append(word)
        d["locks"]["swear"] = True
        await msg.reply_text("✅ به فیلتر اضافه شد.")
    else:
        if word in d["filters"]:
            d["filters"].remove(word)
        await msg.reply_text("✅ از فیلتر حذف شد.")
    save()


async def reply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    raw = msg.text.split(None, 1)
    if cmd_name(msg) == "setreply":
        if len(raw) < 2 or "|" not in raw[1]:
            await msg.reply_text("مثال: /setreply کلمه | جواب")
            return
        key, val = [x.strip() for x in raw[1].split("|", 1)]
        if not key or not val:
            await msg.reply_text("مثال: /setreply کلمه | جواب")
            return
        d["autoreply"][key.lower()] = val
        save()
        await msg.reply_text("✅ پاسخ خودکار ثبت شد.")
    else:
        key = raw[1].strip().lower() if len(raw) > 1 else ""
        if key in d["autoreply"]:
            del d["autoreply"][key]
            save()
            await msg.reply_text("✅ پاسخ خودکار حذف شد.")
        else:
            await msg.reply_text("چنین کلمه‌ای ثبت نشده است.")


async def welcome_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    raw = msg.text.split(None, 1)
    if len(raw) < 2:
        await msg.reply_text("مثال: /setwelcome سلام {name} به {group} خوش آمدی")
        return
    d["welcome_text"] = raw[1].strip()
    save()
    await msg.reply_text("✅ متن خوش‌آمدگویی ثبت شد.")


async def clean_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    top = msg.message_id
    if msg.reply_to_message:
        ids = list(range(msg.reply_to_message.message_id, top + 1))
    elif context.args and context.args[0].isdigit():
        n = min(int(context.args[0]), 200)
        ids = list(range(top - n, top + 1))
    else:
        await msg.reply_text("مثال: /clean 50 یا روی یک پیام ریپلای کنید و /clean بفرستید.")
        return
    ids = [i for i in ids[-201:] if i > 0]
    deleted = 0
    for mid in ids:
        try:
            await context.bot.delete_message(chat.id, mid)
            deleted += 1
        except Exception:
            pass
    d["stats"]["deleted"] += deleted
    save()
    await context.bot.send_message(chat.id, f"🧹 {deleted} پیام پاک شد.")


async def setjoin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    arg = context.args[0] if context.args else ""
    if arg == "off":
        d["forcejoin_on"] = False
        save()
        await msg.reply_text("✅ عضویت اجباری خاموش شد.")
    elif arg:
        d["forcejoin"] = arg if (arg.startswith("@") or arg.lstrip("-").isdigit()) else "@" + arg
        d["forcejoin_on"] = True
        save()
        await msg.reply_text(f"✅ عضویت اجباری در {d['forcejoin']} روشن شد. ربات باید ادمین آن کانال باشد.")
    else:
        await msg.reply_text("مثال: /setjoin @کانال یا /setjoin off")


ALLOW = {
    "allowfwd": ("fwd", True), "delfwd": ("fwd", False),
    "allowuser": ("uname", True), "deluser": ("uname", False),
}


async def allow_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    key, add = ALLOW[cmd_name(msg)]
    val = " ".join(context.args).strip().lower().lstrip("@")
    if not val:
        await msg.reply_text("مثال: /allowuser @نام")
        return
    lst = d[key]
    if add and val not in lst:
        lst.append(val)
    if not add and val in lst:
        lst.remove(val)
    save()
    await msg.reply_text("✅ انجام شد.")


async def sched_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ctx = await admin_ctx(update, context)
    if not ctx:
        return
    chat, user, msg, d = ctx
    raw = msg.text.split(None, 1)
    if cmd_name(msg) == "unschedule":
        if len(raw) > 1 and raw[1].strip().isdigit() and 1 <= int(raw[1]) <= len(d["sched"]):
            d["sched"].pop(int(raw[1]) - 1)
            save()
            await msg.reply_text("✅ حذف شد.")
        else:
            await msg.reply_text("مثال: /unschedule 1")
        return
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*\|\s*(.+)$", raw[1], re.S) if len(raw) > 1 else None
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        await msg.reply_text("مثال: /schedule 14:30 | متن پیام")
        return
    d["sched"].append({"time": f"{int(m.group(1)):02d}:{m.group(2)}", "text": m.group(3).strip(), "last": ""})
    save()
    await msg.reply_text("✅ پست زمان‌بندی‌شده ثبت شد (هر روز در این ساعت ارسال می‌شود).")


async def report_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if msg is None or user is None or chat.type not in GROUP_TYPES:
        return
    d = chat_db(chat.id)
    remember(d, user)
    target = resolve_target(msg, d, context.args)
    who = label(d, target.id) if target else "نامشخص"
    mods = " ، ".join(label(d, u) for u in d["owners"] + d["admins"]) or "مدیران"
    await context.bot.send_message(
        chat.id, f"🚨 گزارش از {label(d, user.id)} علیه {who}\nمدیران: {mods}"
    )


async def info_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if msg is None or user is None or chat.type not in GROUP_TYPES:
        return
    d = chat_db(chat.id)
    cmd = cmd_name(msg)
    if cmd == "id":
        await msg.reply_text(f"🆔 {user.id}")
    elif cmd == "time":
        now = datetime.now(timezone(timedelta(minutes=d["tz"])))
        await msg.reply_text("🕒 " + now.strftime("%H:%M  %Y-%m-%d"))
    else:
        remember(d, user)
        role = "مدیر" if await is_admin(context, chat.id, user.id) else "عضو"
        await msg.reply_text(
            f"👤 {label(d, user.id)}\n🆔 {user.id}\nنقش : {role}\n"
            f"اخطار : {d['warns'].get(str(user.id), 0)}/{d['max_warns']}\n"
            f"اد کرده : {d['adds'].get(str(user.id), 0)}"
        )


#END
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


async def remind(context, cid, uid, text):
    key = (cid, uid)
    if time.time() - REMIND.get(key, 0) > 60:
        REMIND[key] = time.time()
        try:
            m = await context.bot.send_message(cid, text)
            spawn(delayed_delete_id(context, cid, m.message_id, 15))
        except Exception as e:
            logging.warning("remind failed: %s", e)


async def is_joined(context, d, uid):
    ch = d["forcejoin"]
    hit = JOIN_CACHE.get((ch, uid))
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    ok = True
    try:
        target = int(ch) if ch.lstrip("-").isdigit() else ch
        m = await context.bot.get_chat_member(target, uid)
        ok = str(getattr(m.status, "value", m.status)).lower() not in ("left", "kicked")
    except Exception as e:
        logging.warning("join check failed: %s", e)
    JOIN_CACHE[(ch, uid)] = (time.time(), ok)
    return ok


def autolock_active(d):
    p = AUTOLOCKS[d["autolock"]] if d["autolock"] < len(AUTOLOCKS) else None
    if not p:
        return False
    h = datetime.now(timezone(timedelta(minutes=d["tz"]))).hour
    lo, hi = p
    return (lo <= h < hi) if lo < hi else (h >= lo or h < hi)


def fwd_source(msg):
    fo = getattr(msg, "forward_origin", None)
    ch = getattr(fo, "chat", None) or getattr(msg, "forward_from_chat", None)
    if ch is not None:
        return (ch.username or str(ch.id)).lower()
    u = getattr(fo, "sender_user", None) or getattr(msg, "forward_from", None)
    if u is not None:
        return (u.username or str(u.id)).lower()
    return None


async def verify_timeout(context, cid, u, mid):
    await asyncio.sleep(120)
    if (cid, u.id) in PENDING:
        PENDING.discard((cid, u.id))
        try:
            await context.bot.ban_chat_member(cid, u.id)
            await context.bot.unban_chat_member(cid, u.id, only_if_banned=True)
        except Exception as e:
            logging.warning("verify kick failed: %s", e)
        try:
            await context.bot.delete_message(cid, mid)
        except Exception:
            pass


async def welcome_user(context, cid, u, d, title=""):
    key = (cid, u.id)
    now = time.time()
    if now - WELCOMED.get(key, 0) < 60:
        return
    WELCOMED[key] = now
    d["stats"]["joined"] += 1
    remember(d, u)
    try:
        if d["verify"]:
            PENDING.add(key)
            kb = Markup([[b("✅ من ربات نیستم", f"v:ok:{cid}:{u.id}")]])
            m = await context.bot.send_message(
                cid,
                f"{mention(u)} برای تایید هویت دکمه‌ی زیر را بزنید (۲ دقیقه فرصت دارید).",
                reply_markup=kb,
            )
            spawn(verify_timeout(context, cid, u, m.message_id))
        if d["welcome"]:
            text = d["welcome_text"].replace("{name}", mention(u))
            text = text.replace("{group}", title or "")
            await context.bot.send_message(cid, text)
    except Exception as e:
        logging.warning("welcome failed: %s", e)
    save()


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
    await context.bot.send_message(
        cid,
        "🔰 ربات با موفقیت در گروه نصب شد\n\n"
        f"➕ مالک گروه:\n{owners}\n\n"
        f"➕ ادمین های گروه:\n{admins}\n\n"
        "🛠 بطور پیشفرض قفل های زیر در گروه شما فعال شد :\n\n"
        "✅ قفل لینک فعال\n✅ قفل فایل فعال\n✅ قفل سرویس کوارک فعال\n"
        "✅ قفل ورود ربات فعال\n✅ قفل اد کننده ربات فعال\n"
        "✅ قفل دستورات عمومی فعال\n✅ خوش آمدگویی فعال\n\n"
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
        if adder and adder.id != u.id and not u.is_bot:
            remember(d, adder)
            k = str(adder.id)
            d["adds"][k] = d["adds"].get(k, 0) + 1
        if not u.is_bot:
            await welcome_user(context, cid, u, d, title)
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
        await welcome_user(context, cm.chat.id, u, d, cm.chat.title)


async def treason_check(context, msg, cid, d):
    if not d["treason"] or not msg.left_chat_member or not msg.from_user:
        return
    actor = msg.from_user.id
    if actor == msg.left_chat_member.id or actor not in d["admins"] or actor in d["owners"]:
        return
    now = time.time()
    hist = [t for t in TREASON.get((cid, actor), []) if now - t < 60] + [now]
    TREASON[(cid, actor)] = hist
    if len(hist) >= 3:
        d["admins"].remove(actor)
        TREASON[(cid, actor)] = []
        save()
        await context.bot.send_message(
            cid, f"🔰 ضد خیانت: {label(d, actor)} به‌دلیل حذف پی‌درپی اعضا از مدیران ربات حذف شد."
        )


LINK_RE = re.compile(r"(https?://|www\.|t\.me/|\b[\w-]+\.(?:com|ir|org|net|me|io|info|xyz)\b)", re.I)
USER_RE = re.compile(r"@(\w{3,})")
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
    edited = update.edited_message is not None

    async def kill():
        d["stats"]["deleted"] += 1
        try:
            await msg.delete()
        except Exception as e:
            logging.warning("delete failed: %s", e)

    service = bool(msg.new_chat_members or msg.left_chat_member or msg.pinned_message
                   or msg.new_chat_title or msg.new_chat_photo or msg.delete_chat_photo)
    if service:
        await treason_check(context, msg, chat.id, d)
        if L["service"]:
            await kill()
        return

    new_user = str(user.id) not in d["names"]
    MSG_AUTHORS[(chat.id, msg.message_id)] = (user.id, user.full_name, user.username)
    if len(MSG_AUTHORS) > 5000:
        for _ in range(500):
            MSG_AUTHORS.pop(next(iter(MSG_AUTHORS)))
    if remember(d, user):
        save()

    text = msg.text or msg.caption or ""
    if await is_admin(context, chat.id, user.id):
        if d["opts"]["delcmd"] and text.startswith("/"):
            await kill()
        return

    if new_user and d["welcome"] and not user.is_bot and not edited:
        await welcome_user(context, chat.id, user, d, chat.title)

    if user.id in d["special"] or user.id in d["exempt"]:
        return

    if (chat.id, user.id) in PENDING or user.id in d["muted"] or user.id in d["banned"]:
        await kill()
        return

    if d["feat"]["chat"] or autolock_active(d):
        await kill()
        return

    if d["forcejoin_on"] and d["forcejoin"] and not await is_joined(context, d, user.id):
        await kill()
        await remind(context, chat.id, user.id,
                     f"{mention(user)} برای ارسال پیام باید عضو {d['forcejoin']} شوید.")
        return

    need = d["forceadd"]
    if need and d["adds"].get(str(user.id), 0) < need:
        await kill()
        await remind(context, chat.id, user.id,
                     f"{mention(user)} برای چت باید {need} نفر به گروه اضافه کنید. اد شده: {d['adds'].get(str(user.id), 0)}")
        return

    if d["flood"] and not edited:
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

    low = text.lower()
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    types = {str(getattr(e.type, "value", e.type)) for e in ents}
    names = [x.lower() for x in USER_RE.findall(text)]
    forwarded = getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None)
    has_media = bool(msg.photo or msg.video or msg.video_note or msg.animation
                     or msg.voice or msg.audio or msg.document or msg.sticker)

    promo = bool(LINK_RE.search(text) or "url" in types or "text_link" in types
                 or names or forwarded or msg.contact or msg.reply_markup)
    if d["tabchi"] and new_user and promo:
        await kill()
        if user.id not in d["banned"]:
            d["banned"].append(user.id)
        d["stats"]["banned"] += 1
        save()
        try:
            await context.bot.ban_chat_member(chat.id, user.id)
        except Exception as e:
            logging.warning("tabchi ban failed: %s", e)
        await context.bot.send_message(chat.id, f"🚫 {mention(user)} به‌عنوان تبچی شناسایی و بن شد.")
        return

    if d["temp"] and has_media:
        spawn(delayed_delete(msg, d["temp"]))

    checks = [
        L["link"] and (LINK_RE.search(text) or "url" in types),
        L["hyperlink"] and "text_link" in types,
        L["username"] and any(n not in d["uname"] for n in names),
        L["hashtag"] and TAG_RE.search(text),
        L["text"] and msg.text and not msg.text.startswith("/"),
        L["emoji"] and EMOJI_RE.search(text),
        L["swear"] and any(w in low for w in d["filters"]),
        L["forward"] and forwarded and fwd_source(msg) not in d["fwd"],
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
        d["limit"] and len(text) > d["limit"],
        d["feat"]["media"] and has_media,
    ]
    if any(checks):
        await kill()
        if d["strict"]:
            await add_warn(context, chat.id, user, d, "رعایت نکردن قفل‌ها")


async def auto_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, chat = update.effective_message, update.effective_chat
    if msg is None or chat is None or chat.type not in GROUP_TYPES or not msg.text:
        return
    d = chat_db(chat.id)
    answer = d["autoreply"].get(msg.text.strip().lower())
    if answer:
        await msg.reply_text(answer)


async def debug_updates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = update.effective_message
    if m is None or not m.text:
        logging.info("UPDATE: %s", str(update.to_dict())[:500])


async def scheduler(app):
    while True:
        await asyncio.sleep(20)
        try:
            for cid, d in list(DB.items()):
                if not d.get("sched"):
                    continue
                now = datetime.now(timezone(timedelta(minutes=d.get("tz", 210))))
                hm, day = now.strftime("%H:%M"), now.strftime("%Y-%m-%d")
                for item in d["sched"]:
                    if item["time"] == hm and item.get("last") != day:
                        item["last"] = day
                        save()
                        await app.bot.send_message(int(cid), item["text"])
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
    app.add_handler(TypeHandler(Update, debug_updates), group=-1)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("panel", panel))
    app.add_handler(CommandHandler(list(CMDS), list_cmd))
    app.add_handler(CommandHandler(["warn", "unwarn"], warn_cmd))
    app.add_handler(CommandHandler(["filter", "unfilter"], filter_cmd))
    app.add_handler(CommandHandler(["setreply", "delreply"], reply_cmd))
    app.add_handler(CommandHandler("setwelcome", welcome_cmd))
    app.add_handler(CommandHandler("clean", clean_cmd))
    app.add_handler(CommandHandler("setjoin", setjoin_cmd))
    app.add_handler(CommandHandler(list(ALLOW), allow_cmd))
    app.add_handler(CommandHandler(["schedule", "unschedule"], sched_cmd))
    app.add_handler(CommandHandler("report", report_cmd))
    app.add_handler(CommandHandler(["me", "id", "time"], info_cmd))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(r"^\s*پنل\s*$"), panel))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(r"^\s*راهنما\s*$"), help_text))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_members))
    app.add_handler(CallbackQueryHandler(on_verify, pattern=r"^v:"))
    app.add_handler(CallbackQueryHandler(on_button, pattern=r"^[ptlafoh]:"))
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
