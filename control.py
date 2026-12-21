import asyncio
import io
import os
import sys
import giftfix
import finder
import batch1
import batch2
import fixes
import owner2
import btnfix
import panel
import shop
import main as m
from main import *
from batch1 import esc
from telegram import LabeledPrice, WebAppInfo

G.setdefault("promo", True)
G.setdefault("promo_text", "")

_old_show = m.show
_old_close = m.close_panel
_old_welcome = m.welcome_user
_old_gm_page = fixes.gm_page
_old_owner_kb = m.owner_kb
_old_on_owner = m.on_owner
_old_pv_state = m.pv_state
_old_handle_pv = m.handle_pv


async def show(query, context, cid, text, markup):
    pm = None
    if text.startswith(batch1.HTML_MARK):
        text, pm = text[len(batch1.HTML_MARK):], "HTML"
    msg = query.message
    target = msg.chat_id if msg is not None else cid
    if msg is not None:
        try:
            await context.bot.edit_message_text(
                text, chat_id=target, message_id=msg.message_id, reply_markup=markup, parse_mode=pm
            )
            return
        except Exception as e:
            logging.warning("edit failed: %s", e)
        try:
            await msg.delete()
        except Exception:
            pass
    await context.bot.send_message(target, text, reply_markup=markup, parse_mode=pm)


async def close_panel(q, context, cid, d):
    text = t(d, CLOSED_TEXT)
    msg = q.message
    target = msg.chat_id if msg is not None else cid
    if msg is not None:
        try:
            await context.bot.edit_message_text(text, chat_id=target, message_id=msg.message_id)
            return
        except Exception as e:
            logging.warning("close edit failed: %s", e)
        try:
            await context.bot.edit_message_reply_markup(chat_id=target, message_id=msg.message_id, reply_markup=None)
        except Exception:
            pass
    await context.bot.send_message(target, text)


def is_free_group(cid):
    gid = str(cid)
    for uid, s in G["subs"].items():
        if gid in s["groups"]:
            return not any(p.get("uid") == int(uid) and p.get("stars") for p in G["payments"])
    return False


def promo_line():
    return G.get("promo_text") or f"🛡 مدیریت این گروه با {m.BOT_NAME}\n{shop.BOT_LINK}"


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
            if G.get("promo", True) and is_free_group(cid):
                text += "\n\n" + promo_line()
            await context.bot.send_message(cid, text)
        if d["cap_on"]:
            await m.start_captcha(context, cid, u, d)
    except Exception as e:
        logging.warning("welcome failed: %s", e)


def gm_page(gid):
    text, kb = _old_gm_page(gid)
    rows = [list(r) for r in kb.inline_keyboard]
    rows.insert(1, [b("🎛 پنل کامل این گروه (ویرایش از اینجا)", f"o:cp:{gid}")])
    return text, Markup(rows)


def owner_kb():
    kb = _old_owner_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    rows.insert(1, [b("🛠 مدیریت کاربر", "o:um"), b("🧪 خودآزمایی", "o:stst")])
    return Markup(rows)


