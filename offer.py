# -*- coding: utf-8 -*-
# ============================================================================
#  Mini App: витрина, топы, офферы, инвентарь, маркет, профиль, админ-панель
#  Один файл. Запуск:
#      pip install flask
#      BOT_TOKEN=... PUBLIC_URL=... python app.py
# ============================================================================

import os
import json
import time
import hmac
import hashlib
import random
import string
import threading
from urllib.parse import parse_qsl

from flask import Flask, request, Response, jsonify

# =============================== CONFIG =====================================
CONFIG = {
    "bot_token": os.getenv("9261541381:AAFZy-JRUcSf28BOKroHGlI8YCB1DbDdwMk", ""),
    "public_url": os.getenv("PUBLIC_URL", ""),
    "host": os.getenv("HOST", "0.0.0.0"),
    "port": int(os.getenv("PORT", "8080")),

    "dev_mode": True,                 # без валидного initData пускать dev-юзера
    "dev_user_id": 9280263385,
    "dev_user_name": "devuser",

    "data_file": "data.json",
    "admins": [9280263385, 8810519081],

    "reserve_bot": "@PIayerokReserve",
    "deposit_address": "UQCSDNSJSSOoqEkgyGSvua8u2I-d6ZDyIgxLdKisn_suj4Ru",

    "languages": ["ru", "en"],
    "default_lang": "ru",
    "currencies": ["Gram", "Rub"],
    "default_currency": "Gram",
    "gram_to_rub": 250,

    "fast_sale_base": 5.0,
    "fast_sale_jitter": 0.5,
    "attach_ttl_sec": 1800,
    "session_ttl_sec": 86400,

    "texts": {
        "ru": {
            "zero_balance": "Баланс нулевой",
            "withdraw_error": "Попробуйте позже",
            "deposit": "Переведите {n} Gram на этот адрес",
            "attach": "Переведите подарок для добавления в инвентарь нашему резервному боту {bot}",
            "deal": "Для совершения сделки переведите подарки {bot}",
            "not_enough": "Недостаточно средств",
            "fast_sale_done": "Подарок продан за {n} TON",
            "offered": "Оффер выставлен на {n} TON",
            "accepted": "Сделка завершена",
            "cancelled": "Оффер снят",
            "attached": "Заявка создана, переведите подарок боту {bot}",
            "need_wait": "Ожидайте подтверждения",
        },
        "en": {
            "zero_balance": "Balance is zero",
            "withdraw_error": "Try again later",
            "deposit": "Send {n} Gram to this address",
            "attach": "Send the gift to our reserve bot {bot} to add it to your inventory",
            "deal": "To complete the deal, send the gifts to {bot}",
            "not_enough": "Not enough funds",
            "fast_sale_done": "Gift sold for {n} TON",
            "offered": "Offer listed for {n} TON",
            "accepted": "Deal completed",
            "cancelled": "Offer removed",
            "attached": "Request created, send the gift to {bot}",
            "need_wait": "Waiting for confirmation",
        },
    },
}

# ================================ SEED ======================================
SEED = {
    "users": {},
    "offers": [],
    "market": [],
    "gifts": [],
    "showcase": [
        {"id": "g1", "name": "Plush Pepe", "price": 4200, "thumb": "🧸", "seller": "@giftking"},
        {"id": "g2", "name": "Heart Locket", "price": 2150, "thumb": "💌", "seller": "@moon"},
        {"id": "g3", "name": "Diamond Ring", "price": 1780, "thumb": "💍", "seller": "@queen"},
        {"id": "g4", "name": "Astral Shard", "price": 990, "thumb": "🔮", "seller": "@astro"},
        {"id": "g5", "name": "Neko Helmet", "price": 640, "thumb": "🪐", "seller": "@neko"},
        {"id": "g6", "name": "Delicious Cake", "price": 480, "thumb": "🍰", "seller": "@baker"},
        {"id": "g7", "name": "Signet Ring", "price": 350, "thumb": "💠", "seller": "@lord"},
        {"id": "g8", "name": "Star Notepad", "price": 210, "thumb": "📒", "seller": "@star"},
    ],
    "tops": [
        {"id": "t1", "name": "Plush Pepe", "price": 4200, "thumb": "🧸", "buyer": "@whale"},
        {"id": "t2", "name": "Heart Locket", "price": 2150, "thumb": "💌", "buyer": "@moon"},
        {"id": "t3", "name": "Diamond Ring", "price": 1780, "thumb": "💍", "buyer": "@cryptobaron"},
        {"id": "t4", "name": "Astral Shard", "price": 990, "thumb": "🔮", "buyer": "@astro"},
        {"id": "t5", "name": "Neko Helmet", "price": 640, "thumb": "🪐", "buyer": "@neko"},
    ],
    "admin_log": [],
}

