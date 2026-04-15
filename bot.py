import os
import sqlite3
import logging
import hashlib
import requests
from datetime import datetime
from telegram import Bot, Update
from telegram.ext import Application, CommandHandler, ContextTypes, ConversationHandler, MessageHandler, filters

# ==================== CONFIG ====================
BOT_TOKEN = "8679637533:AAE66NejTjSKfgcInBTSU3Lis6ksO_g7wV8"  # 🔴 Apna bot token daalo
OWNER_ID = 8530173618  # 🔴 Apna Telegram ID
OWNER_USERNAME = "@sexyyboyhere"

# Conversation states
TOKEN_INPUT, SECURITY_CODE, OTP_INPUT, NEW_EMAIL = range(4)

# ==================== DATABASE ====================
conn = sqlite3.connect('users.db', check_same_thread=False)
conn.execute('''CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    approved INTEGER DEFAULT 0
)''')
conn.commit()

def is_approved(uid):
    cur = conn.execute('SELECT approved FROM users WHERE user_id=?', (uid,))
    row = cur.fetchone()
    return row and row[0] == 1

def approve_user(uid):
    conn.execute('INSERT OR REPLACE INTO users (user_id, approved) VALUES (?,1)', (uid,))
    conn.commit()

def add_user(uid):
    conn.execute('INSERT OR IGNORE INTO users (user_id, approved) VALUES (?,0)', (uid,))
    conn.commit()

def get_pending():
    cur = conn.execute('SELECT user_id FROM users WHERE approved=0')
    return [r[0] for r in cur.fetchall()]

# ==================== GARENA API ====================
BASE_URL = "https://100067.connect.garena.com"
HEADERS = {
    "User-Agent": "GarenaMSDK/4.0.39 (M2007J22C; Android 10; en; US;)",
    "Content-Type": "application/x-www-form-urlencoded",
}
APP_ID = "100067"

def sha256(s): return hashlib.sha256(s.encode()).hexdigest()

def api_call(endpoint, token=None, data=None, method='GET'):
    url = f"{BASE_URL}{endpoint}"
    params = {"app_id": APP_ID}
    if token: params["access_token"] = token
    try:
        if method == 'GET':
            r = requests.get(url, headers=HEADERS, params=params, timeout=30)
        else:
            r = requests.post(url, headers=HEADERS, params=params, data=data, timeout=30)
        return r.json()
    except: return {"result": -1, "error": "API error"}

def get_bind_info(token): return api_call('/game/account_security/bind:get_bind_info', token)
def send_otp(token, email): return api_call('/game/account_security/bind:send_otp', token, {"email": email, "locale": "en_PK", "region": "PK"}, 'POST')
def verify_otp(token, email, otp): return api_call('/game/account_security/bind:verify_otp', token, {"email": email, "otp": otp}, 'POST')
def verify_identity_otp(token, email, otp): return api_call('/game/account_security/bind:verify_identity', token, {"email": email, "otp": otp}, 'POST')
def verify_identity_code(token, code): return api_call('/game/account_security/bind:verify_identity', token, {"secondary_password": sha256(code)}, 'POST')
def create_rebind(token, id_token, ver_token, new_email): return api_call('/game/account_security/bind:create_rebind_request', token, {"identity_token": id_token, "verifier_token": ver_token, "email": new_email}, 'POST')
def cancel_request(token): return api_call('/game/account_security/bind:cancel_request', token, {}, 'POST')
def unbind_identity(token, id_token): return api_call('/game/account_security/bind:unbind_identity', token, {"identity_token": id_token}, 'POST')
def get_platforms(token): return api_call('/bind/app/platform/info/get', token)

def format_time(sec):
    if sec <= 0: return "No pending"
    return f"{sec//86400}D {(sec%86400)//3600}H {(sec%3600)//60}M {sec%60}S"

# ==================== BOT SETUP ====================
application = Application.builder().token(BOT_TOKEN).build()
bot = Bot(token=BOT_TOKEN)

async def send_msg(chat_id, text):
    await bot.send_message(chat_id, text, parse_mode='Markdown')

