import sqlite3
from contextlib import contextmanager
from .config import DB_PATH
from .utils import today, add_months, parse_month

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    with db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,          -- receita | avista | cartao
                description TEXT NOT NULL,
                tag TEXT NOT NULL,
                total INTEGER NOT NULL,      -- centavos
                parcelas INTEGER NOT NULL DEFAULT 1,
                created TEXT NOT NULL,
                method TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_id INTEGER NOT NULL
                    REFERENCES purchases(id) ON DELETE CASCADE,
                num INTEGER NOT NULL,
                month TEXT NOT NULL,         -- AAAA-MM
                amount INTEGER NOT NULL      -- centavos
            );
            CREATE INDEX IF NOT EXISTS idx_entries_month ON entries(month);
            CREATE TABLE IF NOT EXISTS recurring (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                description TEXT NOT NULL,
                tag TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount > 0),
                due_day INTEGER NOT NULL CHECK(due_day BETWEEN 1 AND 31),
                start_month TEXT NOT NULL,
                end_month TEXT
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value INTEGER NOT NULL
            );
            """
        )
        # migração de bancos criados na versão 1
        cols = [r[1] for r in c.execute("PRAGMA table_info(purchases)")]
        if "method" not in cols:
            c.execute("ALTER TABLE purchases ADD COLUMN method TEXT NOT NULL DEFAULT ''")

        if "paid_installments" not in cols:
            c.execute("ALTER TABLE purchases ADD COLUMN paid_installments INTEGER NOT NULL DEFAULT 0")


def save_purchase(kind, desc, tag, total, parcelas, first_month, method="", paid_installments=0):
    if kind not in {"receita", "avista", "cartao"}:
        raise ValueError("Tipo de lançamento inválido.")
    if not isinstance(total, int) or not 1 <= total <= 9_223_372_036_854_775_807:
        raise ValueError("Valor inválido.")
    if not 1 <= parcelas <= 60 or (kind != "cartao" and parcelas != 1):
        raise ValueError("Número de parcelas inválido.")
    if not isinstance(paid_installments, int) or not 0 <= paid_installments < parcelas:
        raise ValueError("As parcelas já pagas devem ser de 0 até o total menos 1.")
    if paid_installments and kind != "cartao":
        raise ValueError("Parcelas já pagas só se aplicam a compras no cartão.")
    first_month = parse_month(first_month)
    parse_month(add_months(first_month, parcelas - paid_installments - 1))
    base, rest = divmod(total, parcelas)
    with db() as c:
        cur = c.execute(
            "INSERT INTO purchases(kind, description, tag, total, parcelas, created, method, paid_installments)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (kind, desc, tag, total, parcelas, today().isoformat(), method, paid_installments),
        )
        pid = cur.lastrowid
        for i in range(paid_installments, parcelas):
            amount = base + (rest if i == 0 else 0)  # centavos extras na 1ª
            c.execute(
                "INSERT INTO entries(purchase_id, num, month, amount) VALUES (?,?,?,?)",
                (pid, i + 1, add_months(first_month, i - paid_installments), amount),
            )
    return pid