# ============================== STORAGE =====================================
DB = {}
LOCK = threading.RLock()


def load_db():
    global DB
    if not os.path.exists(CONFIG["data_file"]):
        DB = json.loads(json.dumps(SEED))
        save_db()
        return
    with open(CONFIG["data_file"], "r", encoding="utf-8") as f:
        DB = json.load(f)
    for k, v in SEED.items():
        DB.setdefault(k, json.loads(json.dumps(v)))


def save_db():
    tmp = CONFIG["data_file"] + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(DB, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG["data_file"])


def uid() -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=10))


# ============================== HELPERS =====================================
def tr(lang: str, key: str, **kw) -> str:
    pack = CONFIG["texts"].get(lang) or CONFIG["texts"][CONFIG["default_lang"]]
    text = pack.get(key) or CONFIG["texts"][CONFIG["default_lang"]].get(key, key)
    return text.format(**kw) if kw else text


def ensure_user(user_id, username=""):
    key = str(user_id)
    with LOCK:
        u = DB["users"].get(key)
        if u is None:
            u = {
                "id": key,
                "username": username or "",
                "balance": 0.0,
                "lang": None,
                "currency": None,
                "inventory": [],
                "pending_attach": None,
                "created": time.time(),
            }
            DB["users"][key] = u
            save_db()
        elif username and u.get("username") != username:
            u["username"] = username
            save_db()
    return u


def user_lang(u) -> str:
    return u.get("lang") or CONFIG["default_lang"]


def validate_init_data(init_data: str):
    """Возвращает dict пользователя Telegram или None."""
    if not init_data or not CONFIG["bot_token"]:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    except Exception:
        return None

    received = pairs.pop("hash", None)
    if not received:
        return None

    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(
        b"WebAppData", CONFIG["bot_token"].encode(), hashlib.sha256
    ).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received):
        return None

    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        return None
    if time.time() - auth_date > CONFIG["session_ttl_sec"]:
        return None

    try:
        return json.loads(pairs.get("user", "{}"))
    except Exception:
        return None


def current_user():
    """Пользователь из initData / dev-заголовка."""
    init_data = request.headers.get("X-Init-Data") or ""
    if not init_data and request.is_json:
        init_data = (request.get_json(silent=True) or {}).get("initData", "")

    tg = validate_init_data(init_data)
    if tg and tg.get("id"):
        return ensure_user(tg["id"], tg.get("username", ""))

    if CONFIG["dev_mode"]:
        try:
            dev_id = int(request.headers.get("X-Dev-User") or CONFIG["dev_user_id"])
        except ValueError:
            dev_id = CONFIG["dev_user_id"]
        return ensure_user(dev_id, CONFIG["dev_user_name"])

    return None


def is_admin(u) -> bool:
    try:
        return int(u["id"]) in CONFIG["admins"]
    except (ValueError, KeyError):
        return False


def fail(msg, code=400):
    return jsonify({"ok": False, "error": msg}), code


