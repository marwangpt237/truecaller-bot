"""Truecaller Telegram Bot — RapidAPI-powered phone lookup."""
import os, time, logging, requests
from threading import Thread
from datetime import datetime
import telebot
from flask import Flask, jsonify

BOT_TOKEN = os.getenv("BOT_TOKEN", "8591231910:AAGrdcbHGNuRh2JnV5qyBgd4zznE9kmjFLY")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "d07fab1250mshc9767ae002ca827p1e76a6jsn32e608140359")
RAPIDAPI_HOST = "truecaller-data2.p.rapidapi.com"
PORT = int(os.getenv("PORT", 8080))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("truecaller-bot")

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)
stats = {"searches": 0, "users": set(), "started_at": datetime.now()}

def lookup_number(phone_number: str) -> dict:
    clean = phone_number.strip().replace("+", "").replace(" ", "").replace("-", "")
    if not clean.isdigit() or len(clean) < 7:
        return {"error": "invalid"}
    url = f"https://{RAPIDAPI_HOST}/search/{clean}"
    headers = {"x-rapidapi-key": RAPIDAPI_KEY, "x-rapidapi-host": RAPIDAPI_HOST, "Content-Type": "application/json"}
    try:
        r = requests.get(url, headers=headers, timeout=12)
        if r.status_code == 429:
            return {"error": "rate_limited"}
        if r.status_code != 200:
            return {"error": f"http_{r.status_code}"}
        data = r.json()
        if data.get("error") != 0:
            return {"error": f"api_error_{data.get('error')}"}
        d = data.get("data", {})
        return {
            "name": d.get("basicInfo", {}).get("name", {}).get("fullName") or "Unknown",
            "alt_name": d.get("basicInfo", {}).get("name", {}).get("altName") or "",
            "gender": d.get("basicInfo", {}).get("gender") or "",
            "carrier": d.get("phoneInfo", {}).get("carrier") or "Unknown",
            "country": d.get("addressInfo", {}).get("countryCode") or "Unknown",
            "city": d.get("addressInfo", {}).get("city") or "",
            "number_type": d.get("phoneInfo", {}).get("numberType") or "Unknown",
            "national_format": d.get("phoneInfo", {}).get("nationalFormat") or "",
            "email": (d.get("internetInfo", {}) or {}).get("email", {}).get("id"),
            "spam_score": (d.get("spamInfo", {}) or {}).get("spamScore", 0),
            "badges": d.get("badges", []),
            "image": d.get("basicInfo", {}).get("image") or "",
            "score": d.get("score", 0),
        }
    except requests.Timeout:
        return {"error": "timeout"}
    except Exception as e:
        logger.error(f"Lookup error: {e}")
        return {"error": str(e)[:100]}

@bot.message_handler(commands=["start", "help"])
def send_welcome(message):
    stats["users"].add(message.chat.id)
    bot.reply_to(message, "📞 *Truecaller Lookup Bot*\n\nSend any phone number with country code:\n`+213792431470`\n`+919912345678`\n`+14051234567`\n\n⚡ Name, carrier, location, email, spam score — live!", parse_mode="Markdown")

@bot.message_handler(commands=["stats"])
def send_stats(message):
    uptime = datetime.now() - stats["started_at"]
    bot.reply_to(message, f"📊 *Stats*\n👥 Users: {len(stats['users'])}\n🔍 Searches: {stats['searches']}\n⏱ Uptime: {uptime}\n🔑 API: RapidAPI (5/day free)", parse_mode="Markdown")

@bot.message_handler(func=lambda msg: True)
def handle_message(message):
    number = message.text.strip()
    stats["searches"] += 1
    stats["users"].add(message.chat.id)
    clean = number.replace("+", "").replace(" ", "").replace("-", "")
    if not clean.isdigit() or len(clean) < 7:
        bot.reply_to(message, "⚠️ Send a valid number like `+213792431470`", parse_mode="Markdown")
        return
    status_msg = bot.reply_to(message, "🔍 Searching Truecaller...")
    result = lookup_number(number)
    err = result.get("error")
    if err:
        msgs = {"rate_limited": "🚫 Rate limit (5/day free). Try tomorrow.", "timeout": "⏱ Timed out. Try again.", "not_found": "🔍 Not found.", "invalid": "⚠️ Invalid number."}
        bot.edit_message_text(msgs.get(err, f"⚠️ Error: `{err}`"), chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="Markdown")
        return
    badges = {"gold": "🥇", "premium": "⭐", "user": "👤", "verified": "✅"}
    bs = " ".join(badges.get(b, b) for b in result.get("badges", []))
    reply = f"🔍 *Live Truecaller Result*\n\n📱 `{number}`\n👤 *{result['name']}*"
    if result.get("alt_name"): reply += f"\n📝 {result['alt_name']}"
    if result.get("gender"): reply += f"\n⚧ {result['gender']}"
    if bs: reply += f"\n🏅 {bs}"
    reply += f"\n📶 *{result['carrier']}*"
    reply += f"\n📍 {result['country']}" + (f", {result['city']}" if result.get("city") else "")
    if result.get("email"): reply += f"\n📧 `{result['email']}`"
    reply += f"\n📞 {result['number_type']} | `{result.get('national_format', '')}`"
    reply += f"\n⚠️ Spam: {result['spam_score']}/100 | Trust: {int(result['score']*100)}%"
    if result.get("image"):
        try:
            bot.send_photo(message.chat.id, result["image"], caption=reply, parse_mode="Markdown")
            bot.delete_message(message.chat.id, status_msg.message_id)
            return
        except: pass
    bot.edit_message_text(reply, chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="Markdown")

@app.route("/")
def health():
    return jsonify({"status":"running","bot":"@Sakcd_bot","searches":stats["searches"],"users":len(stats["users"]),"uptime":(datetime.now()-stats["started_at"]).total_seconds()})

if __name__ == "__main__":
    logger.info("Starting Truecaller Telegram Bot...")
    try: bot.remove_webhook()
    except: pass
    Thread(target=lambda: app.run(host="0.0.0.0", port=PORT, debug=False), daemon=True).start()
    logger.info(f"Health server on :{PORT}")
    while True:
        try: bot.infinity_polling(timeout=20, long_polling_timeout=30)
        except Exception as e:
            logger.error(f"Polling error: {e}")
            time.sleep(5)
