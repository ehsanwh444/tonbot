import asyncio
import sys
import rename
import panel2
import panel
import owner2
import btnfix
import private
import shop
import main as m
from main import *

AUTH_MSG, AUTH_UN, AUTH_NAME = {}, {}, {}

NEW_NEED_TARGET = (
    "کاربر شناسایی نشد.\n\nراه‌حل‌ها:\n"
    "• از او بخواهید یک پیام (یا کلمه‌ی «آیدی») در گروه بفرستد و دوباره ریپلای کنید\n"
    "• یا آیدی عددی را بنویسید؛ مثال: ادمین 123456789\n"
    "• یا یوزرنیم یا اسم او را بنویسید؛ مثال: ادمین @user"
)

_old_gate = m.gate
_old_post_init = m.post_init
_old_is_admin = m.is_admin
_old_is_owner = m.is_owner


def record_author(chat, msg, user):
    uid = user.id
    name = user.full_name or str(uid)
    AUTH_MSG[(chat.id, msg.message_id)] = (uid, name, user.username)
    AUTH_NAME[(chat.id, uid)] = name
    if user.username:
        AUTH_UN[(chat.id, user.username.lower())] = uid
    if len(AUTH_MSG) > 8000:
        for k in list(AUTH_MSG)[:1000]:
            AUTH_MSG.pop(k, None)


def resolve_target(msg, d, args):
    cid = msg.chat_id
    r = msg.reply_to_message
    if r is not None:
        if r.from_user is not None:
            return r.from_user
        hit = d["authors"].get(str(r.message_id)) or AUTH_MSG.get((cid, r.message_id))
        if hit:
            return Who(hit[0], hit[1], hit[2])
        logging.warning("REPLY WITHOUT USER: %s", str(r.to_dict())[:600])
    for a in args or []:
        a2 = a.lstrip("@").lower()
        if not a2:
            continue
        if a2.isdigit():
            return Who(int(a2), d["names"].get(a2, a2))
        uid = d["unames"].get(a2) or AUTH_UN.get((cid, a2))
        if uid:
            name = d["names"].get(str(uid)) or AUTH_NAME.get((cid, uid)) or a2
            return Who(uid, name, a2)
        cands = {k: v for k, v in d["names"].items()}
        for (c2, u2), nm in AUTH_NAME.items():
            if c2 == cid:
                cands.setdefault(str(u2), nm)
        found = [k for k, v in cands.items() if a2 in v.lower()]
        if len(found) == 1:
            return Who(int(found[0]), cands[found[0]])
    return None


async def is_admin(context, cid, uid):
    return uid == OWNER_ID or await _old_is_admin(context, cid, uid)


async def is_owner(context, cid, uid):
    return uid == OWNER_ID or await _old_is_owner(context, cid, uid)


async def sync_admins(bot, cid):
    d = chat_db(cid)
    try:
        admins = await bot.get_chat_administrators(cid)
    except Exception as e:
        logging.warning("sync admins failed: %s", e)
        return None
    if not admins:
        return 0
    seen = set()
    for a in admins:
        u = a.user
        if u.is_bot:
            continue
        remember(d, u)
        status = str(getattr(a.status, "value", a.status)).lower()
        role = "owners" if status in OWNER_STATUSES else "admins"
        d["roles"][role].setdefault(str(u.id), 0)
        seen.add(str(u.id))
    for uid in d.get("synced", []):
        if uid not in seen:
            d["roles"]["owners"].pop(uid, None)
            d["roles"]["admins"].pop(uid, None)
    d["synced"] = sorted(seen)
    save()
    return len(seen)


async def admin_sync_loop(app):
    await asyncio.sleep(60)
    while True:
        for gid in list(G.get("allow", [])):
            try:
                await sync_admins(app.bot, int(gid))
            except Exception as e:
                logging.warning("sync loop: %s", e)
            await asyncio.sleep(2)
        await asyncio.sleep(600)


