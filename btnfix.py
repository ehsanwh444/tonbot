import main as m
from main import *

SCOPES = [
    ("pv", "🔘 دکمه‌های پیوی"), ("g", "🎛 منوی اصلی پنل"), ("locks", "🔒 قفل‌ها"),
    ("strict", "✂️ سختگیرانه"), ("lists", "📋 لیست‌ها"), ("adv", "⚙️ تنظیمات پیشرفته"),
    ("help", "📚 راهنما"), ("misc", "🧭 سایر (بازگشت، آمار، بک‌آپ)"),
]

_old_on_owner = m.on_owner
_old_pv_state = m.pv_state


def lab(key, default):
    return G["labels"].get(key) or default


def vis(key):
    return key not in G["hidden"]


def scope_defaults(scope):
    if scope == "pv":
        return list(PV_DEFAULT)
    if scope == "g":
        return list(G_DEFAULT)
    if scope == "locks":
        return [("k_" + k, fa) for k, fa, _ in LOCKS]
    if scope == "strict":
        return [("n_" + r[0], r[1]) for r in STRICT] + [
            ("c_flood", "مجازات رگباری"), ("c_repeat", "مجازات تکراری"), ("c_warn", "مجازات سقف اخطار"),
        ]
    if scope == "lists":
        return [("l_" + k, name) for k, name in LISTS]
    if scope == "adv":
        return [("a_" + k, fa) for k, fa, _ in ADV] + [("n_" + r[0], r[1]) for r in FADD + CAP + TRE]
    if scope == "help":
        return [("h_" + k, name) for k, name in HELP_ITEMS]
    return [
        ("x_back", "◄ بازگشت"), ("x_prev", "◄ صفحه قبل"), ("x_next", "صفحه بعد ►"),
        ("s_24", "📅 ۲۴ ساعت"), ("s_168", "📆 هفته"), ("s_720", "🗓 ماه"),
        ("s_top", "🏆 فعال‌ترین‌ها"), ("s_inv", "🔗 دعوت‌ها"),
        ("r_bk", "💾 گرفتن بک‌آپ"), ("r_rs", "♻️ بازگردانی"),
    ]


def back_row(d, c, to="main"):
    return [b(lab("x_back", t(d, "◄ بازگشت")), f"p:{to}:{c}")]


def locks_kb(d, c, page):
    items = LOCKS[(page - 1) * 10: page * 10]
    btns = [b(f"{ICONS[d['locks'][k]]} {lab('k_' + k, lname(d, k))}", f"k:{k}:{c}")
            for k, _, _ in items if vis("k_" + k)]
    nav = []
    if page > 1:
        nav.append(b(lab("x_prev", t(d, "◄ صفحه قبل")), f"p:locks{page - 1}:{c}"))
    if page < 3:
        nav.append(b(lab("x_next", t(d, "صفحه بعد ►")), f"p:locks{page + 1}:{c}"))
    return Markup(grid(btns) + [nav, back_row(d, c)])


def nums_rows(d, c, rows):
    out = []
    for k, name, _, _, _ in rows:
        if vis("n_" + k):
            out.append([b("➖", f"n:{k}-:{c}"), b(f"{lab('n_' + k, name)}: {d[k]}", f"n:{k}=:{c}"), b("➕", f"n:{k}+:{c}")])
    return out


def strict_kb(d, c):
    rows = nums_rows(d, c, STRICT)
    cyc = [
        ("c_flood", "مجازات رگباری", MODE_NAMES[d["flood_act"]], f"c:flood_act:{c}"),
        ("c_repeat", "مجازات تکراری", MODE_NAMES[d["repeat_act"]], f"c:repeat_act:{c}"),
        ("c_warn", "مجازات سقف اخطار", WARN_ACT_NAMES[d["warn_act"]], f"c:warn_act:{c}"),
    ]
    for key, name, val, cb in cyc:
        if vis(key):
            rows.append([b(f"{lab(key, name)}: {val}", cb)])
    rows.append(back_row(d, c))
    return Markup(rows)