async def run_selftest(context, chat_id):
    bot, out = context.bot, []

    def ok(s):
        out.append("✅ " + s)

    def bad(s):
        out.append("❌ " + s)

    try:
        me = await bot.get_me()
        ok(f"اتصال به کوارک (@{me.username})")
    except Exception as e:
        bad(f"اتصال به کوارک: {str(e)[:80]}")
    try:
        save()
        ok(f"ذخیره‌ی داده‌ها ({os.path.getsize(m.DATA_FILE) // 1024} KB)")
    except Exception as e:
        bad(f"ذخیره‌ی داده‌ها: {str(e)[:80]}")
    try:
        await bot.send_document(chat_id, io.BytesIO(b"selftest"), filename="selftest.txt")
        ok("ارسال فایل (بک‌آپ و خروجی مشتری‌ها)")
    except Exception as e:
        bad(f"ارسال فایل: {str(e)[:80]}")
    names = {type(h).__name__ for lst in context.application.handlers.values() for h in lst}
    if "PreCheckoutQueryHandler" in names:
        ok("دریافت پرداخت ثبت شده است")
    else:
        bad("دریافت پرداخت ثبت نشده است")
    try:
        await bot.send_invoice(
            chat_id, "تست فاکتور", "این فاکتور فقط برای تست است؛ نیازی به پرداخت نیست", "test:selftest",
            currency="XTR", prices=[LabeledPrice("تست", 1)],
        )
        ok("ارسال فاکتور استارز (برای تست کامل، یک‌بار با ۱ استار پرداخت کنید)")
    except Exception as e:
        bad(f"فاکتور استارز: {str(e)[:80]}")
    try:
        fake = 990000001
        shop.activate(fake, 1, 0, "selftest")
        good = shop.get_sub(fake) is not None
        G["subs"].pop(str(fake), None)
        G["payments"] = [p for p in G["payments"] if p.get("charge") != "selftest"]
        save()
        (ok if good else bad)("منطق فعال‌سازی اشتراک")
    except Exception as e:
        bad(f"منطق اشتراک: {str(e)[:80]}")
    good_groups = fail = 0
    for gid in list(G["allow"])[:10]:
        title = DB.get(gid, {}).get("title") or gid
        try:
            mem = await bot.get_chat_member(int(gid), bot.id)
            st = str(getattr(mem.status, "value", mem.status)).lower()
            if st in ADMIN_STATUSES:
                good_groups += 1
            else:
                out.append(f"⚠️ ربات در «{title}» ادمین نیست ({st})")
        except Exception:
            fail += 1
    if G["allow"]:
        (ok if not fail else bad)(f"دسترسی به گروه‌ها: {good_groups} ادمین، {fail} نامعلوم از {min(10, len(G['allow']))}")
    (ok if len(TASKS) >= 3 else bad)(f"کارهای پس‌زمینه (بک‌آپ، اشتراک، یادآوری): {len(TASKS)} فعال")
    await bot.send_message(
        chat_id, "🧪 نتیجه‌ی خودآزمایی\n\n" + "\n".join(out) + "\n\nپرداخت واقعی را فقط یک‌بار با ۱ استار تست کنید.",
    )


SWAPS = [("show", _old_show, show), ("close_panel", _old_close, close_panel),
         ("welcome_user", _old_welcome, welcome_user)]
for _mod in list(sys.modules.values()):
    for _name, _old, _new in SWAPS:
        try:
            if getattr(_mod, _name, None) is _old:
                setattr(_mod, _name, _new)
        except Exception:
            pass


#END
ACTS = [
    ("mute", "🔇 سکوت"), ("unmute", "🔊 حذف سکوت"), ("ban", "🚫 بن"), ("unban", "✅ حذف بن"),
    ("kick", "👢 اخراج"), ("warn", "⚠️ اخطار"), ("clearwarns", "🧹 پاک کردن اخطار"),
    ("exempt", "🛡 معاف"), ("unexempt", "↩️ حذف معاف"), ("special", "⭐ ویژه"), ("unspecial", "↩️ حذف ویژه"),
    ("admin", "👮 ادمین ربات"), ("unadmin", "↩️ حذف ادمین"), ("owner", "👑 مالک ربات"), ("unowner", "↩️ حذف مالک"),
    ("norole", "➖ حذف از همه‌ی مقام‌ها"), ("gban", "🌍 بن سراسری"), ("ungban", "🌍 حذف بن سراسری"),
]
ACT_NAMES = dict(ACTS)
ROLE_ACTS = {
    "owner": ("owners", True), "unowner": ("owners", False), "admin": ("admins", True),
    "unadmin": ("admins", False), "special": ("special", True), "unspecial": ("special", False),
    "exempt": ("exempt", True), "unexempt": ("exempt", False),
}
SHORT = {
    "ban": "ban", "unban": "unban", "kick": "kick", "mute": "mute", "unmute": "unmute", "warn": "warn",
    "unwarn": "clearwarns", "clearwarns": "clearwarns", "special": "special", "unspecial": "unspecial",
    "exempt": "exempt", "unexempt": "unexempt", "addadmin": "admin", "deladmin": "unadmin",
    "addowner": "owner", "delowner": "unowner",
}
UM_ACTS = {"um", "umu", "ums", "uma", "umd", "umc", "cp", "stst"}
EMPTY = {"name": "", "username": "", "groups": set()}


def user_info(uid, p, html):
    handle = f"@{p['username']}" if p.get("username") else "ندارد"
    name = p.get("name") or "—"
    if html:
        return f"آیدی: {esc(handle)}\nآیدی عددی: <code>{uid}</code>\nنام: {esc(name)}"
    return f"آیدی: {handle}\nآیدی عددی: {uid}\nنام: {name}"


