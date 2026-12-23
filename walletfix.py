import extras
import wallet
import shop
import main as m
from main import *

_old_balance = wallet.star_balance


async def star_balance(bot):
    val = await _old_balance(bot)
    return val if val else None


def since_last():
    done = [w for w in G["withdrawals"] if w["ok"]]
    t0 = done[-1]["ts"] if done else 0
    return sum(
        p["stars"] for p in G["payments"] if p.get("stars") and not p.get("flag") and p["ts"] > t0
    )


async def wallet_text(bot):
    bal = await star_balance(bot)
    good = [p for p in G["payments"] if p.get("stars") and not p.get("flag")]
    done = [w for w in G["withdrawals"] if w["ok"]]
    last = shop.fmt_ts(done[-1]["ts"]) if done else "ندارد"
    return (
        "💰 استارز ربات\n\n"
        f"موجودی گزارش‌شده توسط کوارک: {bal if bal else 'نامشخص (کوارک موجودی را به ربات نمی‌دهد)'}"
        f"{' ⭐' if bal else ''}\n"
        f"دریافتی ثبت‌شده از آخرین برداشت (تخمین): {since_last()} ⭐\n"
        f"مجموع دریافتی ثبت‌شده در ربات: {sum(p['stars'] for p in good)} ⭐ ({len(good)} خرید)\n"
        f"برداشت‌های موفق: {len(done)} | آخرین: {last}\n"
        f"برداشت خودکار روزانه (۰۴:۰۰): {'روشن' if G['auto_wallet'] else 'خاموش'}\n\n"
        "⚠️ برداشت، کل موجودی را منتقل می‌کند و قابل بازگشت نیست."
    )


async def wallet_loop(app):
    while True:
        await asyncio.sleep(60)
        try:
            ir = datetime.now(timezone(timedelta(minutes=210)))
            day = ir.strftime("%Y-%m-%d")
            if G.get("auto_wallet") and ir.strftime("%H:%M") == "04:00" and G.get("last_wallet_day") != day:
                G["last_wallet_day"] = day
                save()
                if since_last() <= 0:
                    continue
                ok, status, body = await wallet.withdraw()
                await app.bot.send_message(OWNER_ID, f"🤖 برداشت خودکار {'✅' if ok else '❌'}\n{status}\n{body}")
        except Exception as e:
            logging.warning("wallet loop: %s", wallet.scrub(e)[:100])


wallet.star_balance = star_balance
wallet.wallet_text = wallet_text
wallet.wallet_loop = wallet_loop

if __name__ == "__main__":
    m.main()


#END