async def c_sync(update, context, d, cmd, rest, args):
    msg = update.effective_message
    n = await sync_admins(context.bot, msg.chat_id)
    if n:
        await msg.reply_text(f"✅ {n} مدیر و مالک گروه همگام شدند و به ربات دسترسی دارند.")
    else:
        await msg.reply_text(
            "⚠️ کوارک لیست مدیران را به ربات نداد. مدیرها را با آیدی عددی اضافه کنید؛ مثال: ادمین 123456789"
        )


async def gate(update, context):
    chat, user, msg = update.effective_chat, update.effective_user, update.effective_message
    if (chat is not None and chat.type in GROUP_TYPES and user is not None and msg is not None
            and (update.message is not None or update.edited_message is not None)):
        record_author(chat, msg, user)
        r = msg.reply_to_message
        if r is not None and r.from_user is not None:
            record_author(chat, r, r.from_user)
        if str(chat.id) in G.get("allow", []):
            d = chat_db(chat.id)
            if not d.get("synced_once"):
                d["synced_once"] = True
                spawn(sync_admins(context.bot, chat.id))
    await _old_gate(update, context)


async def post_init(app):
    await _old_post_init(app)
    spawn(admin_sync_loop(app))


_old_bind = panel2.bind_group


async def bind_group(context, user, chat, s):
    await _old_bind(context, user, chat, s)
    await sync_admins(context.bot, chat.id)


for _mod in list(sys.modules.values()):
    try:
        if getattr(_mod, "is_admin", None) is _old_is_admin:
            _mod.is_admin = is_admin
        if getattr(_mod, "is_owner", None) is _old_is_owner:
            _mod.is_owner = is_owner
    except Exception:
        pass

m.resolve_target = resolve_target
m.NEED_TARGET = NEW_NEED_TARGET
m.gate = gate
m.post_init = post_init
m.COMMANDS["syncadmins"] = (c_sync, 1)
panel2.bind_group = bind_group


#END
ROLEMAP = {
    "owner": "owners", "مالک": "owners", "admin": "admins", "ادمین": "admins",
    "special": "special", "ویژه": "special", "exempt": "exempt", "معاف": "exempt",
}
_old_on_owner = m.on_owner
_old_pv_state = m.pv_state


def group_ids():
    ids = list(groups())
    for g in G.get("allow", []):
        if g not in ids:
            ids.append(g)
    return ids


def gname(gid):
    return DB.get(gid, {}).get("title") or gid


def owner_kb():
    return Markup([
        [b("📊 آمار کلی", "o:stats"), b("👥 گروه‌ها", "o:groups")],
        [b("🏠 مدیریت گروه‌ها", "o:gm")],
        [b("💎 اشتراک و فروش", "o:sh")],
        [b("📢 پیام همگانی", "o:bc"), b("💬 صحبت در یک گروه", "o:talk")],
        [b("💾 بک‌آپ", "o:backup"), b("🚪 خروج از همه‌ی گروه‌ها", "o:lva")],
        [b("🧩 ویرایش همه‌ی دکمه‌ها", "o:all")],
        [b("🔘 دکمه‌های پیوی", "o:pvb"), b("🎛 دکمه‌های پنل گروه", "o:gb")],
        [b("✏️ متن استارت", "o:stext"), b("🚫 بن‌های سراسری", "o:bans")],
        [b(f"⏻ ربات: {'خاموش' if G['off'] else 'روشن'}", "o:power")],
    ])


def gm_list_kb():
    rows = []
    for gid in group_ids()[:40]:
        mark = "✅" if gid in G["allow"] else "⛔"
        rows.append([b(f"{mark} {gname(gid)}", f"o:gmi:{gid}")])
    rows.append([b("➕ افزودن گروه با آیدی یا لینک", "o:gma")])
    rows.append([b("◄ بازگشت", "o:main")])
    return Markup(rows)