def lists_kb(d, c):
    btns = [b(lab("l_" + k, name), f"l:{k}:{c}") for k, name in LISTS if vis("l_" + k)]
    return Markup(grid(btns) + [back_row(d, c)])


def adv_kb(d, c):
    en = d["lang"] == "en"
    btns = [b(lab("a_" + k, e if en else f), f"a:{k}:{c}") for k, f, e in ADV if vis("a_" + k)]
    return Markup(grid(btns) + [back_row(d, c)])


def help_kb(d, c):
    btns = [b(lab("h_" + k, name), f"h:{k}:{c}") for k, name in HELP_ITEMS if vis("h_" + k)]
    return Markup(grid(btns) + [back_row(d, c)])


def pv_help_kb():
    btns = [b(lab("h_" + k, name), f"x:{k}:0") for k, name in HELP_ITEMS if vis("h_" + k)]
    return Markup(grid(btns) + [[b(lab("x_back", "◄ بازگشت"), "x:back:0")]])


def stats_kb(d, c):
    rows = []
    first = [(k, n) for k, n in (("s_24", "📅 ۲۴ ساعت"), ("s_168", "📆 هفته"), ("s_720", "🗓 ماه")) if vis(k)]
    second = [(k, n) for k, n in (("s_top", "🏆 فعال‌ترین‌ها"), ("s_inv", "🔗 دعوت‌ها")) if vis(k)]
    for grp in (first, second):
        if grp:
            rows.append([b(lab(k, n), f"s:{k[2:]}:{c}") for k, n in grp])
    rows.append(back_row(d, c, "adv"))
    return Markup(rows)


def backup_kb(d, c):
    rows = []
    if vis("r_bk"):
        rows.append([b(lab("r_bk", "💾 گرفتن بک‌آپ"), f"r:bk:{c}")])
    if vis("r_rs"):
        rows.append([b(lab("r_rs", "♻️ بازگردانی"), f"r:rs:{c}")])
    rows.append(back_row(d, c, "adv"))
    return Markup(rows)


def all_buttons(scope):
    items = [(k, G["labels"].get(k) or default, "default", None) for k, default in scope_defaults(scope)]
    items += [(c["key"], c["text"], c["kind"], c) for c in G["btns"].get(scope, [])]
    return items


def btn_list_kb(scope):
    rows = []
    for key, text, kind, _ in all_buttons(scope):
        mark = "🙈 " if key in G["hidden"] else ""
        icon = {"url": " 🔗", "text": " 💬"}.get(kind, "")
        rows.append([b(f"{mark}{text}{icon}", f"o:bi:{scope}:{key}")])
    if scope in ("pv", "g"):
        rows.append([b("➕ افزودن دکمه", f"o:ba:{scope}")])
    rows.append([b("♻️ بازگشت به پیش‌فرض", f"o:br:{scope}")])
    rows.append([b("◄ بازگشت", "o:all")])
    return Markup(rows)


def btn_item_kb(scope, item):
    key, text, kind, c = item
    first = [b("✏️ تغییر نام", f"o:bn:{scope}:{key}")]
    if not key.startswith("x_"):
        first.append(b("🙈 مخفی / نمایش", f"o:bh:{scope}:{key}"))
    rows = [first]
    if c:
        rows.append([b("🔗 تغییر لینک" if kind == "url" else "💬 تغییر متن جواب", f"o:bv:{scope}:{key}")])
        rows.append([b("⬆️", f"o:bu:{scope}:{key}"), b("⬇️", f"o:bd:{scope}:{key}"), b("🗑 حذف", f"o:bx:{scope}:{key}")])
    rows.append([b("◄ بازگشت", f"o:bl:{scope}")])
    return Markup(rows)


