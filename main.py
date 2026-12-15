import os, random, sqlite3, threading, time
from datetime import datetime, timezone
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

TOKEN = os.getenv('BOT_TOKEN', '').strip()
OWNER_ID = int(os.getenv('OWNER_ID', '0') or 0)
MONGO_URI = os.getenv('MONGO_URI', '').strip()  # Optional; SQLite is the reliable fallback.
DB_PATH = os.getenv('DB_PATH', '/tmp/moneyverse.sqlite3')

if not TOKEN:
    raise RuntimeError('BOT_TOKEN environment variable is required')

# SQLite storage keeps the test bot working even when MongoDB is not configured.
lock = threading.RLock()
def db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.execute('CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, balance INTEGER DEFAULT 100, games INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, last_daily TEXT)')
    con.commit()
    return con

con = db()
def ensure_user(user):
    with lock:
        con.execute('INSERT OR IGNORE INTO users(user_id, username, first_name) VALUES(?,?,?)', (user.id, user.username or '', user.first_name or 'Player'))
        con.execute('UPDATE users SET username=?, first_name=? WHERE user_id=?', (user.username or '', user.first_name or 'Player', user.id))
        con.commit()

def user_row(uid):
    with lock:
        return con.execute('SELECT user_id, username, first_name, balance, games, wins, last_daily FROM users WHERE user_id=?', (uid,)).fetchone()

def change_balance(uid, amount, game=False, win=False):
    with lock:
        con.execute('UPDATE users SET balance=MAX(0,balance+?), games=games+?, wins=wins+? WHERE user_id=?', (amount, int(game), int(win), uid))
        con.commit()

def home_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton('🎮 Games', callback_data='games'), InlineKeyboardButton('👤 Profile', callback_data='profile')],
        [InlineKeyboardButton('🎁 Daily Bonus', callback_data='daily'), InlineKeyboardButton('🏆 Leaderboard', callback_data='top')],
        [InlineKeyboardButton('❔ Help', callback_data='help')]
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user)
    name = update.effective_user.first_name or 'Player'
    text = (f'🌟 <b>MONEYVERSE GAMES</b>\n'
            f'<i>Your mini gaming zone on Telegram</i>\n\n'
            f'Welcome, <b>{name}</b>! 👋\n'
            f'💰 Starting balance: <b>¥100</b>\n\n'
            f'Choose an option below to get started.')
    await update.message.reply_text(text, parse_mode='HTML', reply_markup=home_keyboard())

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user)
    await update.message.reply_text(
        '📚 <b>MONEYVERSE COMMANDS</b>\n\n'
        '/start – Main menu\n/balance – Check wallet\n/profile – Your stats\n/daily – Claim daily bonus\n/coinflip &lt;bet&gt; – Heads or tails\n/dice &lt;bet&gt; – Roll a dice\n/slots &lt;bet&gt; – Try the slot machine\n/mines – Play a quick mines round\n/top – Leaderboard\n/ping – Bot status', parse_mode='HTML')

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user); row=user_row(update.effective_user.id)
    await update.message.reply_text(f'💰 Wallet balance: <b>¥{row[3]:,}</b>', parse_mode='HTML')

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user); r=user_row(update.effective_user.id)
    await update.message.reply_text(f'👤 <b>{r[2]}</b>\n🆔 <code>{r[0]}</code>\n💰 Balance: <b>¥{r[3]:,}</b>\n🎮 Games played: {r[4]}\n🏆 Wins: {r[5]}', parse_mode='HTML')

async def daily(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user); uid=update.effective_user.id; today=datetime.now(timezone.utc).date().isoformat()
    with lock:
        r=user_row(uid)
        if r[6] == today:
            await update.message.reply_text('⏳ You have already claimed today\'s bonus. Come back tomorrow!'); return
        con.execute('UPDATE users SET balance=balance+250, last_daily=? WHERE user_id=?',(today,uid)); con.commit()
    await update.message.reply_text('🎁 Daily bonus claimed! You received <b>¥250</b>.', parse_mode='HTML')

async def parse_bet(update, context):
    ensure_user(update.effective_user)
    try: bet=int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text('Please enter a valid bet. Example: /dice 20'); return None
    r=user_row(update.effective_user.id)
    if bet < 1 or bet > 10000:
        await update.message.reply_text('Bet must be between ¥1 and ¥10,000.'); return None
    if r[3] < bet:
        await update.message.reply_text('❌ Not enough balance. Claim /daily or choose a smaller bet.'); return None
    return bet

async def coinflip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    bet=await parse_bet(update,context)
    if bet is None:return
    win=random.choice([True,False]); change_balance(update.effective_user.id, bet if win else -bet, True, win)
    await update.message.reply_text(('🪙 <b>HEADS!</b> You won ¥'+str(bet)+'! 🎉') if win else ('🪙 <b>TAILS!</b> You lost ¥'+str(bet)+'.'),parse_mode='HTML')

