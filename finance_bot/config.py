"""Configuração por variáveis de ambiente."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
try:
    OWNER_ID = int(os.getenv("OWNER_ID", "0"))
    CLOSING_DAY = int(os.getenv("CARD_CLOSING_DAY", "0"))
except ValueError as exc:
    raise ValueError("OWNER_ID e CARD_CLOSING_DAY devem ser números inteiros.") from exc
if not 0 <= CLOSING_DAY <= 31:
    raise ValueError("CARD_CLOSING_DAY deve estar entre 0 e 31.")
TZ = ZoneInfo(os.getenv("BOT_TZ", "America/Sao_Paulo"))
DB_PATH = os.getenv("DB_PATH", str(Path(__file__).resolve().parent.parent / "financeiro.db"))
DEFAULT_TAGS = ["eu", "mae", "pai", "vo"]
METHOD_LABEL = {
    "cartao": "💳 Cartão", "pix": "💠 Pix",
    "debito": "🏧 Débito", "dinheiro": "💵 Dinheiro",
}
METHOD_ICON = {key: label.split()[0] for key, label in METHOD_LABEL.items()}


def validate_config():
    if not TOKEN:
        raise ValueError("Preencha TELEGRAM_TOKEN no arquivo .env da raiz do projeto ou no ambiente.")
    if OWNER_ID <= 0:
        raise ValueError("Preencha OWNER_ID no arquivo .env com seu ID numérico do Telegram.")