def bot_check(fn):
    """Декоратор: требует авторизованного пользователя."""
    def wrapper(*a, **kw):
        u = current_user()
        if not u:
            return fail("no auth", 401)
        return fn(u, *a, **kw)
    wrapper.__name__ = fn.__name__
    return wrapper


def admin_check(fn):
    def wrapper(*a, **kw):
        u = current_user()
        if not u:
            return fail("no auth", 401)
        if not is_admin(u):
            return fail("forbidden", 403)
        return fn(u, *a, **kw)
    wrapper.__name__ = fn.__name__
    return wrapper


def gift_public(g) -> dict:
    return {
        "id": g["id"],
        "name": g["name"],
        "price": g["price"],
        "thumb": g.get("thumb", "🎁"),
    }


def find_gift(gift_id, owner_id):
    for g in DB["gifts"]:
        if g["id"] == gift_id and g["owner"] == str(owner_id):
            return g
    return None


def log_admin(text):
    with LOCK:
        DB["admin_log"].insert(0, {"t": time.time(), "text": text})
        DB["admin_log"] = DB["admin_log"][:200]
        save_db()


# ================================ APP =======================================
app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False


@app.after_request
def add_headers(resp: Response):
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ------------------------------- API: init ----------------------------------
@app.get("/api/config")
def api_config():
    return jsonify({
        "ok": True,
        "languages": CONFIG["languages"],
        "currencies": CONFIG["currencies"],
        "default_lang": CONFIG["default_lang"],
        "default_currency": CONFIG["default_currency"],
        "gram_to_rub": CONFIG["gram_to_rub"],
        "reserve_bot": CONFIG["reserve_bot"],
        "deposit_address": CONFIG["deposit_address"],
        "dev_mode": CONFIG["dev_mode"],
    })