def gm_page(gid):
    d = chat_db(int(gid))
    allowed = gid in G["allow"]
    text = (
        f"🏠 {gname(gid)}\nآیدی گروه: {gid}\n"
        f"وضعیت: {'✅ مجاز (ربات فعال است)' if allowed else '⛔ غیرمجاز'}\n"
        f"مالکین: {len(role_uids(d, 'owners'))} | مدیران: {len(role_uids(d, 'admins'))}\n"
        f"همگام‌سازی مدیران: {'انجام شده' if d.get('synced_once') else 'هنوز نه'}"
    )
    kb = Markup([
        [b("⛔ حذف از مجازها" if allowed else "✅ مجاز کردن ربات", f"o:gmt:{gid}")],
        [b("💬 صحبت ربات در این گروه", f"o:gmk:{gid}")],
        [b("🔄 همگام‌سازی مالک و ادمین‌ها", f"o:gms:{gid}"), b("👥 لیست مقام‌ها", f"o:gml:{gid}")],
        [b("👑 افزودن/حذف مقام با آیدی", f"o:gmr:{gid}")],
        [b("🚪 خروج ربات", f"o:gmx:{gid}")],
        [b("◄ بازگشت", "o:gm")],
    ])
    return text, kb


async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID or not (q.data or "").startswith("o:gm"):
        return await _old_on_owner(update, context)
    parts = q.data.split(":")
    act, a = parts[1], parts[2:]
    await safe_answer(q)
    ud = context.user_data
    chat_id = q.message.chat_id

    async def page(gid):
        text, kb = gm_page(gid)
        await show_pv(q, context, text, kb)

    if act == "gm":
        await show_pv(q, context, "🏠 مدیریت گروه‌ها\n\n✅ مجاز | ⛔ غیرمجاز\nیک گروه را انتخاب کنید:", gm_list_kb())
    elif act == "gmi":
        await page(a[0])
    elif act == "gma":
        ud["await"] = {"step": "gm_add"}
        await context.bot.send_message(
            chat_id,
            "آیدی عددی گروه (مثلاً -1000000004626) یا لینک/یوزرنیم گروه را بفرستید.\n(برای لغو: /cancel)",
        )
    elif act == "gmt":
        gid = a[0]
        if gid in G["allow"]:
            G["allow"].remove(gid)
        else:
            G["allow"].append(gid)
            await sync_admins(context.bot, int(gid))
        save()
        await page(gid)
    elif act == "gmk":
        ud["talk"] = int(a[0])
        await show_pv(
            q, context,
            f"✅ حالا هر متنی که اینجا بفرستی، ربات توی «{gname(a[0])}» می‌فرستد.\nبرای تموم کردن بنویس: پایان",
            Markup([[b("⛔ پایان صحبت", "o:tstop")], [b("◄ بازگشت", f"o:gmi:{a[0]}")]]),
        )
    elif act == "gms":
        n = await sync_admins(context.bot, int(a[0]))
        note = f"✅ {n} مدیر و مالک همگام شدند." if n else "⚠️ کوارک لیست مدیران را نداد؛ مقام‌ها را با آیدی عددی اضافه کنید."
        await context.bot.send_message(chat_id, note)
        await page(a[0])
    elif act == "gml":
        d = chat_db(int(a[0]))

        def names(role):
            return "\n".join(f"▸ {label(d, u)} ({u})" for u in role_uids(d, role)) or "▸ ندارد"

        text = (
            f"👥 مقام‌ها — {gname(a[0])}\n\nمالکین:\n{names('owners')}\n\nمدیران:\n{names('admins')}\n\n"
            f"ویژه:\n{names('special')}\n\nمعاف:\n{names('exempt')}"
        )
        await show_pv(q, context, text, Markup([[b("◄ بازگشت", f"o:gmi:{a[0]}")]]))
    elif act == "gmr":
        ud["await"] = {"step": "gm_role", "gid": a[0]}
        await context.bot.send_message(
            chat_id,
            "بنویسید: مقام و آیدی عددی\nمثال:\nadmin 123456789\nowner 123456789\ndel 123456789 (حذف از همه‌ی مقام‌ها)\n"
            "(یا ادمین / مالک / ویژه / معاف / حذف)\n(برای لغو: /cancel)",
        )
    elif act == "gmx":
        await show_pv(
            q, context, f"🚪 ربات از «{gname(a[0])}» خارج شود؟",
            Markup([[b("✅ بله", f"o:gmxy:{a[0]}")], [b("❌ نه", f"o:gmi:{a[0]}")]]),
        )
    elif act == "gmxy":
        if a[0] in G["allow"]:
            G["allow"].remove(a[0])
            save()
        try:
            await context.bot.leave_chat(int(a[0]))
        except Exception:
            pass
        await show_pv(q, context, "✅ انجام شد.", Markup([[b("◄ گروه‌ها", "o:gm")]]))


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    ud = context.user_data
    st = ud.get("await")
    if not (user.id == OWNER_ID and st and st.get("step") in ("gm_add", "gm_role") and msg is not None and msg.text):
        return await _old_pv_state(update, context)
    text = msg.text.strip()
    if text.lower() in ("/cancel", "لغو"):
        ud.pop("await", None)
        await msg.reply_text("لغو شد.", reply_markup=Markup([[b("◄ مدیریت گروه‌ها", "o:gm")]]))
        return True
    if st["step"] == "gm_add":
        raw = text.translate(FA_DIGITS)
        chat, gid = None, None
        if raw.lstrip("-").isdigit():
            gid = str(int(raw))
            try:
                chat = await context.bot.get_chat(int(raw))
            except Exception:
                chat = None
        else:
            ident, private_ = panel2.parse_group_ref(text)
            if ident and not private_:
                try:
                    chat = await context.bot.get_chat("@" + ident)
                except Exception:
                    chat = None
            if chat is not None:
                gid = str(chat.id)
        if gid is None:
            await msg.reply_text("گروه پیدا نشد. آیدی عددی گروه را بفرستید (مثلاً -1000000004626) یا لینک/یوزرنیم گروه عمومی.")
            return True
        if gid not in G["allow"]:
            G["allow"].append(gid)
        d = chat_db(int(gid))
        if chat is not None and getattr(chat, "title", None):
            d["title"] = chat.title
        n = await sync_admins(context.bot, int(gid))
        save()
        ud.pop("await", None)
        note = f"\nمالک و ادمین‌های گروه ({n} نفر) همگام شدند." if n else "\nمدیران گروه همگام نشدند؛ بعداً از صفحه‌ی گروه دوباره امتحان کنید."
        await msg.reply_text(
            f"✅ گروه «{gname(gid)}» مجاز شد. هر وقت ربات داخلش باشد فعال است.{note}",
            reply_markup=Markup([[b("🏠 صفحه‌ی گروه", f"o:gmi:{gid}")]]),
        )
        return True
    gid = st["gid"]
    tok = text.translate(FA_DIGITS).split()
    if len(tok) != 2 or not tok[1].lstrip("-").isdigit():
        await msg.reply_text("مثال: admin 123456789  یا  del 123456789")
        return True
    word, uid = tok[0].lower(), str(int(tok[1]))
    d = chat_db(int(gid))
    if word in ("del", "حذف"):
        for r in ROLES:
            d["roles"][r].pop(uid, None)
        note = "✅ از همه‌ی مقام‌ها حذف شد."
    elif word in ROLEMAP:
        d["roles"][ROLEMAP[word]][uid] = 0
        note = "✅ مقام ثبت شد."
    else:
        await msg.reply_text("مقام نامعتبر است. مثال: admin 123456789")
        return True
    m._cache.pop((int(gid), int(uid)), None)
    ud.pop("await", None)
    save()
    await msg.reply_text(note, reply_markup=Markup([[b("◄ بازگشت به گروه", f"o:gmi:{gid}")]]))
    return True


for _mod in (m, owner2, btnfix, panel):
    _mod.owner_kb = owner_kb
m.on_owner = on_owner
m.pv_state = pv_state

if __name__ == "__main__":
    m.main()


#END
