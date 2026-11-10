import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from .config import TZ

def today():
    return datetime.now(TZ).date()


def money(cents: int) -> str:
    s = f"{Decimal(cents) / 100:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def parse_amount(text: str) -> int:
    t = text.lower().replace("r$", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        value = Decimal(t)
    except InvalidOperation:
        raise ValueError(f"Valor inválido: {text}")
    if not value.is_finite() or value <= 0:
        raise ValueError("O valor precisa ser maior que zero.")
    try:
        cents = int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, OverflowError) as exc:
        raise ValueError("Valor fora do limite permitido.") from exc
    if not 1 <= cents <= 9_223_372_036_854_775_807:
        raise ValueError("O valor deve ser de pelo menos R$ 0,01 e caber no banco de dados.")
    return cents


def add_months(ym: str, n: int) -> str:
    y, m = map(int, ym.split("-"))
    idx = y * 12 + (m - 1) + n
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def current_month() -> str:
    d = today()
    return f"{d.year:04d}-{d.month:02d}"


def parse_month(arg):
    if not arg:
        return current_month()
    arg = arg.strip()
    if match := re.fullmatch(r"(\d{4})-(\d{1,2})", arg):
        year, month = map(int, match.groups())
    elif match := re.fullmatch(r"(\d{1,2})/(\d{4})", arg):
        month, year = map(int, match.groups())
    elif re.fullmatch(r"\d{1,2}", arg):
        year, month = today().year, int(arg)
    else:
        raise ValueError("Mês inválido. Use AAAA-MM, MM/AAAA ou MM.")
    if not 1 <= year <= 9999 or not 1 <= month <= 12:
        raise ValueError("Mês ou ano fora do intervalo válido.")
    return f"{year:04d}-{month:02d}"


def norm_tag(text: str) -> str:
    t = text.strip().lstrip("#").lower().replace(" ", "_")[:30]
    while len(t.encode("utf-8")) > 60:
        t = t[:-1]
    if not t:
        raise ValueError("Nome inválido.")
    return t


def parse_args(args):
    """Para os atalhos digitados. Retorna (valor, parcelas, tag, descrição)."""
    if not args:
        raise ValueError("Faltou o valor.")
    amount = parse_amount(args[0])
    parcelas, tag, desc = 1, "eu", []
    for tok in args[1:]:
        if m := re.fullmatch(r"(\d{1,2})x", tok.lower()):
            parcelas = int(m[1])
        elif tok.startswith("#") and len(tok) > 1:
            tag = norm_tag(tok)
        else:
            desc.append(tok)
    if not 1 <= parcelas <= 60:
        raise ValueError("Número de parcelas deve estar entre 1 e 60.")
    description = " ".join(desc) or "(sem descrição)"
    if len(description) > 200:
        raise ValueError("Use uma descrição de até 200 caracteres.")
    return amount, parcelas, tag, description


