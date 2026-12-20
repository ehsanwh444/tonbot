import secrets
import batch2
import batch1
import rename
import shop
import main as m
from main import *
from batch1 import esc, send_rich, show_pv2

_old_pv_state = m.pv_state
_old_on_owner = m.on_owner
_old_owner_new = batch2.owner_new


def make_gifts(text):
    t_ = text.translate(FA_DIGITS).split()
    if not t_ or not t_[0].isdigit():
        return None
    days = int(t_[0])
    people = int(t_[1]) if len(t_) > 1 and t_[1].isdigit() else 1
    if not 1 <= days <= 365 or not 1 <= people <= 100000:
        return None
    code = None
    if len(t_) > 2:
        custom = t_[2].upper()
        if not re.fullmatch(r"[A-Z0-9_\-]{3,20}", custom) or custom in G["codes"]:
            return None
        code = custom
    while code is None:
        cand = "GIFT-" + secrets.token_hex(3).upper()
        if cand not in G["codes"]:
            code = cand
    G["codes"][code] = {"type": "gift", "days": days, "max": people, "used": [], "exp": 0}
    save()
    return [code]


def codes_text():
    h, p = [], []
    for code, c in G["codes"].items():
        what = f"هدیه {c['days']} روز" if c["type"] == "gift" else f"تخفیف {c['percent']}٪"
        used = len(c["used"])
        cap = f"{used}/{c['max']} (مانده: {c['max'] - used})" if c.get("max") else f"{used}/∞"
        exp = f" | تا {shop.fmt_ts(c['exp'])}" if c.get("exp") else ""
        h.append(f"<code>{esc(code)}</code> — {what} — استفاده: {cap}{exp}")
        p.append(f"{code} — {what} — استفاده: {cap}{exp}")
    head = "🎟 کدهای هدیه و تخفیف\n\n"
    tail = "\n\n👁 دیدن استفاده‌کننده‌ها | 🗑 حذف کد"
    return batch2.rich(head + ("\n".join(h) or "کدی وجود ندارد.") + tail, head + ("\n".join(p) or "کدی وجود ندارد.") + tail)


def codes_page():
    rows = [[b(f"👁 {c}", f"o:cv:{c}"), b("🗑", f"o:cx:{c}")] for c in list(G["codes"])[:20]]
    rows.append([b("➕ کد هدیه", "o:cg"), b("➕ کد تخفیف", "o:cd")])
    rows.append([b("◄ بازگشت", "o:sa")])
    return codes_text(), Markup(rows)


def code_detail(code):
    c = G["codes"].get(code)
    if not c:
        return None
    h, p = [], []
    for i, uid in enumerate(c["used"], 1):
        info = G.get("people", {}).get(str(uid), {})
        handle = f"@{info['username']}" if info.get("username") else "ندارد"
        name = info.get("name") or "—"
        h.append(f"{i}. {esc(handle)} — <code>{uid}</code> — {esc(name)}")
        p.append(f"{i}. {handle} — {uid} — {name}")
    what = f"هدیه {c['days']} روز" if c["type"] == "gift" else f"تخفیف {c['percent']}٪"
    cap = f"{len(c['used'])}/{c['max']}" if c.get("max") else f"{len(c['used'])}/∞"
    head = f"🎟 {code}\n{what} | استفاده: {cap}\n\nاستفاده‌کننده‌ها:\n"
    body_h = "\n".join(h) or "هنوز کسی استفاده نکرده."
    body_p = "\n".join(p) or "هنوز کسی استفاده نکرده."
    return batch2.rich(head.replace(code, f"<code>{esc(code)}</code>", 1) + body_h, head + body_p)


async def gift_created(context, chat_id, code):
    c = G["codes"][code]
    h = (
        f"🎁 کد هدیه ساخته شد\n\nکد: <code>{esc(code)}</code>\nمدت: {c['days']} روز\n"
        f"ظرفیت: {c['max']} نفر (هر نفر یک بار)"
    )
    p = f"🎁 کد هدیه ساخته شد\n\nکد: {code}\nمدت: {c['days']} روز\nظرفیت: {c['max']} نفر (هر نفر یک بار)"
    await send_rich(context.bot, chat_id, h, p)