def owner_kb():
    return Markup([
        [b("📊 آمار کلی", "o:stats"), b("👥 گروه‌ها", "o:groups")],
        [b("📢 پیام همگانی", "o:bc"), b("💾 بک‌آپ", "o:backup")],
        [b("🧩 ویرایش همه‌ی دکمه‌ها", "o:all")],
        [b("🔘 دکمه‌های پیوی", "o:pvb"), b("🎛 دکمه‌های پنل گروه", "o:gb")],
        [b("✏️ متن استارت", "o:stext"), b("🚫 بن‌های سراسری", "o:bans")],
        [b(f"⏻ ربات: {'خاموش' if G['off'] else 'روشن'}", "o:power")],
    ])


#END
async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID:
        return await _old_on_owner(update, context)
    parts = (q.data or "").split(":")
    act, a = parts[1], parts[2:]
    if act == "all":
        await safe_answer(q)
        rows = [[b(name, f"o:bl:{k}")] for k, name in SCOPES] + [[b("◄ بازگشت", "o:main")]]
        await show_pv(q, context, "🧩 ویرایش همه‌ی دکمه‌ها\n\nیک بخش را انتخاب کنید:", Markup(rows))
    elif act == "bl":
        await safe_answer(q)
        title = dict(SCOPES).get(a[0], a[0])
        await show_pv(q, context, f"{title}\n\nبرای ویرایش هر دکمه روی آن بزنید.", btn_list_kb(a[0]))
    elif act == "bn":
        await safe_answer(q)
        context.user_data["await"] = {"step": "rename_any", "scope": a[0], "key": a[1]}
        await context.bot.send_message(
            q.message.chat_id,
            "نام جدید دکمه را بفرستید.\nبرای برگشت به نام اصلی بنویسید: پیش‌فرض\n(برای لغو: /cancel)",
        )
    elif act == "br" and a[0] not in ("pv", "g"):
        await safe_answer(q)
        keys = {k for k, _ in scope_defaults(a[0])}
        for k in keys:
            G["labels"].pop(k, None)
        G["hidden"] = [k for k in G["hidden"] if k not in keys]
        save()
        await show_pv(q, context, "♻️ به حالت پیش‌فرض برگشت.", btn_list_kb(a[0]))
    elif act == "bh" and len(a) > 1 and a[1].startswith("x_"):
        await safe_answer(q, "دکمه‌های بازگشت و صفحه قبل/بعد قابل مخفی شدن نیستند.", True)
    else:
        await _old_on_owner(update, context)


async def pv_state(update, context):
    st = context.user_data.get("await")
    user = update.effective_user
    if st and st.get("step") == "rename_any" and user.id == OWNER_ID:
        msg = update.effective_message
        text = msg.text.strip()
        context.user_data.pop("await", None)
        if text.lower() in ("/cancel", "لغو"):
            await msg.reply_text("لغو شد.")
            return True
        scope, key = st["scope"], st["key"]
        item = find_btn(scope, key)
        if item:
            if item[3]:
                item[3]["text"] = text
            elif text.replace("\u200c", "").replace(" ", "") == "پیشفرض":
                G["labels"].pop(key, None)
            else:
                G["labels"][key] = text
            save()
        await msg.reply_text("✅ نام دکمه عوض شد.", reply_markup=Markup([[b("◄ بازگشت به دکمه‌ها", f"o:bl:{scope}")]]))
        return True
    return await _old_pv_state(update, context)


