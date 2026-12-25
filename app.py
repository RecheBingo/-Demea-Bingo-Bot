import os
import time
import random
import threading
from flask import Flask, request, jsonify
import telebot
from telebot import types

BOT_TOKEN ="9093621563:AAGCdx_rt4Pe7mZnLRp5xjwNcd5cU51lOa8"
ADMIN_ID = 7253155766
WEBAPP_URL = "https://rechebingo.github.io/-Demea-Bingo-Bot/"

bot = telebot.TeleBot("9093621563:AAGCdx_rt4Pe7mZnLRp5xjwNcd5cU51lOa8")
app = Flask(__name__)

# --- CORS headers for GitHub Pages Mini App ---
@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

# --- In-memory game state ---
state_lock = threading.Lock()
game_state = {
    "status": "waiting",          # waiting | running
    "derash": 0,
    "players": 0,
    "countdown": 5,
    "current_number": None,
    "called_numbers": [],
    "pool": list(range(1, 76)),
    "selected_cartelas": {},      # str(user_id): cartela_id
    "balances": {},               # str(user_id): float
    "round_id": 1,
}

def generate_cartela(cartela_id: int):
    rng = random.Random(cartela_id * 9973)
    ranges = [
        list(range(1, 16)),
        list(range(16, 31)),
        list(range(31, 46)),
        list(range(46, 61)),
        list(range(61, 76)),
    ]
    cols = [rng.sample(col, 5) for col in ranges]
    grid = []
    for r in range(5):
        row = []
        for c in range(5):
            if r == 2 and c == 2:
                row.append("FREE")
            else:
                row.append(cols[c][r])
        grid.append(row)
    return grid

def reset_round_locked():
    game_state["status"] = "waiting"
    game_state["countdown"] = 5
    game_state["current_number"] = None
    game_state["called_numbers"] = []
    game_state["pool"] = list(range(1, 76))
    game_state["selected_cartelas"] = {}
    game_state["players"] = 0
    game_state["derash"] = 0
    game_state["round_id"] += 1

def bingo_loop():
    while True:
        try:
            time.sleep(1)
            with state_lock:
                if game_state["status"] != "running":
                    continue

                if game_state["countdown"] > 0:
                    game_state["countdown"] -= 1
                    continue

                if not game_state["pool"]:
                    reset_round_locked()
                    continue

                num = game_state["pool"].pop(random.randrange(len(game_state["pool"])))
                game_state["current_number"] = num
                game_state["called_numbers"].append(num)
                game_state["countdown"] = 5
        except Exception as e:
            print("BINGO LOOP ERROR:", e, flush=True)
            time.sleep(2)

# --- Flask API endpoints ---
@app.route("/api/state", methods=["GET", "OPTIONS"])
def api_state():
    if request.method == "OPTIONS":
        return ("", 204)
    with state_lock:
        return jsonify({
            "ok": True,
            "round_id": game_state["round_id"],
            "status": game_state["status"],
            "derash": game_state["derash"],
            "players": game_state["players"],
            "countdown": game_state["countdown"],
            "current_number": game_state["current_number"],
            "called_numbers": game_state["called_numbers"],
        })

@app.route("/api/cartela/<int:cartela_id>", methods=["GET", "OPTIONS"])
def api_cartela(cartela_id):
    if request.method == "OPTIONS":
        return ("", 204)
    if cartela_id < 1 or cartela_id > 500:
        return jsonify({"ok": False, "error": "Invalid cartela_id"}), 400
    return jsonify({"ok": True, "cartela_id": cartela_id, "grid": generate_cartela(cartela_id)})

@app.route("/api/select-cartela", methods=["POST", "OPTIONS"])
def api_select_cartela():
    if request.method == "OPTIONS":
        return ("", 204)
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "guest"))
    cartela_id = int(data.get("cartela_id", 1))
    stake = float(data.get("stake", 10))

    with state_lock:
        if user_id not in game_state["selected_cartelas"]:
            game_state["players"] += 1
            game_state["derash"] += stake
        game_state["selected_cartelas"][user_id] = cartela_id
        if game_state["players"] >= 1 and game_state["status"] == "waiting":
            game_state["status"] = "running"
            game_state["countdown"] = 3

        return jsonify({
            "ok": True,
            "cartela_id": cartela_id,
            "grid": generate_cartela(cartela_id),
            "derash": game_state["derash"],
            "players": game_state["players"],
            "status": game_state["status"],
        })

