"""Montagem e execução da aplicação Telegram."""
import sys
from pathlib import Path

# Permite executar este arquivo diretamente pelo editor.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import time
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from finance_bot.config import TOKEN, OWNER_ID, TZ, validate_config
from finance_bot.database import init_db
from finance_bot.handlers import (start, salario, gasto, cartao, resumo, relatorio, ultimos, apagar,
                       on_button, on_text, monthly_report)

from finance_bot.feature_handlers import lazer, fixos, parcelas, andamento, fixo

def build_application():
    validate_config()
    app = Application.builder().token(TOKEN).build()
    for name, fn in [
        ("start", start), ("menu", start), ("ajuda", start),
        ("salario", salario), ("gasto", gasto), ("cartao", cartao),
        ("resumo", resumo), ("relatorio", relatorio),
        ("ultimos", ultimos), ("apagar", apagar),
        ("lazer", lazer), ("fixos", fixos), ("fixo", fixo),
        ("parcelas", parcelas), ("andamento", andamento),
    ]:
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.User(OWNER_ID), on_text))
    if app.job_queue is None:
        raise RuntimeError("Instale python-telegram-bot[job-queue] para agendar relatórios.")
    app.job_queue.run_daily(monthly_report, time=time(9, 0, tzinfo=TZ))
    return app


def main():
    app = build_application()
    init_db()
    app.run_polling()


if __name__ == "__main__":
    main()