async def send_kb(bot, chat_id, html_text, plain_text, kb):
    if batch1.use_html():
        try:
            return await bot.send_message(chat_id, html_text, parse_mode="HTML", reply_markup=kb)
        except Exception as e:
            logging.warning("html send failed: %s", e)
    return await bot.send_message(chat_id, plain_text, reply_markup=kb)


def scope_name(scope):
    if scope == "all":
        return "همه‌ی گروه‌های مجاز"
    return DB.get(scope, {}).get("title") or scope


def scope_kb():
    rows = [[b("🌍 همه‌ی گروه‌های مجاز", "o:ums:all")]]
    for gid in G["allow"][:12]:
        rows.append([b(f"🏠 {DB.get(gid, {}).get('title') or gid}", f"o:ums:{gid}")])
    rows.append([b("◄ بازگشت", "o:main")])
    return Markup(rows)


def um_kb():
    btns = [b(lab, "o:umd:ask" if k == "mute" else f"o:uma:{k}") for k, lab in ACTS]
    return Markup(grid(btns) + [[b("🔁 تغییر گروه هدف", "o:umu:again")], [b("◄ بازگشت", "o:main")]])


def um_text(um):
    p = {"name": um.get("name"), "username": um.get("username")}
    h = f"🛠 مدیریت کاربر\n\n{user_info(um['uid'], p, True)}\n\nگروه هدف: {esc(scope_name(um['scope']))}\n\nیک عملیات را انتخاب کنید:"
    pl = f"🛠 مدیریت کاربر\n\n{user_info(um['uid'], p, False)}\n\nگروه هدف: {scope_name(um['scope'])}\n\nیک عملیات را انتخاب کنید:"
    return batch2.rich(h, pl)


def lookup(text):
    q_ = text.translate(FA_DIGITS).strip().lstrip("@").lower()
    if q_.lstrip("-").isdigit():
        uid = int(q_)
        return [(uid, finder.collect().get(uid, dict(EMPTY)))]
    return finder.search(q_) if q_ else []


async def apply_action(context, gid, uid, action, secs, um):
    cid = int(gid)
    d = chat_db(cid)
    k = str(uid)
    if k not in d["names"] and um.get("name"):
        d["names"][k] = um["name"] + (f" (@{um['username']})" if um.get("username") else "")
    who = Who(uid, d["names"].get(k, k), um.get("username") or None)
    if action == "mute":
        d["muted"][k] = time.time() + secs if secs else 0
    elif action == "unmute":
        d["muted"].pop(k, None)
    elif action == "ban":
        await m.do_ban(context, cid, who, d)
    elif action == "unban":
        if uid in d["banned"]:
            d["banned"].remove(uid)
        try:
            await context.bot.unban_chat_member(cid, uid, only_if_banned=True)
        except Exception:
            pass
    elif action == "kick":
        await m.do_ban(context, cid, who, d, kick=True)
    elif action == "warn":
        await m.add_warn(context, cid, who, d, "اقدام مالک ربات")
    elif action == "clearwarns":
        d["warns"].pop(k, None)
    elif action in ROLE_ACTS:
        role, add = ROLE_ACTS[action]
        if add:
            d["roles"][role][k] = 0
        else:
            d["roles"][role].pop(k, None)
    elif action == "norole":
        for r in ROLES:
            d["roles"][r].pop(k, None)
    m._cache.pop((cid, uid), None)
    save()


async def run_action(context, action, secs=0):
    um = context.user_data["um"]
    uid = um["uid"]
    if action in ("gban", "ungban"):
        if action == "gban" and uid not in G["gbans"]:
            G["gbans"].append(uid)
        elif action == "ungban" and uid in G["gbans"]:
            G["gbans"].remove(uid)
        save()
        return f"✅ «{ACT_NAMES[action]}» انجام شد."
    gids = list(G["allow"]) if um["scope"] == "all" else [um["scope"]]
    ok = 0
    for gid in gids:
        try:
            await apply_action(context, gid, uid, action, secs, um)
            ok += 1
        except Exception as e:
            logging.warning("action failed: %s", e)
        if len(gids) > 1:
            await asyncio.sleep(0.2)
    return f"✅ «{ACT_NAMES.get(action, action)}» انجام شد ({ok} از {len(gids)} گروه)"


