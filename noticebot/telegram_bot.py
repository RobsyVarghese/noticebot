"""Telegram bot (python-telegram-bot v20+). Receives commands; outbound broadcasts use telegram_api."""
import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from . import bot_logic, config


def _markup(pairs, per_row=1):
    buttons = [InlineKeyboardButton(t, callback_data=d) for t, d in pairs]
    return InlineKeyboardMarkup([buttons[i:i + per_row] for i in range(0, len(buttons), per_row)])


def build_application(repo, llm):
    async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        await update.message.reply_text(bot_logic.WELCOME,
                                        reply_markup=_markup(bot_logic.programme_keyboard()))

    async def choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        q = update.callback_query
        await q.answer()
        if q.data.startswith("prog:"):
            idx = q.data.split(":")[1]
            await q.edit_message_text("Now choose your semester.",
                                      reply_markup=_markup(bot_logic.semester_keyboard(idx), per_row=3))
        elif q.data.startswith("sem:"):
            text = bot_logic.register_from_callback(repo, q.message.chat_id, q.data)
            await q.edit_message_text(text)

    async def deadlines(update, ctx):
        await update.message.reply_text(bot_logic.deadlines_text(repo, update.effective_chat.id))

    async def search(update, ctx):
        text = await asyncio.to_thread(bot_logic.search_text, repo, " ".join(ctx.args))
        await update.message.reply_text(text)

    async def stop(update, ctx):
        repo.delete_student(update.effective_chat.id)
        await update.message.reply_text("You are unsubscribed and your details are deleted. /start to rejoin.")

    async def question(update, ctx):
        text = await asyncio.to_thread(bot_logic.question_text, repo, llm, update.message.text)
        await update.message.reply_text(text)

    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("deadlines", deadlines))
    app.add_handler(CommandHandler("search", search))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CallbackQueryHandler(choose))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, question))
    return app
