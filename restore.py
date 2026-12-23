import copy
import json
import os
import shutil
import sys
import modes
import batch1
import panel
import rename
import shop
import main as m
from main import *
from telegram.ext import CallbackQueryHandler as CQH

_old_post_init = m.post_init
_old_on_owner = m.on_owner
_old_pv_state = m.pv_state
_old_owner_kb = m.owner_kb


def numeric_keys(data):
    return [k for k in data if k.lstrip("-").isdigit()]


def valid_backup(data):
    if not isinstance(data, dict):
        return False
    if "_g" in data and not isinstance(data["_g"], dict):
        return False
    keys = numeric_keys(data)
    if "_g" not in data and not keys:
        return False
    return all(isinstance(data[k], dict) for k in keys)


def summarize(data):
    g = data.get("_g") if isinstance(data.get("_g"), dict) else {}
    now = time.time()
    subs = g.get("subs", {})
    active = sum(1 for s in subs.values() if isinstance(s, dict) and s.get("exp", 0) > now)
    pays = [p for p in g.get("payments", []) if isinstance(p, dict)]
    stars = sum(p.get("stars", 0) for p in pays)
    return (
        f"گروه‌ها: {len(numeric_keys(data))} | اشتراک: {len(subs)} (فعال: {active})\n"
        f"پرداخت‌ها: {len(pays)} ({stars} ⭐) | کدها: {len(g.get('codes', {}))} | کاربران: {len(g.get('users', []))}"
    )


def ensure_g():
    defaults = {
        "start_text": m.START_TEXT, "labels": {}, "hidden": [], "nid": 1, "off": False,
        "users": [], "gbans": [], "bgroups": [], "faq": batch1.DEFAULT_FAQ, "reminders": [],
        "support": {}, "scam": [], "copy_mode": "html", "last_backup": "", "last_backup_day": "",
        "codes": {}, "user_codes": {}, "pending_price": {}, "assistants": [], "ref_days": 3,
        "grace_days": 2, "festival": None, "plans": [{"days": d, "stars": s} for d, s in shop.PLANS],
        "trials": [], "subs": {}, "payments": [], "allow": [], "people": {}, "promo": True, "promo_text": "",
    }
    for k, v in defaults.items():
        G.setdefault(k, copy.deepcopy(v))
    G.setdefault("btns", {})
    G["btns"].setdefault("pv", [])
    G["btns"].setdefault("g", [])
    G.setdefault("refs", {})
    G["refs"].setdefault("by", {})
    G["refs"].setdefault("rewarded", [])


def apply_restore(data):
    data = copy.deepcopy(data)
    new_g = data.pop("_g", None) or {}
    keep_off = G.get("off", False)
    old_restrict = G.get("restrict")
    if "allow" not in new_g:
        new_g["allow"] = numeric_keys(data)
    if "restrict" not in new_g and old_restrict is not None:
        new_g["restrict"] = old_restrict
    DB.clear()
    DB.update(data)
    DB["_g"] = G
    G.clear()
    G.update(new_g)
    G["off"] = keep_off
    ensure_g()
    for k in numeric_keys(DB):
        chat_db(int(k))
    panel.apply_settings()
    try:
        rename.apply_name(G.get("bot_name") or m.BOT_NAME)
    except Exception as e:
        logging.warning("apply_name failed: %s", e)
    m._cache.clear()
    save()


def snapshot_current():
    try:
        save()
        shutil.copyfile(m.DATA_FILE, os.path.join(os.path.dirname(m.DATA_FILE), "data2.before-restore.json"))
    except Exception as e:
        logging.warning("snapshot failed: %s", e)