@app.route("/api/claim-bingo", methods=["POST", "OPTIONS"])
def api_claim_bingo():
    if request.method == "OPTIONS":
        return ("", 204)
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id", "guest")
    username = data.get("username", "Unknown")
    cartela_id = data.get("cartela_id", 1)

    with state_lock:
        called = set(game_state["called_numbers"])
        grid = generate_cartela(int(cartela_id))
        marked = [[(cell == "FREE" or cell in called) for cell in row] for row in grid]

        won = False
        for i in range(5):
            if all(marked[i]) or all(marked[r][i] for r in range(5)):
                won = True
        if all(marked[i][i] for i in range(5)) or all(marked[i][4 - i] for i in range(5)):
            won = True

        prize = game_state["derash"]
        if won:
            reset_round_locked()

    if won and ADMIN_ID:
        try:
            bot.send_message(
                ADMIN_ID,
                f"🏆 BINGO! User: @{username} ({user_id}), Cartela #{cartela_id}, Prize: {prize} ETB"
            )
        except Exception as e:
            print("ADMIN NOTIFY ERROR:", e, flush=True)

    return jsonify({"ok": True, "won": won, "prize": prize if won else 0})

# --- Telegram Bot handlers ---
def main_menu_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    web_app = types.WebAppInfo(url=WEBAPP_URL)
    kb.row(types.KeyboardButton("🎮 Demea Bingo ክፈት", web_app=web_app))
    kb.row(types.KeyboardButton("💰 ቀሪ ሂሳብ"), types.KeyboardButton("📊 የጨዋታ ሁኔታ"))
    kb.row(types.KeyboardButton("📥 ገንዘብ አስገባ"), types.KeyboardButton("📤 ገንዘብ አውጣ"))
    return kb

@bot.message_handler(commands=["start"])
def cmd_start(message):
    uid = str(message.from_user.id)
    with state_lock:
        game_state["balances"].setdefault(uid, 0.0)
    bot.send_message(
        message.chat.id,
        "እንኳን ወደ Demea Bingo በደህና መጡ! ከታች ያለውን ቁልፍ ተጭነው ይጫወቱ።",
        reply_markup=main_menu_keyboard(),
    )

@bot.message_handler(commands=["help"])
def cmd_help(message):
    bot.send_message(
        message.chat.id,
        "/start - Mini App ክፈት\n/balance - ቀሪ ሂሳብ እይ\n/bingo - የጨዋታ ሁኔታ\n/deposit - ገንዘብ ማስገቢያ\n/withdraw - ገንዘብ ማውጫ",
    )

@bot.message_handler(commands=["balance"])
@bot.message_handler(func=lambda m: m.text == "💰 ቀሪ ሂሳብ")
def cmd_balance(message):
    uid = str(message.from_user.id)
    with state_lock:
        bal = game_state["balances"].get(uid, 0.0)
    bot.send_message(message.chat.id, f"💰 ቀሪ ሂሳብዎ: {bal:.2f} ETB")

@bot.message_handler(commands=["bingo"])
@bot.message_handler(func=lambda m: m.text == "📊 የጨዋታ ሁኔታ")
def cmd_bingo_status(message):
    with state_lock:
        msg = (
            f"🎲 Round #{game_state['round_id']} ({game_state['status']})\n"
            f"💵 ደራሽ: {game_state['derash']} ETB\n"
            f"👥 ተጫዋቾች: {game_state['players']}\n"
            f"📢 የተጠራ ቁጥር: {game_state['current_number'] or '--'}"
        )
    bot.send_message(message.chat.id, msg)

@bot.message_handler(commands=["deposit"])
@bot.message_handler(func=lambda m: m.text == "📥 ገንዘብ አስገባ")
def cmd_deposit(message):
    bot.send_message(
        message.chat.id,
        "📥 የ Telebirr ወይም CBE Birr የክፍያ ማረጋገጫ (TX ID / መልዕክት) እዚህ ይላኩ።",
    )

@bot.message_handler(commands=["withdraw"])
@bot.message_handler(func=lambda m: m.text == "📤 ገንዘብ አውጣ")
def cmd_withdraw(message):
    bot.send_message(
        message.chat.id,
        "📤 ማውጣት የሚፈልጉትን መጠን እና ስልክ/አካውንት ይላኩ።",
    )

@bot.message_handler(func=lambda m: True)
def handle_other_text(message):
    if ADMIN_ID:
        try:
            bot.send_message(
                ADMIN_ID,
                f"📩 ከ @{message.from_user.username or message.from_user.id} ({message.chat.id}):\n{message.text}"
            )
        except Exception as e:
            print("FORWARD ERROR:", e, flush=True)
    bot.send_message(message.chat.id, "✅ ጥያቄዎ ለአስተዳዳሪ ተልኳል።")

def run_bot():
    while True:
        try:
            print("Polling starting...", flush=True)
            bot.remove_webhook()
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print("BOT POLLING ERROR:", e, flush=True)
            time.sleep(5)

if __name__ == "__main__":
    print("Starting Demea Bingo server & bot...", flush=True)
    threading.Thread(target=bingo_loop, daemon=True).start()
    threading.Thread(target=run_bot, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, use_reloader=False)