async def dice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    bet=await parse_bet(update,context)
    if bet is None:return
    roll=random.randint(1,6); win=roll>=4; change_balance(update.effective_user.id, bet if win else -bet, True, win)
    await update.message.reply_text(f'🎲 You rolled <b>{roll}</b>.\n'+(f'🏆 You won ¥{bet}!' if win else f'😅 You lost ¥{bet}.'),parse_mode='HTML')

async def slots(update: Update, context: ContextTypes.DEFAULT_TYPE):
    bet=await parse_bet(update,context)
    if bet is None:return
    symbols=['🍒','🍋','🔔','💎','7️⃣']; result=[random.choice(symbols) for _ in range(3)]
    win=len(set(result))==1; payout=bet*4 if win else (-bet)
    change_balance(update.effective_user.id,payout,True,win)
    await update.message.reply_text('🎰 <b>'+' | '.join(result)+'</b>\n'+(f'JACKPOT! You won ¥{bet*4}!' if win else f'No match. You lost ¥{bet}.'),parse_mode='HTML')

async def mines(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user)
    kb=InlineKeyboardMarkup([[InlineKeyboardButton('💎 Pick a tile', callback_data='mines')]])
    await update.message.reply_text('💣 <b>MINES – Quick Test</b>\nPick one tile. Safe tile wins 2x your ¥10 entry; mine loses the entry.',parse_mode='HTML',reply_markup=kb)

async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user)
    with lock: rows=con.execute('SELECT first_name,balance FROM users ORDER BY balance DESC LIMIT 10').fetchall()
    lines=['🏆 <b>TOP PLAYERS</b>']
    for i,(name,bal) in enumerate(rows,1): lines.append(f'{i}. {name} — ¥{bal:,}')
    await update.message.reply_text('\n'.join(lines),parse_mode='HTML')

async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('🏓 MONEYVERSE is online!')

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer(); uid=q.from_user.id; ensure_user(q.from_user)
    if q.data=='games':
        await q.edit_message_text('🎮 <b>GAMES</b>\n\n/coinflip 20\n/dice 20\n/slots 20\n/mines',parse_mode='HTML')
    elif q.data=='profile':
        r=user_row(uid); await q.edit_message_text(f'👤 <b>{r[2]}</b>\n💰 ¥{r[3]:,}\n🎮 Games: {r[4]}\n🏆 Wins: {r[5]}',parse_mode='HTML')
    elif q.data=='daily':
        today=datetime.now(timezone.utc).date().isoformat(); r=user_row(uid)
        if r[6]==today: await q.edit_message_text('⏳ Daily bonus already claimed. Try again tomorrow.')
        else:
            with lock: con.execute('UPDATE users SET balance=balance+250,last_daily=? WHERE user_id=?',(today,uid)); con.commit()
            await q.edit_message_text('🎁 Daily bonus: +¥250')
    elif q.data=='top':
        with lock: rows=con.execute('SELECT first_name,balance FROM users ORDER BY balance DESC LIMIT 10').fetchall()
        await q.edit_message_text('🏆 <b>LEADERBOARD</b>\n'+'\n'.join(f'{i}. {n} — ¥{b:,}' for i,(n,b) in enumerate(rows,1)),parse_mode='HTML')
    elif q.data=='help': await q.edit_message_text('Use /help to see all commands.')
    elif q.data=='mines':
        r=user_row(uid)
        if r[3]<10: await q.edit_message_text('❌ You need at least ¥10. Claim /daily first.'); return
        win=random.random()<0.65; change_balance(uid,10 if win else -10,True,win)
        await q.edit_message_text('💎 Safe! You won ¥10.' if win else '💣 Boom! You lost ¥10.')

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text('⛔ Owner only.'); return
    with lock: count=con.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    await update.message.reply_text(f'📊 Users: {count}')

# Render free web service health endpoint; bot polling runs in the same process.
web=Flask(__name__)
@web.get('/')
def health(): return 'MONEYVERSE is alive',200
@web.get('/health')
def health2(): return {'status':'ok','service':'moneyverse'},200

def run_web():
    port=int(os.getenv('PORT','10000'))
    web.run(host='0.0.0.0',port=port,use_reloader=False)

if __name__=='__main__':
    threading.Thread(target=run_web,daemon=True).start()
    app=Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler('start',start)); app.add_handler(CommandHandler('help',help_cmd))
    app.add_handler(CommandHandler('balance',balance)); app.add_handler(CommandHandler('profile',profile))
    app.add_handler(CommandHandler('daily',daily)); app.add_handler(CommandHandler('coinflip',coinflip))
    app.add_handler(CommandHandler('dice',dice)); app.add_handler(CommandHandler('slots',slots))
    app.add_handler(CommandHandler('mines',mines)); app.add_handler(CommandHandler('top',top))
    app.add_handler(CommandHandler('ping',ping)); app.add_handler(CommandHandler('stats',stats))
    app.add_handler(CallbackQueryHandler(buttons))
    app.run_polling(drop_pending_updates=True)
