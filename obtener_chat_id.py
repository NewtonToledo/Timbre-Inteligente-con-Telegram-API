import logging
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# 🔐 Reemplaza esto con tu token
TOKEN = '7609775960:AAGJLOdGdYhZlmbdC-uFJfRX5-ZwA7gb4ho'

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    print(f"Tu chat_id es: {chat_id}")
    await update.message.reply_text(f"✅ Tu chat_id es: {chat_id}")

if __name__ == '__main__':
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.run_polling()
