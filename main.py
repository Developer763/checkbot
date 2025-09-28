import os
import sys
import telebot
from telebot import types
from collections import defaultdict

# ----------------- DEBUG: env checks -----------------
TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID_ENV = os.getenv("OWNER_ID")

if not TOKEN or TOKEN.strip() == "":
    print("ERROR: BOT_TOKEN environment variable is NOT SET or is empty.")
    print("Please set BOT_TOKEN in your Railway project variables (no quotes).")
    sys.exit(1)

try:
    bot = telebot.TeleBot(TOKEN)
except Exception as e:
    print("ERROR: Failed to create TeleBot object:", e)
    sys.exit(1)

# Validate token by calling get_me()
try:
    me = bot.get_me()
    bot_username = getattr(me, 'username', None)
    bot_id = getattr(me, 'id', None)
    print(f"Bot token looks valid. Bot username: @{bot_username} (id: {bot_id})")
except Exception as e:
    print("ERROR: BOT_TOKEN seems invalid or Telegram API not reachable:", e)
    sys.exit(1)

# OWNER_ID optional but recommended
if not OWNER_ID_ENV:
    print("WARNING: OWNER_ID not set. Owner-only commands will not be available.")
    OWNER_ID = None
else:
    try:
        OWNER_ID = int(OWNER_ID_ENV)
        print(f"OWNER_ID set to {OWNER_ID}")
    except Exception as e:
        print("ERROR: OWNER_ID is not an integer:", e)
        sys.exit(1)

# ----------------- In-memory bot (no DB) -----------------

from collections import defaultdict

# In-memory storage
admin_levels = defaultdict(dict)   # chat_id -> {user_id: level}
prefixes = defaultdict(dict)       # chat_id -> {user_id: prefix}
banned = defaultdict(set)
muted = defaultdict(set)
warns = defaultdict(lambda: defaultdict(int))
chats_list = set()
messages_count = defaultdict(int)

permissions = {
    'add_admin': 5,
    'remove_admin': 5,
    'ban': 2,
    'unban': 2,
    'mute': 2,
    'unmute': 2,
    'warn': 1,
    'setprefix': 1,
    'removeprefix': 1,
    'changeprefix': 1,
}

def get_level(chat_id, user_id):
    if OWNER_ID is not None and user_id == OWNER_ID:
        return 5
    return admin_levels[chat_id].get(user_id, 0)

def check_perm(chat_id, user_id, command):
    return get_level(chat_id, user_id) >= permissions.get(command, 0)

# Save chats and count messages
@bot.message_handler(func=lambda m: True, content_types=['text','photo','video','sticker','animation','voice'])
def any_message(msg):
    chats_list.add(msg.chat.id)
    messages_count[msg.chat.id] += 1
    if msg.chat.type in ('group','supergroup'):
        if msg.from_user.id in banned[msg.chat.id] or msg.from_user.id in muted[msg.chat.id]:
            try:
                bot.delete_message(msg.chat.id, msg.message_id)
            except:
                pass

# OWNER command /chats
@bot.message_handler(commands=['chats'])
def chats(msg):
    if OWNER_ID is None or msg.chat.type != 'private' or msg.from_user.id != OWNER_ID:
        return
    if not chats_list:
        return bot.reply_to(msg, "Бот пока ни в одном чате не состоит.")
    kb = types.InlineKeyboardMarkup()
    for cid in sorted(chats_list):
        try:
            chat = bot.get_chat(cid)
            name = chat.title if getattr(chat, 'title', None) else (chat.first_name or str(cid))
        except:
            name = str(cid)
        kb.add(types.InlineKeyboardButton(text=name, callback_data=f"chatinfo_{cid}"))
    bot.reply_to(msg, "Выберите чат:", reply_markup=kb)

