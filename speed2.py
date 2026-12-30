import asyncio
import sys
import httpx
import speed
import idfinder
import fixes
import main as m
from main import *

G.setdefault("fast_admin", False)

_old_welcome = m.welcome_user
_old_punish = m.punish
_old_answer = m.safe_answer
_old_sync = fixes.sync_admins
_old_handle_pv = m.handle_pv


async def _safe(coro):
    try:
        await coro
    except Exception as e:
        logging.warning("background task failed: %s", e)


def bg(coro):
    spawn(_safe(coro))


def swap(name, old, new):
    for mod in list(sys.modules.values()):
        try:
            if getattr(mod, name, None) is old:
                setattr(mod, name, new)
        except Exception:
            pass


async def welcome_user(context, cid, u, d, title=""):
    bg(_old_welcome(context, cid, u, d, title))


async def punish(context, cid, user, d, mode, reason):
    bg(_old_punish(context, cid, user, d, mode, reason))


async def safe_answer(q, text=None, alert=False):
    bg(_old_answer(q, text, alert))


async def sync_admins(bot, cid):
    res = await _old_sync(bot, cid)
    if res:
        chat_db(cid)["synced_ts"] = time.time()
    return res


async def api_status(context, cid, uid):
    if G.get("fast_admin"):
        d = DB.get(str(cid))
        if d and time.time() - d.get("synced_ts", 0) < 900:
            return "member"
    cache = m._cache
    hit = cache.get((cid, uid))
    if hit and time.time() - hit[0] < (600 if hit[1] else 120):
        return hit[1]
    st = ""
    try:
        async with speed.API_SEM:
            mem = await asyncio.wait_for(context.bot.get_chat_member(cid, uid), 8)
        st = str(getattr(mem.status, "value", mem.status)).lower()
    except Exception:
        pass
    cache[(cid, uid)] = (time.time(), st)
    if len(cache) > 20000:
        for k in list(cache)[:5000]:
            cache.pop(k, None)
    return st


async def measure(base):
    url = f"{base}/bot{TOKEN}/getMe"
    times, ok, code = [], False, 0
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for _ in range(4):
                t0 = time.perf_counter()
                r = await client.post(url)
                times.append((time.perf_counter() - t0) * 1000)
                code = r.status_code
                try:
                    ok = bool(r.json().get("ok"))
                except Exception:
                    ok = False
    except Exception:
        return None
    rest = times[1:] or times
    return {"avg": sum(rest) / len(rest), "min": min(times), "code": code, "ok": ok}


def line(name, res):
    if res is None:
        return f"{name}: ❌ اتصال برقرار نشد"
    return (f"{name}: میانگین {res['avg']:.0f} ms | کمترین {res['min']:.0f} ms | "
            f"HTTP {res['code']} | {'✅ ok' if res['ok'] else '⚠️ پاسخ معتبر نبود'}")


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and user.id == OWNER_ID and not context.user_data.get("await"):
        cmd, rest = m.parse_cmd(msg.text.strip())
        if cmd == "latency":
            await msg.reply_text("⏳ در حال اندازه‌گیری (حدود ۱۰ ثانیه)...")
            proxy = await measure(idfinder.PROXY)
            official = await measure(idfinder.OFFICIAL)
            text = "📡 تاخیر API\n\n" + line("واسط (k.zetser.ir)", proxy) + "\n" + line("رسمی (api.kuark.ir)", official)
            if proxy and official and official["ok"] and official["avg"] < proxy["avg"] * 0.7:
                text += (
                    "\n\n✅ آدرس رسمی به‌طور محسوس سریع‌تر است. برای استفاده، توی config.py بنویس:\n"
                    "API_BASE = \"https://api.kuark.ir/bot\"\nو ربات را Restart کن. اگر مشکلی پیش آمد خط را پاک کن."
                )
            else:
                text += "\n\nتفاوت محسوسی نیست؛ آدرس را عوض نکن."
            await msg.reply_text(text)
            return
        if cmd == "fastadmin":
            a0 = (rest.split() or [""])[0].lower()
            if a0 in ("on", "off"):
                G["fast_admin"] = a0 == "on"
                save()
            await msg.reply_text(
                f"حالت سریع ادمین: {'روشن' if G.get('fast_admin') else 'خاموش'}\n\n"
                "روشن‌کردن: اول داخل یک گروه /syncadmins بزن و ببین همه‌ی مدیران واقعی همگام شدند؛ بعد /fastadmin on\n"
                "اگر کوارک همه‌ی مدیران را نداد و روشن کنی، مدیرهای همگام‌نشده مثل عضو عادی دیده می‌شوند."
            )
            return
    await _old_handle_pv(update, context)


base = str(getattr(config, "API_BASE", "") or "").rstrip("/")
if base:
    m.BASE_URL = base if base.endswith("/bot") else base + "/bot"
    m.BASE_FILE_URL = m.BASE_URL[:-4] + "/file/bot"

swap("welcome_user", _old_welcome, welcome_user)
swap("punish", _old_punish, punish)
swap("safe_answer", _old_answer, safe_answer)
fixes.sync_admins = sync_admins
m.api_status = api_status
m.handle_pv = handle_pv

if __name__ == "__main__":
    m.main()


#END