async def offer_scope(bot, chat_id, uid, p):
    await send_kb(
        bot, chat_id,
        f"🛠 مدیریت کاربر\n\n{user_info(uid, p, True)}\n\nعملیات روی کدام گروه انجام شود؟",
        f"🛠 مدیریت کاربر\n\n{user_info(uid, p, False)}\n\nعملیات روی کدام گروه انجام شود؟",
        scope_kb(),
    )


async def on_owner(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if q.from_user.id != OWNER_ID or act not in UM_ACTS:
        return await _old_on_owner(update, context)
    a = parts[2:]
    await safe_answer(q)
    ud, chat_id = context.user_data, q.message.chat_id
    um = ud.get("um")
    back = Markup([[b("◄ بازگشت", "o:main")]])
    if act == "cp":
        d = chat_db(int(a[0]))
        await context.bot.send_message(chat_id, f"🎛 پنل «{d['title'] or a[0]}»\n\n{PANEL_TEXT}", reply_markup=main_kb(d, int(a[0])))
    elif act == "stst":
        await context.bot.send_message(chat_id, "⏳ در حال بررسی...")
        await run_selftest(context, chat_id)
    elif act == "um":
        ud["await"] = {"step": "um_user"}
        await context.bot.send_message(chat_id, "🛠 آیدی عددی یا یوزرنیم کاربر را بفرستید.\nمثال: @renjr\n(برای لغو: /cancel)")
    elif act == "umu":
        if a and a[0] != "again":
            uid = int(a[0])
            p = finder.collect().get(uid, dict(EMPTY))
            ud["um"] = um = {"uid": uid, "name": p.get("name", ""), "username": p.get("username", "")}
        if um:
            await offer_scope(context.bot, chat_id, um["uid"], um)
    elif act == "ums":
        if not um:
            await context.bot.send_message(chat_id, "ابتدا کاربر را انتخاب کنید.", reply_markup=back)
            return
        um["scope"] = a[0]
        ud["scope"] = a[0]
        await show_pv2(q, context, um_text(um), um_kb())
    elif act in ("uma", "umc", "umd"):
        if not um or not um.get("scope"):
            await context.bot.send_message(chat_id, "ابتدا کاربر و گروه هدف را انتخاب کنید.", reply_markup=back)
            return
        rb = Markup([[b("◄ بازگشت به عملیات", f"o:ums:{um['scope']}")]])
        if act == "umd" and a[0] == "ask":
            rows = [
                [b("۱۰ دقیقه", "o:umd:10"), b("۱ ساعت", "o:umd:60"), b("۲۴ ساعت", "o:umd:1440")],
                [b("۷ روز", "o:umd:10080"), b("♾ همیشگی", "o:umd:0")],
                [b("✏️ مدت دلخواه", "o:umd:c")], [b("◄ بازگشت", f"o:ums:{um['scope']}")],
            ]
            await show_pv(q, context, "🔇 مدت سکوت را انتخاب کنید:", Markup(rows))
        elif act == "umd" and a[0] == "c":
            ud["await"] = {"step": "um_mute"}
            await context.bot.send_message(chat_id, "مدت سکوت را بفرستید؛ مثال: 45 (دقیقه)، 2 ساعت، 3 روز\n(برای لغو: /cancel)")
        elif act == "umd":
            await show_pv(q, context, await run_action(context, "mute", int(a[0]) * 60), rb)
        elif act == "uma" and um["scope"] == "all" and a[0] in ("ban", "kick", "gban"):
            await show_pv(
                q, context, f"⚠️ «{ACT_NAMES[a[0]]}» روی همه‌ی گروه‌ها اجرا شود؟",
                Markup([[b("✅ بله", f"o:umc:{a[0]}")], [b("❌ نه", f"o:ums:{um['scope']}")]]),
            )
        else:
            await show_pv(q, context, await run_action(context, a[0]), rb)


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    ud = context.user_data
    st = ud.get("await")
    if not (user.id == OWNER_ID and st and st.get("step") in ("um_user", "um_mute") and msg is not None and msg.text):
        return await _old_pv_state(update, context)
    text = msg.text.strip()
    if text.lower() in ("/cancel", "لغو"):
        ud.pop("await", None)
        await msg.reply_text("لغو شد.", reply_markup=Markup([[b("◄ بازگشت", "o:main")]]))
        return True
    if st["step"] == "um_user":
        results = lookup(text)
        if not results:
            await msg.reply_text("پیدا نشد. آیدی عددی را مستقیم بفرستید، یا بخواهید او در یکی از گروه‌ها پیام بدهد.")
            return True
        ud.pop("await", None)
        if len(results) == 1:
            uid, p = results[0]
            ud["um"] = {"uid": uid, "name": p.get("name", ""), "username": p.get("username", "")}
            await offer_scope(context.bot, msg.chat_id, uid, p)
        else:
            rows = [[b(f"{(p.get('name') or '—')} — {('@' + p['username']) if p.get('username') else uid}", f"o:umu:{uid}")] for uid, p in results]
            await msg.reply_text("چند نتیجه پیدا شد؛ یکی را انتخاب کنید:", reply_markup=Markup(rows))
        return True
    um = ud.get("um")
    ud.pop("await", None)
    dur, _ = batch2.parse_mute_args(text.split())
    if not um or not um.get("scope") or dur is None:
        await msg.reply_text("مدت نامعتبر بود. دوباره از «🛠 مدیریت کاربر» شروع کنید.")
        return True
    result = await run_action(context, "mute", dur)
    await msg.reply_text(result, reply_markup=Markup([[b("◄ بازگشت به عملیات", f"o:ums:{um['scope']}")]]))
    return True


async def shortcut(update, context, cmd, rest, args):
    msg = update.effective_message
    action = SHORT[cmd]
    secs, targs = 0, args
    if action == "mute":
        dur, targs = batch2.parse_mute_args(args)
        secs = dur or 0
    if not targs:
        await msg.reply_text("مثال: سکوت 30 @renjr  یا  بن 123456789")
        return
    res = lookup(targs[0])
    if not res:
        await msg.reply_text("کاربر پیدا نشد. آیدی عددی را بفرستید.")
        return
    uid, p = res[0]
    context.user_data["um"] = {
        "uid": uid, "name": p.get("name", ""), "username": p.get("username", ""),
        "scope": context.user_data["scope"],
    }
    await msg.reply_text(await run_action(context, action, secs) + f"\nکاربر: {uid} {('@' + p['username']) if p.get('username') else ''}")


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and user.id == OWNER_ID and not context.user_data.get("await"):
        cmd, rest = m.parse_cmd(msg.text.strip())
        args = rest.split()
        if cmd == "selftest":
            await run_selftest(context, msg.chat_id)
            return
        if cmd == "testwebapp":
            if not args:
                await msg.reply_text("مثال: /testwebapp https://example.com")
                return
            try:
                await msg.reply_text(
                    "🧪 تست مینی‌اپ", reply_markup=Markup([[Btn("باز کردن", web_app=WebAppInfo(url=args[0]))]]),
                )
            except Exception as e:
                await msg.reply_text(f"❌ کوارک دکمه‌ی مینی‌اپ را نپذیرفت: {e}")
            return
        if cmd == "promo":
            a0 = args[0].lower() if args else ""
            if a0 in ("on", "off"):
                G["promo"] = a0 == "on"
                save()
            await msg.reply_text(f"تبلیغ خودکار در گروه‌های تست و هدیه: {'روشن' if G.get('promo', True) else 'خاموش'}\n/promo on | off\n/setpromo متن")
            return
        if cmd == "setpromo":
            G["promo_text"] = rest.strip()
            save()
            await msg.reply_text("✅ ثبت شد.")
            return
        if cmd == "scope":
            sc = context.user_data.get("scope")
            await msg.reply_text(f"گروه هدف فعلی: {scope_name(sc) if sc else 'انتخاب نشده'}\nاز «🛠 مدیریت کاربر» عوضش کن.")
            return
        if cmd in SHORT:
            if not context.user_data.get("scope"):
                await msg.reply_text("ابتدا از /owner ← «🛠 مدیریت کاربر» گروه هدف را انتخاب کنید.")
                return
            await shortcut(update, context, cmd, rest, args)
            return
    await _old_handle_pv(update, context)


for _mod in (m, owner2, btnfix, panel, fixes, batch1, finder, batch2, giftfix):
    _mod.owner_kb = owner_kb
fixes.gm_page = gm_page
m.on_owner = on_owner
m.pv_state = pv_state
m.handle_pv = handle_pv

if __name__ == "__main__":
    m.main()


#END