@bot.callback_query_handler(func=lambda call: str(call.data).startswith("chatinfo_"))
def chatinfo(call):
    if OWNER_ID is None or call.from_user.id != OWNER_ID:
        return bot.answer_callback_query(call.id, "Нет прав")
    cid = int(call.data.split("_",1)[1])
    try:
        chat = bot.get_chat(cid)
        name = chat.title if getattr(chat, 'title', None) else (chat.first_name or str(cid))
        try:
            members = bot.get_chat_member_count(cid)
        except Exception:
            members = "неизвестно"
    except Exception as e:
        return bot.answer_callback_query(call.id, f"Не могу получить чат: {e}")
    admins_count = len(admin_levels[cid])
    msg_count = messages_count[cid]
    text = f"Информация о чате\nНазвание: {name}\nID: {cid}\nУчастников: {members}\nАдминистраторов (в памяти бота): {admins_count}\nСообщений обработано: {msg_count}"
    bot.answer_callback_query(call.id)
    bot.send_message(call.from_user.id, text)

# Example moderation command: /ban
@bot.message_handler(commands=['ban'])
def ban_user(msg):
    if msg.chat.type not in ('group','supergroup'):
        return bot.reply_to(msg, "Эта команда только для групп (ответом на сообщение).")
    if not check_perm(msg.chat.id, msg.from_user.id, 'ban'):
        return bot.reply_to(msg, "Недостаточно прав")
    if not msg.reply_to_message:
        return bot.reply_to(msg, "Ответьте на сообщение пользователя")
    user_id = msg.reply_to_message.from_user.id
    if get_level(msg.chat.id, user_id) >= get_level(msg.chat.id, msg.from_user.id):
        return bot.reply_to(msg, "Нельзя банить админа с таким же или выше уровнем")
    banned[msg.chat.id].add(user_id)
    try:
        bot.kick_chat_member(msg.chat.id, user_id)
    except Exception:
        pass
    bot.reply_to(msg, "Пользователь забанен (сообщения будут удаляться)")

@bot.message_handler(commands=['unban'])
def unban_user(msg):
    if msg.chat.type not in ('group','supergroup'):
        return bot.reply_to(msg, "Эта команда только для групп (ответом на сообщение).")
    if not check_perm(msg.chat.id, msg.from_user.id, 'unban'):
        return bot.reply_to(msg, "Недостаточно прав")
    if not msg.reply_to_message:
        return bot.reply_to(msg, "Ответьте на сообщение пользователя")
    user_id = msg.reply_to_message.from_user.id
    banned[msg.chat.id].discard(user_id)
    bot.reply_to(msg, "Пользователь разбанен")

@bot.message_handler(commands=['mute'])
def mute_user(msg):
    if msg.chat.type not in ('group','supergroup'):
        return bot.reply_to(msg, "Эта команда только для групп (ответом на сообщение).")
    if not check_perm(msg.chat.id, msg.from_user.id, 'mute'):
        return bot.reply_to(msg, "Недостаточно прав")
    if not msg.reply_to_message:
        return bot.reply_to(msg, "Ответьте на сообщение пользователя")
    user_id = msg.reply_to_message.from_user.id
    if get_level(msg.chat.id, user_id) >= get_level(msg.chat.id, msg.from_user.id):
        return bot.reply_to(msg, "Нельзя замутить админа с таким же или выше уровнем")
    muted[msg.chat.id].add(user_id)
    try:
        bot.restrict_chat_member(msg.chat.id, user_id, permissions=types.ChatPermissions(can_send_messages=False))
    except Exception:
        pass
    bot.reply_to(msg, "Пользователь замьючен (сообщения будут удаляться)")

@bot.message_handler(commands=['unmute'])
def unmute_user(msg):
    if msg.chat.type not in ('group','supergroup'):
        return bot.reply_to(msg, "Эта команда только для групп (ответом на сообщение).")
    if not check_perm(msg.chat.id, msg.from_user.id, 'unmute'):
        return bot.reply_to(msg, "Недостаточно прав")
    if not msg.reply_to_message:
        return bot.reply_to(msg, "Ответьте на сообщение пользователя")
    user_id = msg.reply_to_message.from_user.id
    muted[msg.chat.id].discard(user_id)
    try:
        bot.restrict_chat_member(msg.chat.id, user_id, permissions=types.ChatPermissions(            can_send_messages=True, can_send_media_messages=True, can_send_polls=True, can_send_other_messages=True,            can_add_web_page_previews=True, can_change_info=True, can_invite_users=True, can_pin_messages=True
        ))
    except Exception:
        pass
    bot.reply_to(msg, "Пользователь размьючен")

# start
print("Bot started (in-memory version)")
bot.infinity_polling()