# ==================== OWNER COMMANDS ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid == OWNER_ID:
        approve_user(uid)
        await send_msg(uid, """👑 *OWNER PANEL*

📌 *Commands:*
/approve <user_id> - Approve user
/list - Pending users
/stats - Bot statistics

📌 *User Commands:*
/checkbind - Check bind info
/cancelbind - Cancel pending request
/unbind - Unbind email
/changeemail - Change email
/bindnew - Bind new email
/platforms - Linked platforms""")
        return
    
    if not is_approved(uid):
        add_user(uid)
        await send_msg(uid, f"🚫 *ACCESS DENIED!*\nContact owner: {OWNER_USERNAME}")
        await bot.send_message(OWNER_ID, f"🆕 New user: {update.effective_user.first_name} (ID: `{uid}`)", parse_mode='Markdown')
        return
    
    await send_msg(uid, """🤖 *GARENA BIND MANAGER*

📌 *Commands:*
/checkbind - Check bind info
/cancelbind - Cancel pending request
/unbind - Unbind email
/changeemail - Change email
/bindnew - Bind new email
/platforms - Linked platforms

🔑 You'll need Access Token and Security Code.""")

# ==================== CHECK BIND INFO ====================
async def checkbind(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await send_msg(uid, "❌ Not approved")
        return
    await update.message.reply_text("🔑 Send your Access Token:")
    context.user_data['action'] = 'checkbind'
    return TOKEN_INPUT

# ==================== CANCEL REQUEST ====================
async def cancelbind(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await send_msg(uid, "❌ Not approved")
        return
    await update.message.reply_text("🔑 Send your Access Token:")
    context.user_data['action'] = 'cancelbind'
    return TOKEN_INPUT

# ==================== UNBIND EMAIL ====================
async def unbind(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await send_msg(uid, "❌ Not approved")
        return
    await update.message.reply_text("🔑 Send your Access Token:")
    context.user_data['action'] = 'unbind'
    return TOKEN_INPUT

# ==================== CHANGE EMAIL ====================
async def changeemail(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await send_msg(uid, "❌ Not approved")
        return
    await update.message.reply_text("🔑 Send your Access Token:")
    context.user_data['action'] = 'changeemail'
    return TOKEN_INPUT

# ==================== BIND NEW EMAIL ====================
async def bindnew(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await send_msg(uid, "❌ Not approved")
        return
    await update.message.reply_text("🔑 Send your Access Token:")
    context.user_data['action'] = 'bindnew'
    return TOKEN_INPUT

# ==================== LINKED PLATFORMS ====================
async def platforms(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await send_msg(uid, "❌ Not approved")
        return
    await update.message.reply_text("🔑 Send your Access Token:")
    context.user_data['action'] = 'platforms'
    return TOKEN_INPUT

# ==================== TOKEN INPUT HANDLER ====================
async def token_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await update.message.reply_text("❌ Not approved")
        return ConversationHandler.END
    
    token = update.message.text.strip()
    context.user_data['token'] = token
    action = context.user_data.get('action')
    
    # CHECK BIND INFO
    if action == 'checkbind':
        res = get_bind_info(token)
        if res.get('result') == 0:
            msg = f"📧 *Email:* {res.get('email', 'None')}\n🆔 *User ID:* {res.get('user_id')}"
            if res.get('email_to_be'):
                msg += f"\n⏳ *Pending:* {res.get('email_to_be')}\n📅 *Time Left:* {format_time(res.get('request_exec_countdown',0))}"
            await update.message.reply_text(msg, parse_mode='Markdown')
        else:
            await update.message.reply_text(f"❌ Error: {res.get('error')}")
        return ConversationHandler.END
    
    # CANCEL REQUEST
    elif action == 'cancelbind':
        res = cancel_request(token)
        await update.message.reply_text("✅ Cancelled" if res.get('result')==0 else f"❌ Failed: {res.get('error')}")
        return ConversationHandler.END
    
    # LINKED PLATFORMS
    elif action == 'platforms':
        res = get_platforms(token)
        if res.get('result') == 0:
            platforms = res.get('bounded_accounts', [])
            if platforms:
                msg = "🔗 *Linked Platforms:*\n" + "\n".join([f"• {p.get('platform_name')}" for p in platforms])
            else:
                msg = "No platforms linked"
            await update.message.reply_text(msg, parse_mode='Markdown')
        else:
            await update.message.reply_text(f"❌ Error: {res.get('error')}")
        return ConversationHandler.END
    
    # UNBIND, CHANGEEMAIL, BINDNEW need security code
    elif action in ('unbind', 'changeemail', 'bindnew'):
        await update.message.reply_text("🔐 Enter Security Code (or 'otp' for OTP):")
        return SECURITY_CODE
    
    return ConversationHandler.END

# ==================== SECURITY CODE HANDLER ====================
async def security_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_approved(uid) and uid != OWNER_ID:
        await update.message.reply_text("❌ Not approved")
        return ConversationHandler.END
    
    code = update.message.text.strip()
    token = context.user_data.get('token')
    action = context.user_data.get('action')
    use_otp = code.lower() == 'otp'
    
    # UNBIND EMAIL
    if action == 'unbind':
        res = verify_identity_code(token, code)
        if res.get('result') == 0:
            id_t = res.get('identity_token')
            ub = unbind_identity(token, id_t)
            await update.message.reply_text("✅ Unbound!" if ub.get('result')==0 else f"❌ Failed: {ub.get('error')}")
        else:
            await update.message.reply_text(f"❌ Invalid code: {res.get('error')}")
        return ConversationHandler.END
    
    # CHANGE EMAIL or BIND NEW
    if action in ('changeemail', 'bindnew'):
        if use_otp:
            info = get_bind_info(token)
            if info.get('result') != 0 or not info.get('email'):
                await update.message.reply_text("❌ Cannot fetch email")
                return ConversationHandler.END
            old_email = info.get('email')
            send = send_otp(token, old_email)
            if send.get('result') != 0:
                await update.message.reply_text(f"❌ OTP send failed: {send.get('error')}")
                return ConversationHandler.END
            context.user_data['old_email'] = old_email
            await update.message.reply_text(f"📧 OTP sent to {old_email}\nEnter OTP:")
            return OTP_INPUT
        else:
            res = verify_identity_code(token, code)
            if res.get('result') == 0:
                context.user_data['identity_token'] = res.get('identity_token')
                await update.message.reply_text("✅ Verified! Send new email address:")
                return NEW_EMAIL
            else:
                await update.message.reply_text(f"❌ Invalid code: {res.get('error')}")
                return ConversationHandler.END
    
    return ConversationHandler.END

# ==================== OTP INPUT HANDLER ====================
async def otp_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    otp = update.message.text.strip()
    token = context.user_data.get('token')
    old_email = context.user_data.get('old_email')
    action = context.user_data.get('action')
    
    verify = verify_identity_otp(token, old_email, otp)
    if verify.get('result') == 0:
        context.user_data['identity_token'] = verify.get('identity_token')
        await update.message.reply_text("✅ OTP verified! Send new email address:")
        return NEW_EMAIL
    else:
        await update.message.reply_text(f"❌ OTP failed: {verify.get('error')}")
        return ConversationHandler.END

# ==================== NEW EMAIL HANDLER ====================
async def new_email_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    new_email = update.message.text.strip()
    token = context.user_data.get('token')
    id_token = context.user_data.get('identity_token')
    action = context.user_data.get('action')
    
    # Send OTP to new email first
    send = send_otp(token, new_email)
    if send.get('result') != 0:
        await update.message.reply_text(f"❌ OTP send failed: {send.get('error')}")
        return ConversationHandler.END
    context.user_data['new_email'] = new_email
    await update.message.reply_text(f"📧 OTP sent to {new_email}\nEnter OTP to confirm:")
    return OTP_INPUT

async def new_otp_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    otp = update.message.text.strip()
    token = context.user_data.get('token')
    id_token = context.user_data.get('identity_token')
    new_email = context.user_data.get('new_email')
    action = context.user_data.get('action')
    
    verify = verify_otp(token, new_email, otp)
    if verify.get('result') == 0:
        ver_token = verify.get('verifier_token')
        rebind = create_rebind(token, id_token, ver_token, new_email)
        if rebind.get('result') == 0:
            await update.message.reply_text(f"✅ Request created! 15 days buffer period will apply.\nNew email: {new_email}")
        else:
            await update.message.reply_text(f"❌ Failed: {rebind.get('error')}")
    else:
        await update.message.reply_text(f"❌ OTP verification failed")
    
    return ConversationHandler.END

# ==================== OWNER COMMANDS ====================
async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("❌ Unauthorized")
        return
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /approve <user_id>")
        return
    try:
        uid = int(args[0])
        approve_user(uid)
        await update.message.reply_text(f"✅ User {uid} approved!")
        await bot.send_message(uid, "✅ *ACCESS GRANTED!* Send /start", parse_mode='Markdown')
    except:
        await update.message.reply_text("❌ Invalid ID")

async def list_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("❌ Unauthorized")
        return
    pending = get_pending()
    if pending:
        await update.message.reply_text("📋 *Pending Users:*\n" + "\n".join(str(uid) for uid in pending), parse_mode='Markdown')
    else:
        await update.message.reply_text("No pending users")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("❌ Unauthorized")
        return
    total = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    approved = conn.execute('SELECT COUNT(*) FROM users WHERE approved=1').fetchone()[0]
    await update.message.reply_text(f"📊 *STATS*\nTotal: {total}\nApproved: {approved}\nPending: {total-approved}", parse_mode='Markdown')

# ==================== REGISTER HANDLERS ====================
application.add_handler(CommandHandler('start', start))
application.add_handler(CommandHandler('approve', approve))
application.add_handler(CommandHandler('list', list_users))
application.add_handler(CommandHandler('stats', stats))

# Conversation handlers
application.add_handler(ConversationHandler(
    entry_points=[CommandHandler('checkbind', checkbind)],
    states={TOKEN_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, token_input)]},
    fallbacks=[CommandHandler('cancel', lambda u,c: u.message.reply_text("Cancelled"))]
))
application.add_handler(ConversationHandler(
    entry_points=[CommandHandler('cancelbind', cancelbind)],
    states={TOKEN_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, token_input)]},
    fallbacks=[CommandHandler('cancel', lambda u,c: u.message.reply_text("Cancelled"))]
))
application.add_handler(ConversationHandler(
    entry_points=[CommandHandler('platforms', platforms)],
    states={TOKEN_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, token_input)]},
    fallbacks=[CommandHandler('cancel', lambda u,c: u.message.reply_text("Cancelled"))]
))
application.add_handler(ConversationHandler(
    entry_points=[CommandHandler('unbind', unbind)],
    states={
        TOKEN_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, token_input)],
        SECURITY_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, security_input)],
    },
    fallbacks=[CommandHandler('cancel', lambda u,c: u.message.reply_text("Cancelled"))]
))
application.add_handler(ConversationHandler(
    entry_points=[CommandHandler('changeemail', changeemail)],
    states={
        TOKEN_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, token_input)],
        SECURITY_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, security_input)],
        OTP_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, otp_input)],
        NEW_EMAIL: [MessageHandler(filters.TEXT & ~filters.COMMAND, new_email_input)],
    },
    fallbacks=[CommandHandler('cancel', lambda u,c: u.message.reply_text("Cancelled"))]
))
application.add_handler(ConversationHandler(
    entry_points=[CommandHandler('bindnew', bindnew)],
    states={
        TOKEN_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, token_input)],
        SECURITY_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, security_input)],
        OTP_INPUT: [MessageHandler(filters.TEXT & ~filters.COMMAND, otp_input)],
        NEW_EMAIL: [MessageHandler(filters.TEXT & ~filters.COMMAND, new_email_input)],
    },
    fallbacks=[CommandHandler('cancel', lambda u,c: u.message.reply_text("Cancelled"))]
))

# ==================== MAIN ====================
if __name__ == '__main__':
    print("Bot started...")
    application.run_polling()