PHRASES = {
    "link": "ارسال لینک", "hyperlink": "ارسال متن لینک‌دار", "mention": "ارسال آیدی و منشن (@)",
    "hashtag": "ارسال هشتگ", "text": "ارسال پیام متنی", "photo": "ارسال عکس", "video": "ارسال ویدیو",
    "videonote": "ارسال ویدیو مسیج", "sticker": "ارسال استیکر", "gif": "ارسال گیف", "voice": "ارسال ویس",
    "audio": "ارسال موزیک", "file": "ارسال فایل", "contact": "ارسال مخاطب", "location": "ارسال لوکیشن",
    "game": "ارسال بازی", "poll": "ارسال نظرسنجی", "buttons": "ارسال پیام دارای دکمه شیشه‌ای",
    "forward": "ارسال پیام فوروارد (هدایت‌شده)", "edit": "ویرایش پیام", "editmedia": "ویرایش رسانه",
    "emoji": "ارسال ایموجی", "phone": "ارسال شماره تلفن", "english": "ارسال متن انگلیسی",
    "persian": "ارسال متن فارسی", "long": "ارسال پیام طولانی", "bot": "ارسال پیام توسط ربات",
    "hidden": "ارسال پیام با هویت مخفی",
}
DEFAULT_NOTICE = (
    "⛔️ کاربر گرامی {name}\n{lock} در این گروه ممنوع است و پیام شما حذف شد.\n"
    "لطفاً از تکرار آن خودداری کنید. 🙏"
)
NOTICE_GAP = {}


async def lock_notice(context, cid, user, d, key, name):
    if not d.get("notice", True):
        return
    gk = (cid, user.id, key)
    now = time.time()
    if now - NOTICE_GAP.get(gk, 0) < 30:
        return
    NOTICE_GAP[gk] = now
    tpl = d.get("notice_text") or DEFAULT_NOTICE
    text = tpl.replace("{name}", mention(user)).replace("{lock}", PHRASES.get(key, "ارسال " + name))
    try:
        sent = await context.bot.send_message(cid, text)
        spawn(delayed_delete_id(context, cid, sent.message_id, 15))
    except Exception as e:
        logging.warning("lock notice failed: %s", e)


async def c_locktext(update, context, d, cmd, rest, args):
    msg = update.effective_message
    if cmd == "locknotice":
        arg = args[0].lower() if args else ""
        if arg in ("on", "روشن"):
            d["notice"] = True
        elif arg in ("off", "خاموش"):
            d["notice"] = False
        else:
            await msg.reply_text("مثال: /locknotice on یا /locknotice off")
            return
        save()
        await msg.reply_text("✅ پیام اخطار قفل " + ("روشن" if d["notice"] else "خاموش") + " شد.")
        return
    if not rest.strip():
        await msg.reply_text(
            "مثال: /setlocktext کاربر گرامی {name}، {lock} در این گروه ممنوع است.\n"
            "برای برگشت به متن پیش‌فرض: /setlocktext default"
        )
        return
    d["notice_text"] = "" if rest.strip().lower() == "default" else rest.strip()
    save()
    await msg.reply_text("✅ ثبت شد.")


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
            else:
                await lock_notice(context, chat.id, user, d, key, name)
            return


for _f in (back_row, locks_kb, nums_rows, strict_kb, lists_kb, adv_kb, help_kb, pv_help_kb,
           stats_kb, backup_kb, all_buttons, btn_list_kb, btn_item_kb, owner_kb,
           on_owner, pv_state, enforce):
    setattr(m, _f.__name__, _f)

m.COMMANDS["setlocktext"] = (c_locktext, 1)
m.COMMANDS["locknotice"] = (c_locktext, 1)
m.HELP["locks"] += (
    "\n\n⛔️ وقتی قفلی پیامی را حذف کند، ربات یک پیام اخطار می‌فرستد (۱۵ ثانیه بعد پاک می‌شود).\n"
    "تغییر متن: /setlocktext متن (با {name} و {lock})\nخاموش و روشن: /locknotice off | on"
)

from telegram.ext import Application

_orig_polling = Application.run_polling


def _slow_polling(self, *args, **kwargs):
    kwargs.setdefault("poll_interval", 3.0)
    kwargs.setdefault("timeout", 20)
    return _orig_polling(self, *args, **kwargs)


Application.run_polling = _slow_polling

if __name__ == "__main__":
    m.main()


#END