async def on_document(update, context):
    msg, user = update.effective_message, update.effective_user
    if user is None or user.id != OWNER_ID or msg is None or msg.document is None:
        return
    doc = msg.document
    ud = context.user_data
    armed = (ud.get("await") or {}).get("step") == "restore_full"
    if not armed and not (doc.file_name or "").lower().endswith(".json"):
        return
    if doc.file_size and doc.file_size > 30 * 1024 * 1024:
        await msg.reply_text("❌ حجم فایل زیاد است.")
        return
    try:
        f = await context.bot.get_file(doc.file_id)
        raw = bytes(await f.download_as_bytearray())
        data = json.loads(raw.decode("utf-8-sig"))
    except Exception as e:
        logging.warning("restore read failed: %s", e)
        await msg.reply_text(
            f"❌ فایل خوانده نشد: {str(e)[:150]}\n\nمطمئن شوید فایل بک‌آپ ربات (.json) است. "
            "اگر کوارک اجازه‌ی دانلود فایل را به ربات نمی‌دهد، همین پیام را برایم بفرستید."
        )
        return
    if not valid_backup(data):
        await msg.reply_text("❌ این فایل، بک‌آپ این ربات نیست.")
        return
    ud["restore_data"] = data
    ud.pop("await", None)
    await msg.reply_text(
        "📥 فایل بک‌آپ شناسایی شد\n\n"
        f"🗂 بک‌آپ:\n{summarize(data)}\n\n📍 فعلی:\n{summarize(DB)}\n\n"
        "با تأیید، همه‌ی داده‌های فعلی (اشتراک‌ها، گروه‌ها، تنظیمات، کدها، پرداخت‌ها) با بک‌آپ جایگزین می‌شوند. "
        "قبلش یک نسخه از داده‌های فعلی برایتان فرستاده می‌شود.\n\nادامه می‌دهید؟",
        reply_markup=Markup([[b("✅ جایگزینی کامل", "rf:yes")], [b("❌ لغو", "rf:no")]]),
    )


async def on_restore_cb(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID:
        await safe_answer(q, "این بخش مخصوص مالک ربات است.", True)
        return
    act = (q.data or "").split(":")[1]
    ud = context.user_data
    await safe_answer(q)
    home = Markup([[b("◄ پنل مالک", "o:main")]])
    if act == "no":
        ud.pop("restore_data", None)
        ud.pop("await", None)
        await show_pv(q, context, "لغو شد؛ داده‌ها دست نخورد.", home)
        return
    data = ud.pop("restore_data", None)
    if not data:
        await show_pv(q, context, "⌛ درخواست منقضی شد. فایل را دوباره بفرستید.", home)
        return
    await show_pv(q, context, "⏳ در حال بازگردانی...", None)
    await batch1.send_db_backup(context.bot, "🛟 نسخه‌ی قبل از بازگردانی")
    snapshot_current()
    prev = copy.deepcopy(dict(DB))
    try:
        apply_restore(data)
    except Exception as e:
        logging.exception("restore failed")
        try:
            apply_restore(prev)
        except Exception:
            logging.exception("rollback failed")
        await context.bot.send_message(
            q.message.chat_id, f"❌ بازگردانی ناموفق بود و داده‌های قبلی برگردانده شد.\n{str(e)[:150]}"
        )
        return
    await context.bot.send_message(
        q.message.chat_id,
        "✅ بازگردانی انجام شد\n\n" + summarize(DB)
        + "\n\nنسخه‌ی قبلی هم در فایل ارسال‌شده‌ی بالا و فایل data2.before-restore.json نگه داشته شده است.",
        reply_markup=home,
    )


def owner_kb():
    kb = _old_owner_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    idx = next((i for i, r in enumerate(rows) if any(x.callback_data == "o:backup" for x in r)), None)
    rows.insert(idx + 1 if idx is not None else 4, [b("♻️ بازگردانی بک‌آپ ربات", "o:rfb")])
    return Markup(rows)


async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID or (q.data or "") != "o:rfb":
        return await _old_on_owner(update, context)
    await safe_answer(q)
    context.user_data["await"] = {"step": "restore_full"}
    await context.bot.send_message(
        q.message.chat_id,
        "♻️ فایل بک‌آپ ربات (.json) را همین‌جا بفرستید.\n\n"
        "(همان فایلی که شبانه یا با دکمه‌ی «💾 بک‌آپ» برایتان آمده؛ برای لغو: /cancel)",
    )


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    st = context.user_data.get("await")
    if user.id == OWNER_ID and st and st.get("step") == "restore_full" and msg is not None and msg.text:
        if msg.text.strip().lower() in ("/cancel", "لغو"):
            context.user_data.pop("await", None)
            await msg.reply_text("لغو شد.")
        else:
            await msg.reply_text("فایل بک‌آپ (.json) را به‌صورت فایل بفرستید. (برای لغو: /cancel)")
        return True
    return await _old_pv_state(update, context)


async def post_init(app):
    await _old_post_init(app)
    app.add_handler(MessageHandler(filters.Document.ALL & filters.ChatType.PRIVATE, on_document))
    app.add_handler(CQH(on_restore_cb, pattern=r"^rf:"))


for _mod in list(sys.modules.values()):
    try:
        if callable(getattr(_mod, "owner_kb", None)) and getattr(_mod, "owner_kb") is not owner_kb:
            _mod.owner_kb = owner_kb
    except Exception:
        pass
m.post_init = post_init
m.on_owner = on_owner
m.pv_state = pv_state

if __name__ == "__main__":
    m.main()


#END