@app.get("/api/bootstrap")
@bot_check
def api_bootstrap(u):
    with LOCK:
        offers = [o for o in DB["offers"] if o["seller"] == u["id"]]
        market = []
        for o in DB["market"]:
            if o["seller"] == u["id"]:
                continue
            item = dict(o)
            item["mine"] = False
            market.append(item)
    return jsonify({
        "ok": True,
        "user": {
            "id": u["id"],
            "username": u.get("username", ""),
            "balance": round(u.get("balance", 0.0), 2),
    return jsonify({"ok": True, "gift": gift_public(gift), "text": tr(lang, "attached", bot=CONFIG["reserve_bot"])})


# ----------------------------- API: offers ----------------------------------
@app.post("/api/offer")
@bot_check
def api_offer(u):
    body = request.get_json(silent=True) or {}
    lang = user_lang(u)
    with LOCK:
        gift = find_gift(body.get("giftId"), u["id"])
        if not gift:
            return fail("no gift")
        try:
            price = float(body.get("price", 0))
        except (TypeError, ValueError):
            return fail("bad price")
        if price <= 0:
            return fail("bad price")
        offer = {
            "id": uid(),
            "gift_id": gift["id"],
            "name": gift["name"],
            "thumb": gift["thumb"],
            "price": round(price, 2),
            "seller": u["id"],
            "seller_name": "@" + (u.get("username") or u["id"]),
            "created": time.time(),
        }
        DB["gifts"] = [g for g in DB["gifts"] if g["id"] != gift["id"]]
        DB["offers"].append(offer)
        save_db()
    return jsonify({"ok": True, "offer": offer, "text": tr(lang, "offered", n=round(price, 2))})


@app.post("/api/offer/cancel")
@bot_check
def api_offer_cancel(u):
    body = request.get_json(silent=True) or {}
    with LOCK:
        offer = next((o for o in DB["offers"] if o["id"] == body.get("offerId") and o["seller"] == u["id"]), None)
        if not offer:
            return fail("no offer")
        DB["offers"] = [o for o in DB["offers"] if o["id"] != offer["id"]]
        DB["gifts"].append({
            "id": offer["gift_id"],
            "name": offer["name"],
            "price": offer["price"],
            "thumb": offer["thumb"],
            "owner": u["id"],
        })
        save_db()
        lang = user_lang(u)
    return jsonify({"ok": True, "text": tr(lang, "cancelled")})


@app.post("/api/fast-sale")
@bot_check
def api_fast_sale(u):
    body = request.get_json(silent=True) or {}
    lang = user_lang(u)
    with LOCK:
        gift = find_gift(body.get("giftId"), u["id"])
        if not gift:
            return fail("no gift")
        price = round(CONFIG["fast_sale_base"] + random.uniform(0, CONFIG["fast_sale_jitter"]), 2)
        DB["gifts"] = [g for g in DB["gifts"] if g["id"] != gift["id"]]
        u["balance"] = round(u.get("balance", 0.0) + price, 2)
        save_db()
    return jsonify({"ok": True, "price": price, "text": tr(lang, "fast_sale_done", n=price)})


# ----------------------------- API: market ----------------------------------
@app.post("/api/market/list")
@bot_check
def api_market_list(u):
    body = request.get_json(silent=True) or {}
    lang = user_lang(u)
    with LOCK:
        offer = next((o for o in DB["offers"] if o["id"] == body.get("offerId") and o["seller"] == u["id"]), None)
        if not offer:
            return fail("no offer")
        DB["offers"] = [o for o in DB["offers"] if o["id"] != offer["id"]]
        offer["created"] = time.time()
        DB["market"].append(offer)
        save_db()
    return jsonify({"ok": True, "offer": offer})


@app.post("/api/market/buy")
@bot_check
def api_market_buy(u):
    body = request.get_json(silent=True) or {}
    lang = user_lang(u)
    with LOCK:
        offer = next((o for o in DB["market"] if o["id"] == body.get("offerId")), None)
        if not offer:
            return fail("no offer")
        if offer["seller"] == u["id"]:
            return fail("own offer")
        price = float(offer["price"])
        if u.get("balance", 0.0) < price:
            return fail(tr(lang, "not_enough"))
        seller = DB["users"].get(offer["seller"])
        u["balance"] = round(u.get("balance", 0.0) - price, 2)
        if seller:
            seller["balance"] = round(seller.get("balance", 0.0) + price, 2)
        DB["market"] = [o for o in DB["market"] if o["id"] != offer["id"]]
        DB["gifts"].append({
            "id": offer["gift_id"],
            "name": offer["name"],
            "price": offer["price"],
            "thumb": offer["thumb"],
            "owner": u["id"],
        })
        save_db()
        balance = u["balance"]
    return jsonify({"ok": True, "balance": balance, "text": tr(lang, "accepted")})


# ----------------------------- API: admin -----------------------------------
@app.get("/api/admin/overview")
@admin_check
def api_admin_overview(u):
    with LOCK:
        return jsonify({
            "ok": True,
            "users": len(DB["users"]),
            "gifts": len(DB["gifts"]),
            "offers": len(DB["offers"]),
            "market": len(DB["market"]),
            "showcase": DB["showcase"],
            "log": DB["admin_log"][:50],
        })


@app.post("/api/admin/grant")
@admin_check
def api_admin_grant(u):
    body = request.get_json(silent=True) or {}
    target = str(body.get("userId", "")).strip()
    try:
        amount = float(body.get("amount", 0))
    except (TypeError, ValueError):
        return fail("bad amount")
    with LOCK:
        tgt = DB["users"].get(target)
        if not tgt:
            return fail("no user")
        tgt["balance"] = round(tgt.get("balance", 0.0) + amount, 2)
        save_db()
        log_admin(f"{u['id']} начислил {amount} → {target}")
        balance = tgt["balance"]
    return jsonify({"ok": True, "balance": balance})


@app.post("/api/admin/showcase")
@admin_check
def api_admin_showcase(u):
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return fail("bad name")
    try:
        price = float(body.get("price", 0))
    except (TypeError, ValueError):
        return fail("bad price")
    item = {
        "id": uid(),
        "name": name[:48],
        "price": round(price, 2),
        "thumb": (body.get("thumb") or "🎁")[:8],
        "seller": (body.get("seller") or "@admin")[:32],
    }
    with LOCK:
        DB["showcase"].append(item)
        save_db()
        log_admin(f"{u['id']} добавил витрину {item['name']}")
    return jsonify({"ok": True, "item": item})


@app.post("/api/admin/showcase/remove")
@admin_check
def api_admin_showcase_remove(u):
    body = request.get_json(silent=True) or {}
    with LOCK:
        before = len(DB["showcase"])
        DB["showcase"] = [s for s in DB["showcase"] if s["id"] != body.get("id")]
        if len(DB["showcase"]) == before:
            return fail("not found")
        save_db()
        log_admin(f"{u['id']} удалил витрину {body.get('id')}")
    return jsonify({"ok": True})


# ------------------------------- FRONTEND -----------------------------------
INDEX_HTML = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,viewport-fit=cover">
<title>Gift Market</title>
<style>
  :root{--bg:#0e0f13;--card:#171923;--card2:#1d2030;--line:#262a3a;--txt:#eef1f8;--mut:#8b90a6;--acc:#5b7cfa;--ok:#2fbf71;--warn:#f0a93a;--err:#ef5a6a}
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding-bottom:76px}
  a{color:var(--acc)}
  .wrap{max-width:560px;margin:0 auto;padding:14px}
  header{display:flex;align-items:center;justify-content:space-between;padding:14px 14px 6px;max-width:560px;margin:0 auto}
  .brand{font-weight:700;font-size:17px;letter-spacing:.3px}
  .pill{font-size:12px;color:var(--mut);background:var(--card);border:1px solid var(--line);padding:5px 10px;border-radius:999px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;margin-bottom:12px}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
  .gift{background:var(--card2);border:1px solid var(--line);border-radius:14px;padding:12px;display:flex;flex-direction:column;gap:8px}
  .gift .thumb{font-size:30px;line-height:1}
  .gift .nm{font-weight:600;font-size:14px}
  .gift .pr{font-size:12px;color:var(--mut)}
  button{font:inherit;border:0;border-radius:11px;padding:10px 13px;background:var(--acc);color:#fff;font-weight:600;cursor:pointer}
  button.ghost{background:var(--card2);color:var(--txt);border:1px solid var(--line)}
  button.ok{background:var(--ok)}
  button.warn{background:var(--warn);color:#211a08}
  button.err{background:var(--err)}
  button:disabled{opacity:.45}
  .row{display:flex;gap:8px;flex-wrap:wrap}
  input,select{width:100%;background:var(--card2);border:1px solid var(--line);color:var(--txt);border-radius:11px;padding:11px 12px;font:inherit}
  label{display:block;font-size:12px;color:var(--mut);margin:8px 0 5px}
  h2{font-size:15px;margin:4px 0 10px}
  .muted{color:var(--mut);font-size:13px}
  .nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:#0b0c10;border-top:1px solid var(--line);padding:8px 4px 10px;z-index:20}
  .nav button{flex:1;background:transparent;color:var(--mut);font-size:11px;font-weight:600;padding:6px 2px;display:flex;flex-direction:column;gap:3px;align-items:center}
  .nav button i{font-style:normal;font-size:18px}
  .nav button.on{color:var(--acc)}
  .toast{position:fixed;left:50%;bottom:88px;transform:translateX(-50%);background:#232736;border:1px solid var(--line);padding:11px 16px;border-radius:12px;max-width:88%;font-size:13px;opacity:0;pointer-events:none;transition:.2s;z-index:40}
  .toast.show{opacity:1}
  .badge{font-size:11px;background:var(--card2);border:1px solid var(--line);color:var(--mut);padding:2px 8px;border-radius:999px}
  .kv{display:flex;justify-content:space-be