async def notify_gift(context, user, code, info):
    rename.remember_person(user)
    p_ = G.get("people", {}).get(str(user.id), {})
    handle = f"@{p_['username']}" if p_.get("username") else "ندارد"
    name = p_.get("name") or user.full_name or "—"
    used, cap = len(info["used"]), info.get("max") or 0
    remain = str(cap - used) if cap else "∞"
    h = (
        f"🎟 کد هدیه استفاده شد\n\nآیدی: {esc(handle)}\nآیدی عددی: <code>{user.id}</code>\nنام: {esc(name)}\n"
        f"کد: <code>{esc(code)}</code>\nمدت: {info['days']} روز\nظرفیت: {used}/{cap or '∞'} (مانده: {remain})"
    )
    p = (
        f"🎟 کد هدیه استفاده شد\n\nآیدی: {handle}\nآیدی عددی: {user.id}\nنام: {name}\n"
        f"کد: {code}\nمدت: {info['days']} روز\nظرفیت: {used}/{cap or '∞'} (مانده: {remain})"
    )
    if cap and used >= cap:
        h += "\n\n✅ ظرفیت این کد تکمیل شد."
        p += "\n\n✅ ظرفیت این کد تکمیل شد."
    await send_rich(context.bot, OWNER_ID, h, p)


GIFT_HELP = "مثال: 30 5  (یک کد؛ ۵ نفر، هر کدام ۳۰ روز)\nاسم دلخواه: 30 5 EID"


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    ud = context.user_data
    st = ud.get("await")
    if user.id == OWNER_ID and st and st.get("step") == "gift_new" and msg is not None and msg.text:
        text = msg.text.strip()
        back = Markup([[b("◄ فروش پیشرفته", "o:sa")]])
        if text.lower() in ("/cancel", "لغو"):
            ud.pop("await", None)
            await msg.reply_text("لغو شد.", reply_markup=back)
            return True
        codes = make_gifts(text)
        if not codes:
            await msg.reply_text(GIFT_HELP)
            return True
        ud.pop("await", None)
        await gift_created(context, msg.chat_id, codes[0])
        return True
    pre = None
    if st and st.get("step") == "code_in" and msg is not None and msg.text:
        text = msg.text.strip()
        if not text.startswith("/") and text.lower() not in ("/cancel", "لغو"):
            code = text.upper()
            info = G["codes"].get(code)
            if info and info["type"] == "gift":
                if user.id in info["used"]:
                    ud.pop("await", None)
                    await msg.reply_text("ℹ️ شما قبلاً از این کد استفاده کرده‌اید.")
                    return True
                if info.get("max") and len(info["used"]) >= info["max"]:
                    ud.pop("await", None)
                    await msg.reply_text("⛔ ظرفیت این کد تکمیل شده است.")
                    return True
                pre = (code, info)
    res = await _old_pv_state(update, context)
    if pre and user.id in pre[1]["used"]:
        await notify_gift(context, user, pre[0], pre[1])
    return res


async def owner_new(update, context, cmd, rest, args):
    if cmd == "newgift":
        codes = make_gifts(rest)
        if not codes:
            await update.effective_message.reply_text("مثال: /newgift 30 5\n" + GIFT_HELP)
            return
        await gift_created(context, update.effective_message.chat_id, codes[0])
    else:
        await _old_owner_new(update, context, cmd, rest, args)


async def on_owner(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if q.from_user.id != OWNER_ID or act not in ("cl", "cx", "cv", "cg"):
        return await _old_on_owner(update, context)
    await safe_answer(q)
    if act == "cg":
        context.user_data["await"] = {"step": "gift_new"}
        await context.bot.send_message(
            q.message.chat_id,
            "🎁 مدت (روز) و تعداد نفرات را بفرستید؛ مثال:\n30 5\n"
            "(یک کد که ۵ نفر می‌توانند بزنند و هر کدام ۳۰ روز اشتراک می‌گیرند)\n"
            "اسم دلخواه کد (اختیاری): 30 5 EID\n(برای لغو: /cancel)",
        )
    elif act == "cv":
        det = code_detail(parts[2])
        if det is None:
            det = "این کد وجود ندارد."
        await show_pv2(q, context, det, Markup([[b("🗑 حذف کد", f"o:cx:{parts[2]}")], [b("◄ بازگشت", "o:cl")]]))
    else:
        if act == "cx":
            G["codes"].pop(parts[2], None)
            save()
        text, kb = codes_page()
        await show_pv2(q, context, text, kb)


batch2.make_gifts = make_gifts
batch2.codes_text = codes_text
batch2.owner_new = owner_new
m.pv_state = pv_state
m.on_owner = on_owner

if __name__ == "__main__":
    m.main()


#END
