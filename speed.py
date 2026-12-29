import asyncio
import atexit
import json
import logging
import os
import sys
import time
import idsubfix
import idfinder
import finder
import restore
import batch1
import main as m
from main import *
from telegram.ext import Application

logging.getLogger().setLevel(logging.WARNING)
DATA_FILE = m.DATA_FILE
FLAG = {"dirty": False, "ms": 0.0, "kb": 0}
API_SEM = asyncio.Semaphore(4)
COLLECT = {"t": 0.0, "v": None}

_old_save = m.save
_old_api_status = m.api_status
_old_collect = finder.collect
_old_send_backup = batch1.send_db_backup
_old_snapshot = restore.snapshot_current
_old_post_init = m.post_init
_old_handle_pv = m.handle_pv
_orig_polling = Application.run_polling


def _dump():
    t0 = time.perf_counter()
    text = json.dumps(DB, ensure_ascii=False, separators=(",", ":"))
    FLAG["ms"] = (time.perf_counter() - t0) * 1000
    FLAG["kb"] = len(text) // 1024
    return text


def _atomic(text):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, DATA_FILE)


def save():
    FLAG["dirty"] = True


def flush_sync():
    if FLAG["dirty"]:
        FLAG["dirty"] = False
        _atomic(_dump())


atexit.register(flush_sync)


async def flusher(app):
    while True:
        await asyncio.sleep(2)
        if FLAG["dirty"]:
            FLAG["dirty"] = False
            try:
                text = _dump()
                await asyncio.to_thread(_atomic, text)
            except Exception as e:
                FLAG["dirty"] = True
                logging.warning("save failed: %s", e)


async def trimmer(app):
    while True:
        await asyncio.sleep(3600)
        try:
            for gid in groups():
                authors = DB[gid].get("authors", {})
                if len(authors) > 1500:
                    for k in list(authors)[:-1000]:
                        authors.pop(k, None)
            save()
        except Exception as e:
            logging.warning("trim failed: %s", e)


async def api_status(context, cid, uid):
    cache = m._cache
    hit = cache.get((cid, uid))
    if hit and time.time() - hit[0] < (180 if hit[1] else 60):
        return hit[1]
    st = ""
    try:
        async with API_SEM:
            mem = await asyncio.wait_for(context.bot.get_chat_member(cid, uid), 6)
        st = str(getattr(mem.status, "value", mem.status)).lower()
    except Exception:
        pass
    cache[(cid, uid)] = (time.time(), st)
    if len(cache) > 20000:
        for k in list(cache)[:5000]:
            cache.pop(k, None)
    return st


def harvest(update):
    try:
        chat = update.effective_chat
        if chat is not None and chat.type in GROUP_TYPES and G.get("restrict") and str(chat.id) not in G.get("allow", []):
            return
        msg = update.effective_message
        users = []
        if update.effective_user is not None:
            users.append(update.effective_user)
        if msg is not None:
            r = msg.reply_to_message
            if r is not None and r.from_user is not None:
                users.append(r.from_user)
            users.extend(msg.new_chat_members or ())
            if msg.left_chat_member is not None:
                users.append(msg.left_chat_member)
            fo = getattr(msg, "forward_origin", None)
            if getattr(fo, "sender_user", None) is not None:
                users.append(fo.sender_user)
            if getattr(msg, "forward_from", None) is not None:
                users.append(msg.forward_from)
            ct = getattr(msg, "contact", None)
            if ct is not None and ct.user_id:
                idfinder.put_person(ct.user_id, " ".join(x for x in (ct.first_name, ct.last_name) if x), None)
        for u in users:
            if not u.is_bot:
                idfinder.put_person(u.id, u.full_name, u.username)
    except Exception as e:
        logging.warning("harvest failed: %s", e)


def collect():
    if COLLECT["v"] is not None and time.time() - COLLECT["t"] < 20:
        return COLLECT["v"]
    COLLECT["v"], COLLECT["t"] = _old_collect(), time.time()
    return COLLECT["v"]


async def debug_updates(update, context):
    return


async def send_db_backup(bot, note="🌙 بک‌آپ خودکار"):
    flush_sync()
    return await _old_send_backup(bot, note)


def snapshot_current():
    flush_sync()
    return _old_snapshot()


async def perf_text(context):
    t0 = time.perf_counter()
    _dump()
    api = "خطا"
    t1 = time.perf_counter()
    try:
        await asyncio.wait_for(context.bot.get_me(), 10)
        api = f"{(time.perf_counter() - t1) * 1000:.0f} میلی‌ثانیه"
    except Exception:
        pass
    queue = context.application.update_queue.qsize()
    return (
        "⚡ وضعیت سرعت ربات\n\n"
        f"حجم داده‌ها: {FLAG['kb']} KB\nزمان ساختن فایل ذخیره: {FLAG['ms']:.0f} میلی‌ثانیه\n"
        f"تاخیر API کوارک (getMe): {api}\n"
        f"به‌روزرسانی‌های در صف پردازش: {queue}\n"
        f"گروه‌ها: {len(groups())} | کش ادمین‌ها: {len(m._cache)} | کارهای پس‌زمینه: {len(TASKS)}\n\n"
        "راهنما: اگر «صف» زیاد (بالای ۵۰) باشد ربات عقب است؛ اگر «تاخیر API» بالای ۱۵۰۰ میلی‌ثانیه باشد کندی از سمت کوارک است؛ "
        "اگر «زمان ساختن فایل» بالای ۳۰۰ باشد حجم داده زیاد شده است."
    )


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and user.id == OWNER_ID and not context.user_data.get("await"):
        cmd, _ = m.parse_cmd(msg.text.strip())
        if cmd == "perf":
            await msg.reply_text(await perf_text(context))
            return
    await _old_handle_pv(update, context)


async def on_shutdown(app):
    flush_sync()


async def post_init(app):
    await _old_post_init(app)
    app.post_shutdown = on_shutdown
    spawn(flusher(app))
    spawn(trimmer(app))


def _fast_polling(self, *args, **kwargs):
    kwargs["poll_interval"] = 0.5
    kwargs["timeout"] = 20
    return _orig_polling(self, *args, **kwargs)


for _mod in list(sys.modules.values()):
    try:
        if getattr(_mod, "save", None) is _old_save:
            _mod.save = save
    except Exception:
        pass
Application.run_polling = _fast_polling
m.api_status = api_status
m.debug_updates = debug_updates
m.handle_pv = handle_pv
m.post_init = post_init
idfinder.harvest = harvest
finder.collect = collect
batch1.send_db_backup = send_db_backup
restore.snapshot_current = snapshot_current

if __name__ == "__main__":
    m.main()


#END
