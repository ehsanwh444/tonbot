import re
import batch1
import fixes
import rename
import owner2
import btnfix
import panel
import main as m
from main import *
from batch1 import esc, send_rich

FIND_RE = re.compile(r"^(?:/find|/id|/whois|آیدی|ایدی|پیدا)\s+(\S+)$", re.I)
BARE_RE = re.compile(r"^@([A-Za-z0-9_]{3,32})$")

_old_gate = m.gate
_old_handle_pv = m.handle_pv
_old_pv_state = m.pv_state
_old_on_owner = m.on_owner
_old_owner_kb = m.owner_kb


def collect():
    people = {}

    def add(uid, name=None, uname=None, group=None):
        uid = int(uid)
        p = people.setdefault(uid, {"name": "", "username": "", "groups": set()})
        if name and not p["name"]:
            p["name"] = name
        if uname and not p["username"]:
            p["username"] = uname
        if group:
            p["groups"].add(group)

    for uid, info in G.get("people", {}).items():
        add(uid, info.get("name"), info.get("username"))
    for gid in groups():
        d = DB[gid]
        title = d.get("title") or gid
        for uid, raw in d.get("names", {}).items():
            mt = re.match(r"^(.*?)\s*\(@(\w+)\)$", raw)
            if mt:
                add(uid, mt.group(1), mt.group(2), title)
            else:
                add(uid, raw, None, title)
        for un, uid in d.get("unames", {}).items():
            add(uid, None, un, title)
    for (cid, un), uid in fixes.AUTH_UN.items():
        add(uid, fixes.AUTH_NAME.get((cid, uid)), un)
    for s in G.get("scam", []):
        add(s["uid"], s.get("name"), s.get("username"), DB.get(s["gid"], {}).get("title"))
    return people


def search(q):
    people = collect()
    exact = [u for u, p in people.items() if (p["username"] and p["username"].lower() == q) or str(u) == q]
    if exact:
        return [(u, people[u]) for u in exact][:5]
    part = [u for u, p in people.items() if q and (q in p["username"].lower() or q in p["name"].lower())]
    return [(u, people[u]) for u in part][:5]


def fmt(uid, p, html):
    handle = f"@{p['username']}" if p["username"] else "ندارد"
    name = p["name"] or "—"
    groups_txt = "، ".join(sorted(p["groups"])[:5]) or "—"
    if html:
        return f"آیدی: {esc(handle)}\nآیدی عددی: <code>{uid}</code>\nنام: {esc(name)}\nگروه‌ها: {esc(groups_txt)}"
    return f"آیدی: {handle}\nآیدی عددی: {uid}\nنام: {name}\nگروه‌ها: {groups_txt}"


async def do_find(context, chat_id, query):
    q = query.strip().lstrip("@").lower()
    results = search(q)
    note = ""
    if not results and not q.isdigit() and re.fullmatch(r"[a-z0-9_]{3,32}", q):
        try:
            chat = await context.bot.get_chat("@" + q)
            name = getattr(chat, "full_name", None) or getattr(chat, "title", None) or ""
            results = [(chat.id, {"name": name, "username": q, "groups": set()})]
            kind = str(getattr(chat.type, "value", chat.type))
            note = "از کوارک پرسیده شد" + ("" if kind == "private" else f" (این یک {kind} است)")
        except Exception as e:
            logging.warning("live lookup failed: %s", e)
    if not results:
        await context.bot.send_message(
            chat_id,
            f"🔎 «{q}» پیدا نشد.\n\nربات فقط کاربرانی را می‌شناسد که در گروه‌های فعال پیام داده‌اند یا با ربات کار "
            "کرده‌اند. از او بخواه یک پیام در یکی از گروه‌ها بفرستد (یا ربات را در پیوی استارت کند) و دوباره جستجو کن.",
        )
        return
    html_parts = [fmt(u, p, True) for u, p in results]
    plain_parts = [fmt(u, p, False) for u, p in results]
    head = "🔎 نتیجه‌ی جستجو" + (f"\n({note})" if note else "")
    await send_rich(
        context.bot, chat_id,
        head + "\n\n" + "\n\n".join(html_parts),
        head + "\n\n" + "\n\n".join(plain_parts),
    )


async def gate(update, context):
    user = update.effective_user
    if user is not None and not user.is_bot:
        rename.remember_person(user)
        msg = update.effective_message
        r = msg.reply_to_message if msg is not None else None
        if r is not None and r.from_user is not None and not r.from_user.is_bot:
            rename.remember_person(r.from_user)
    await _old_gate(update, context)


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if (msg is not None and msg.text and user is not None and user.id == OWNER_ID
            and msg.reply_to_message is None and not context.user_data.get("await")):
        text = msg.text.strip()
        mt = FIND_RE.match(text) or BARE_RE.match(text)
        if mt:
            await do_find(context, msg.chat_id, mt.group(1))
            return
    await _old_handle_pv(update, context)


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    st = context.user_data.get("await")
    if user.id == OWNER_ID and st and st.get("step") == "find" and msg is not None and msg.text:
        text = msg.text.strip()
        context.user_data.pop("await", None)
        if text.lower() in ("/cancel", "لغو"):
            await msg.reply_text("لغو شد.")
            return True
        if text.startswith("/"):
            return False
        await do_find(context, msg.chat_id, text.split()[0])
        return True
    return await _old_pv_state(update, context)


def owner_kb():
    kb = _old_owner_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    rows.insert(4, [b("🔎 پیدا کردن آیدی", "o:fd")])
    return Markup(rows)


async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID or (q.data or "") != "o:fd":
        return await _old_on_owner(update, context)
    await safe_answer(q)
    context.user_data["await"] = {"step": "find"}
    await context.bot.send_message(
        q.message.chat_id,
        "🔎 یوزرنیم یا آیدی عددی را بفرستید.\nمثال: @renjr\n(برای لغو: /cancel)",
    )


for _mod in (m, owner2, btnfix, panel, fixes, batch1):
    _mod.owner_kb = owner_kb
m.gate = gate
m.handle_pv = handle_pv
m.pv_state = pv_state
m.on_owner = on_owner

if __name__ == "__main__":
    m.main()


#END
