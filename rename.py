import sys
import panel2
import panel
import shop
import main as m
from main import *

_old_owner_cmd = m.owner_cmd
_old_handle_pv = m.handle_pv
_old_on_shop = shop.on_shop
_old_on_paid = shop.on_paid
_old_give_trial = panel.give_trial
_orig_notify = shop.notify_owner

G.setdefault("people", {})
NOTIFIED = set()


def apply_name(new):
    old = m.BOT_NAME
    if new == old:
        return

    def rep(s):
        return s.replace(old, new) if isinstance(s, str) else s

    for mod in list(sys.modules.values()):
        try:
            if getattr(mod, "BOT_NAME", None) == old:
                mod.BOT_NAME = new
        except Exception:
            pass
    m.PV_DEFAULT[0] = ("pv_add", f"➕ افزودن {new} به گروه")
    m.START_TEXT = rep(m.START_TEXT)
    G["start_text"] = rep(G.get("start_text", ""))
    if "shop_welcome" in G:
        G["shop_welcome"] = rep(G["shop_welcome"])
    shop.WELCOME = rep(shop.WELCOME)
    G["labels"] = {k: rep(v) for k, v in G["labels"].items()}
    for lst in G["btns"].values():
        for c in lst:
            c["text"] = rep(c["text"])
            if c.get("kind") == "text":
                c["val"] = rep(c["val"])
    save()


def remember_person(u):
    info = {"name": u.full_name or "", "username": u.username or ""}
    if G["people"].get(str(u.id)) != info:
        G["people"][str(u.id)] = info
        save()


def who(uid):
    p = G["people"].get(str(uid), {})
    name = p.get("name") or "—"
    uname = p.get("username")
    return f"🆔 آیدی عددی: {uid}\nیوزرنیم: {'@' + uname if uname else 'ندارد'}\nنام: {name}"


async def notify_owner(context, text):
    if text.startswith("💰 خرید جدید") or text.startswith("🎁 تست رایگان"):
        return
    await _orig_notify(context, text)


async def handle_pv(update, context):
    if update.effective_user is not None:
        remember_person(update.effective_user)
    await _old_handle_pv(update, context)


async def on_shop(update, context):
    q = update.callback_query
    if q is not None:
        remember_person(q.from_user)
    await _old_on_shop(update, context)


async def on_paid(update, context):
    user = update.effective_user
    if user is not None:
        remember_person(user)
    await _old_on_paid(update, context)
    sp = update.effective_message.successful_payment
    if sp is None or user is None:
        return
    charge = sp.telegram_payment_charge_id
    if charge in NOTIFIED:
        return
    NOTIFIED.add(charge)
    if (sp.invoice_payload or "").startswith("test:"):
        await _orig_notify(context, f"🧪 پرداخت تست انجام شد\n\n{who(user.id)}")
        return
    p = next((x for x in reversed(G["payments"]) if x.get("charge") == charge), None)
    if p and not p.get("flag"):
        s = G["subs"].get(str(user.id), {})
        await _orig_notify(
            context,
            f"💰 خرید جدید\n\n{who(user.id)}\nپلن: {p['days']} روز\nمبلغ: {p['stars']} ⭐\n"
            f"انقضا: {shop.fmt_ts(s.get('exp', 0))}",
        )


async def give_trial(context, chat_id, uid, plan):
    was = uid in G["trials"]
    await _old_give_trial(context, chat_id, uid, plan)
    if not was and uid in G["trials"]:
        await _orig_notify(context, f"🎁 تست رایگان فعال شد\n\n{who(uid)}\nمدت: {plan['days']} روز")


async def owner_cmd(update, context, cmd, args):
    msg = update.effective_message
    if cmd == "setname":
        name = " ".join(args).strip()
        if not name:
            await msg.reply_text(f"نام فعلی: {m.BOT_NAME}\nمثال: /setname Giftora")
            return
        apply_name(name)
        G["bot_name"] = name
        save()
        await msg.reply_text(f"✅ نام ربات به «{name}» تغییر کرد.")
        return
    await _old_owner_cmd(update, context, cmd, args)


shop.notify_owner = notify_owner
panel.notify_owner = notify_owner
shop.on_paid = on_paid
shop.on_shop = on_shop
panel.give_trial = give_trial
m.handle_pv = handle_pv
m.owner_cmd = owner_cmd
m.OWNER_CMDS.add("setname")

apply_name(G.get("bot_name") or getattr(config, "BOT_NAME", None) or "Giftora")
G["bot_name"] = m.BOT_NAME
save()

if __name__ == "__main__":
    m.main()


#END
