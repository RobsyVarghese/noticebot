"""Telegram bot (python-telegram-bot v20+). Receives commands; outbound broadcasts use telegram_api."""
import asyncio
import logging

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from . import bot_logic, config

log = logging.getLogger(__name__)

COMMANDS = [
    BotCommand("menu", "Show the main menu"),
    BotCommand("deadlines", "My upcoming deadlines"),
    BotCommand("search", "Search notices, e.g. /search exam"),
    BotCommand("language", "Choose English, Malayalam or both"),
    BotCommand("start", "Register or change programme"),
    BotCommand("stop", "Unsubscribe and delete my details"),
]


def _markup(pairs, per_row=1):
    buttons = [InlineKeyboardButton(t, callback_data=d) for t, d in pairs]
    return InlineKeyboardMarkup([buttons[i:i + per_row] for i in range(0, len(buttons), per_row)])


def build_application(repo, llm):
    async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if repo.get_student(update.effective_chat.id):
            await update.message.reply_text("Welcome back! " + bot_logic.MENU_TEXT,
                                            reply_markup=_markup(bot_logic.main_menu_keyboard()))
        else:
            await update.message.reply_text(bot_logic.WELCOME,
                                            reply_markup=_markup(bot_logic.programme_keyboard()))

    async def menu(update, ctx):
        if repo.get_student(update.effective_chat.id):
            await update.message.reply_text(bot_logic.MENU_TEXT,
                                            reply_markup=_markup(bot_logic.main_menu_keyboard()))
        else:
            await start(update, ctx)

    async def language(update, ctx):
        if repo.get_student(update.effective_chat.id):
            await update.message.reply_text("Choose the language for notices:",
                                            reply_markup=_markup(bot_logic.language_keyboard()))
        else:
            await start(update, ctx)

    async def choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        q = update.callback_query
        data, chat_id = q.data, q.message.chat_id

        if data.startswith("fb:"):                       # thumbs up / down under a notice
            _, rating, nid = data.split(":")
            ok = repo.set_feedback(int(nid), chat_id, int(rating))
            await q.answer("Thanks for your feedback!" if ok else "That notice is no longer available.")
            return
        if data.startswith("cal:"):                      # add a deadline to the calendar
            row = repo.get_deadline(int(data.split(":")[1]))
            if row is None:
                await q.answer("That deadline is no longer available.", show_alert=True)
                return
            await q.answer()
            await q.message.reply_document(
                document=bot_logic.deadline_ics(row).encode("utf-8"),
                filename=f"deadline-{row['deadline_id']}.ics",
                caption="Open this file to add the deadline to your calendar.")
            return

        await q.answer()
        registered = repo.get_student(chat_id) is not None

        if data.startswith("prog:"):
            await q.edit_message_text("Now choose your semester.",
                                      reply_markup=_markup(bot_logic.semester_keyboard(data.split(":")[1]), per_row=2))
        elif data.startswith("sem:"):
            text = bot_logic.register_from_callback(repo, chat_id, data)
            await q.edit_message_text(text + "\n\n" + bot_logic.MENU_TEXT,
                                      reply_markup=_markup(bot_logic.main_menu_keyboard()))
        elif data == "menu:lang":
            await q.edit_message_text("Choose the language for notices:",
                                      reply_markup=_markup(bot_logic.language_keyboard()))
        elif data.startswith("lang:"):
            code = data.split(":")[1]
            if registered and code in bot_logic.LANGUAGES:
                repo.set_language(chat_id, code)
                await q.edit_message_text(f"Language saved: {bot_logic.LANGUAGES[code]}.\n\n" + bot_logic.MENU_TEXT,
                                          reply_markup=_markup(bot_logic.main_menu_keyboard()))
            else:
                await q.edit_message_text(bot_logic.WELCOME,
                                          reply_markup=_markup(bot_logic.programme_keyboard()))
        elif data == "menu:change":
            await q.edit_message_text("Choose your programme.",
                                      reply_markup=_markup(bot_logic.programme_keyboard(with_back=registered)))
        elif data == "menu:home":
            if registered:
                await q.edit_message_text(bot_logic.MENU_TEXT,
                                          reply_markup=_markup(bot_logic.main_menu_keyboard()))
            else:
                await q.edit_message_text(bot_logic.WELCOME,
                                          reply_markup=_markup(bot_logic.programme_keyboard()))
        elif data == "home:new":       # from a result message: keep the result, send a fresh menu
            await q.message.reply_text(bot_logic.MENU_TEXT,
                                       reply_markup=_markup(bot_logic.main_menu_keyboard()))
        elif data == "menu:deadlines":
            await q.message.reply_text(bot_logic.deadlines_text(repo, chat_id),
                                       reply_markup=_markup(bot_logic.back_keyboard()))
        elif data == "menu:latest":
            await q.message.reply_text(bot_logic.latest_text(repo, chat_id),
                                       reply_markup=_markup(bot_logic.back_keyboard()))
        elif data == "menu:search":
            await q.message.reply_text("Type /search and some words, for example:\n/search exam timetable",
                                       reply_markup=_markup(bot_logic.back_keyboard()))
        elif data == "menu:ask":
            await q.edit_message_text("Tap a question, or just type your own question:",
                                      reply_markup=_markup(bot_logic.questions_keyboard()))
        elif data.startswith("ask:"):
            question = bot_logic.EXAMPLE_QUESTIONS[int(data.split(":")[1])]
            text = await asyncio.to_thread(bot_logic.question_text, repo, llm, question)
            await q.message.reply_text(f"{question}\n\n{text}",
                                       reply_markup=_markup(bot_logic.after_answer_keyboard()))

    async def deadlines(update, ctx):
        await update.message.reply_text(bot_logic.deadlines_text(repo, update.effective_chat.id),
                                        reply_markup=_markup(bot_logic.back_keyboard()))

    async def search(update, ctx):
        text = await asyncio.to_thread(bot_logic.search_text, repo, " ".join(ctx.args))
        await update.message.reply_text(text, reply_markup=_markup(bot_logic.back_keyboard()))

    async def stop(update, ctx):
        repo.delete_student(update.effective_chat.id)
        await update.message.reply_text("You are unsubscribed and your details are deleted. /start to rejoin.")

    async def question(update, ctx):
        text = await asyncio.to_thread(bot_logic.question_text, repo, llm, update.message.text)
        await update.message.reply_text(text, reply_markup=_markup(bot_logic.after_answer_keyboard()))

    async def post_init(application):
        try:                           # the blue "Menu" button next to the message box
            await application.bot.set_my_commands(COMMANDS)
        except Exception:
            log.warning("could not set the command menu (will retry on next start)")

    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CommandHandler("deadlines", deadlines))
    app.add_handler(CommandHandler("search", search))
    app.add_handler(CommandHandler("language", language))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CallbackQueryHandler(choose))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, question))
    return app
