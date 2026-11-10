import re
from datetime import time
from functools import wraps
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest
from telegram.ext import ContextTypes
from .config import OWNER_ID, CLOSING_DAY, TZ, DEFAULT_TAGS, METHOD_LABEL
from .database import db, save_purchase
from .utils import today, money, parse_amount, add_months, current_month, parse_month, norm_tag, parse_args
from .reports import build_summary, build_report, last_text, build_dashboard
from .presentation import render, split_text

def kb(rows):
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(t, callback_data=d) for t, d in row] for row in rows]
    )


CANCEL = [("❌ Cancelar", "cancel")]


def main_menu():
    return kb([
        [("➕ Novo gasto", "new:gasto"), ("💰 Novo salário", "new:sal")],
        [("💳 Parcelas em andamento", "installments")],
        [("🔁 Despesas fixas", "fixed"), ("🎉 Disponível para lazer", "leisure")],
        [("🗑️ Remover", "rm"), ("📋 Últimos", "last")],
        [("📊 Resumo", "r:resumo"), ("🧾 Relatório", "r:rel")],
    ])


MENU_BTN = kb([[("🏠 Menu", "menu")]])


async def send(update: Update, text: str, markup=None):
    """Edita a mensagem do botão clicado ou envia uma nova."""
    q = update.callback_query
    if len(text.encode("utf-16-le")) // 2 > 3500:
        await send_chunks(update.effective_message, text, markup)
        return
    if q:
        try:
            await q.edit_message_text(render(text), reply_markup=markup, parse_mode="HTML")
            return
        except BadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
            await q.message.reply_text(render(text), reply_markup=markup, parse_mode="HTML")
            return
    await update.message.reply_text(render(text), reply_markup=markup, parse_mode="HTML")


async def send_chunks(message, text, markup=None):
    chunks = split_text(text)
    for i, ch in enumerate(chunks):
        await message.reply_text(render(ch), parse_mode="HTML",
                                 reply_markup=markup if i == len(chunks) - 1 else None)


def known_tags():
    with db() as c:
        rows = c.execute("SELECT tag FROM purchases WHERE kind != 'receita' UNION SELECT tag FROM recurring").fetchall()
    tags = list(DEFAULT_TAGS)
    tags += [t for (t,) in rows if t not in tags]
    return tags


async def ask_method(update, ctx):
    dr = ctx.user_data["draft"]
    ctx.user_data["await"] = None
    await send(update, f"💸 {money(dr['amount'])} — {dr['desc']}\n\nComo foi o pagamento?", kb([
        [("💳 Cartão", "m:cartao"), ("💠 Pix", "m:pix")],
        [("🏧 Débito", "m:debito"), ("💵 Dinheiro", "m:dinheiro")],
        CANCEL,
    ]))


async def ask_tag(update, ctx):
    ctx.user_data["await"] = None
    buttons = [(f"#{t}", f"t:{t}") for t in known_tags()]
    rows = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    rows.append([("➕ Outra pessoa", "t:__new__")])
    rows.append(CANCEL)
    await send(update, "👤 De quem é esse gasto? (#eu = seu)", kb(rows))


async def ask_salary_desc(update, ctx):
    dr = ctx.user_data["draft"]
    ctx.user_data["await"] = None
    await send(update, f"💰 {money(dr['amount'])}\n\nQual o tipo?", kb([
        [("💰 Salário", "s:Salário"), ("➕ Extra", "s:Extra")],
        [("🎁 13º", "s:13º"), ("🏆 Bônus", "s:Bônus")],
        CANCEL,
    ]))


async def finish_gasto(update, ctx):
    dr = ctx.user_data["draft"]
    ctx.user_data["await"] = None
    kind = "cartao" if dr["method"] == "cartao" else "avista"
    first = current_month()
    if kind == "cartao" and CLOSING_DAY and today().day > CLOSING_DAY:
        first = add_months(first, 1)
    p = dr["parcelas"]
    pid = save_purchase(kind, dr["desc"], dr["tag"], dr["amount"], p, first, dr["method"])
    ctx.user_data.pop("draft", None)
    msg = (f"✅ GASTO #{pid} SALVO\n━━━━━━━━━━━━━━━━━━━━\n{dr['desc']}\n\n"
           f"Valor total: {money(dr['amount'])}\n{METHOD_LABEL[dr['method']]} · #{dr['tag']}")
    if p > 1:
        msg += f"\n{p}x de ~{money(dr['amount'] // p)} ({first} → {add_months(first, p - 1)})"
    await send(update, msg, kb([[("➕ Outro gasto", "new:gasto"), ("🏠 Menu", "menu")]]))


async def finish_salary(update, ctx):
    dr = ctx.user_data["draft"]
    ctx.user_data["await"] = None
    pid = save_purchase("receita", dr["desc"], "eu", dr["amount"], 1, current_month())
    ctx.user_data.pop("draft", None)
    await send(update, f"✅ RECEITA #{pid} SALVA\n━━━━━━━━━━━━━━━━━━━━\n{dr['desc']}\n\n💰 {money(dr['amount'])}",
               kb([[("💰 Outra receita", "new:sal"), ("🏠 Menu", "menu")]]))


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    d = ctx.user_data
    step, dr = d.get("await"), d.get("draft")
    if update.effective_user is None or update.effective_user.id != OWNER_ID:
        return
    text = update.message.text.strip()
    if not text:
        await send(update, "Digite um valor ou uma descrição.")
        return
    if not step or not dr:
        await send(update, build_dashboard(), main_menu())
        return
    try:
        from .feature_handlers import FEATURE_TYPES, feature_text
        if dr.get("type") in FEATURE_TYPES:
            await feature_text(update, ctx, text)
            return
        if step == "amount":
            parts = text.split(maxsplit=1)
            dr["amount"] = parse_amount(parts[0])
            if len(parts) > 1:
                if len(parts[1]) > 200:
                    raise ValueError("Use uma descrição de até 200 caracteres.")
                dr["desc"] = parts[1]
            if dr["type"] == "sal":
                if "desc" in dr:
                    await finish_salary(update, ctx)
                else:
                    await ask_salary_desc(update, ctx)
            elif "desc" in dr:
                await ask_method(update, ctx)
            else:
                d["await"] = "desc"
                await send(update, f"💸 {money(dr['amount'])}\n\nDescrição? (ex: Almoço, Mercado)",
                           kb([CANCEL]))
        elif step == "desc":
            if len(text) > 200:
                raise ValueError("Use uma descrição de até 200 caracteres.")
            dr["desc"] = text
            await ask_method(update, ctx)
        elif step == "parcelas":
            if not (text.isdigit() and 2 <= int(text) <= 60):
                raise ValueError("Digite um número de parcelas entre 2 e 60.")
            dr["parcelas"] = int(text)
            await ask_tag(update, ctx)
        elif step == "newtag":
            dr["tag"] = norm_tag(text)
            await finish_gasto(update, ctx)
    except ValueError as e:
        await send(update, f"⚠️ {e}")


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != OWNER_ID:
        return
    data, d = q.data, ctx.user_data
    head = data.split(":")[0]
    from .feature_handlers import feature_button
    try:
        if await feature_button(update, ctx):
            return
    except ValueError as exc:
        await send(update, f"⚠️ {exc}", MENU_BTN)
        return

    if head in ("m", "pp", "n", "t", "s") and "draft" not in d:
        await send(update, "Essa operação expirou. Recomece:", main_menu())
        return

    if head in ("m", "pp", "n", "t", "s"):
        draft = d["draft"]
        required = {"m": {"amount", "desc"}, "pp": {"amount", "desc", "method"},
                    "n": {"amount", "desc", "method"}, "t": {"amount", "desc", "method"},
                    "s": {"amount"}}[head]
        valid_type = draft.get("type") == ("sal" if head == "s" else "gasto")
        if not valid_type or not required.issubset(draft):
            await send(update, "Conclua a etapa atual ou abra o menu.", MENU_BTN)
            return
        if head in ("pp", "n") and draft.get("method") != "cartao":
            return
        if head == "m" and data[2:] not in METHOD_LABEL:
            return
        if head == "n" and data != "n:x" and not re.fullmatch(r"n:([2-9]|[1-5][0-9]|60)", data):
            return

    if data in ("menu", "cancel"):
        d.pop("draft", None)
        d["await"] = None
        await send(update, build_dashboard(), main_menu())

    elif data == "new:gasto":
        d["draft"], d["await"] = {"type": "gasto", "parcelas": 1}, "amount"
        await send(update, "💸 Qual o valor do gasto?\nEx: 45,90  ou  45,90 Almoço", kb([CANCEL]))

    elif data == "new:sal":
        d["draft"], d["await"] = {"type": "sal"}, "amount"
        await send(update, "💰 Qual o valor recebido?\nEx: 5000", kb([CANCEL]))

    elif data.startswith("m:"):
        d["draft"]["method"] = data[2:]
        if data == "m:cartao":
            await send(update, "💳 Cartão — como foi?", kb([
                [("À vista (1x)", "pp:1"), ("Parcelado", "pp:x")], CANCEL]))
        else:
            d["draft"]["parcelas"] = 1
            await ask_tag(update, ctx)

    elif data == "pp:1":
        d["draft"]["parcelas"] = 1
        await ask_tag(update, ctx)

    elif data == "pp:x":
        await send(update, "Em quantas parcelas?", kb([
            [("2x", "n:2"), ("3x", "n:3"), ("4x", "n:4"), ("5x", "n:5")],
            [("6x", "n:6"), ("8x", "n:8"), ("10x", "n:10"), ("12x", "n:12")],
            [("✏️ Outro número", "n:x")], CANCEL]))

    elif data == "n:x":
        d["await"] = "parcelas"
        await send(update, "Digite o número de parcelas:", kb([CANCEL]))

    elif data.startswith("n:"):
        d["draft"]["parcelas"] = int(data[2:])
        await ask_tag(update, ctx)

    elif data == "t:__new__":
        d["await"] = "newtag"
        await send(update, "Digite o nome da pessoa (ex: tia, irmao):", kb([CANCEL]))

    elif data.startswith("t:"):
        d["draft"]["tag"] = data[2:]
        await finish_gasto(update, ctx)

    elif data.startswith("s:"):
        d["draft"]["desc"] = data[2:]
        await finish_salary(update, ctx)

    # ----- remover
    elif data == "rm":
        await send(update, "🗑️ O que deseja remover?", kb([
            [("💰 Salário / receita", "rm:sal")], [("🛒 Gasto", "rm:gasto")],
            [("⬅️ Voltar", "menu")]]))

    elif data in ("rm:sal", "rm:gasto"):
        want_income = 1 if data == "rm:sal" else 0
        with db() as c:
            rows = c.execute(
                "SELECT id, description, total, parcelas, tag FROM purchases"
                " WHERE (kind = 'receita') = ? ORDER BY id DESC LIMIT 10", (want_income,)
            ).fetchall()
        if not rows:
            await send(update, "Nada para remover.", kb([[("⬅️ Voltar", "rm")]]))
            return
        btns = []
        for pid, desc, total, parcelas, tag in rows:
            par = f" {parcelas}x" if parcelas > 1 else ""
            btns.append([(f"#{pid} {desc[:22]}{par} — {money(total)}", f"del:{pid}")])
        btns.append([("⬅️ Voltar", "rm")])
        await send(update, "Qual deseja remover?", kb(btns))

    elif data.startswith("del:"):
        pid = int(data[4:])
        with db() as c:
            r = c.execute("SELECT description, total, parcelas FROM purchases WHERE id = ?",
                          (pid,)).fetchone()
        if not r:
            await send(update, "Lançamento não encontrado.", MENU_BTN)
            return
        extra = f"\n(apaga as {r[2]} parcelas)" if r[2] > 1 else ""
        await send(update, f"Apagar #{pid} — {r[0]} ({money(r[1])})?{extra}", kb([
            [("🗑️ Sim, apagar", f"delok:{pid}"), ("↩️ Não", "menu")]]))

    elif data.startswith("delok:"):
        with db() as c:
            c.execute("DELETE FROM purchases WHERE id = ?", (int(data[6:]),))
        await send(update, "🗑️ Apagado.", MENU_BTN)

    # ----- consultas
    elif data == "last":
        await send(update, last_text(), MENU_BTN)

    elif data in ("r:resumo", "r:rel"):
        kind = data[2:]
        await send(update, "Qual mês?", kb([
            [("Este mês", f"r:{kind}:0"), ("Mês passado", f"r:{kind}:-1")],
            [("Próximo mês", f"r:{kind}:1")],
            [("⬅️ Voltar", "menu")]]))

    elif re.fullmatch(r"r:(resumo|rel):-?\d+", data):
        _, kind, off = data.split(":")
        month = add_months(current_month(), int(off))
        text = build_summary(month) if kind == "resumo" else build_report(month)
        await send_chunks(q.message, text, MENU_BTN)


# ---------------------------------------------------------------- comandos


def owner_only(handler):
    @wraps(handler)
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if update.effective_user is None or update.effective_user.id != OWNER_ID:
            return
        try:
            await handler(update, ctx)
        except ValueError as e:
            await send(update, f"⚠️ {e}")
    return wrapper


async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid != OWNER_ID:
        await update.message.reply_text(f"Bot privado. Seu ID: {uid}")
        return
    ctx.user_data.clear()
    await send(update, build_dashboard(), main_menu())


@owner_only
async def salario(update, ctx):
    amount, _, _, desc = parse_args(ctx.args)
    desc = desc if desc != "(sem descrição)" else "Salário"
    pid = save_purchase("receita", desc, "eu", amount, 1, current_month())
    await update.message.reply_text(f"✅ Receita #{pid}: {desc} — {money(amount)}")


@owner_only
async def gasto(update, ctx):
    amount, _, tag, desc = parse_args(ctx.args)
    pid = save_purchase("avista", desc, tag, amount, 1, current_month())
    await update.message.reply_text(f"✅ Gasto #{pid} (à vista): {desc} — {money(amount)} [#{tag}]")


@owner_only
async def cartao(update, ctx):
    amount, parcelas, tag, desc = parse_args(ctx.args)
    first = current_month()
    if CLOSING_DAY and today().day > CLOSING_DAY:
        first = add_months(first, 1)
    pid = save_purchase("cartao", desc, tag, amount, parcelas, first, "cartao")
    msg = f"💳 Cartão #{pid}: {desc} — {money(amount)} [#{tag}]"
    if parcelas > 1:
        msg += f"\n{parcelas}x de ~{money(amount // parcelas)} ({first} → {add_months(first, parcelas - 1)})"
    await update.message.reply_text(msg)


@owner_only
async def resumo(update, ctx):
    await send_chunks(update.message, build_summary(parse_month(ctx.args[0] if ctx.args else None)))


@owner_only
async def relatorio(update, ctx):
    await send_chunks(update.message, build_report(parse_month(ctx.args[0] if ctx.args else None)))


@owner_only
async def ultimos(update, ctx):
    if ctx.args and not ctx.args[0].isdigit():
        raise ValueError("Use /ultimos com um número entre 1 e 100.")
    n = int(ctx.args[0]) if ctx.args else 10
    if not 1 <= n <= 100:
        raise ValueError("Escolha entre 1 e 100 lançamentos.")
    await send_chunks(update.message, last_text(n))


@owner_only
async def apagar(update, ctx):
    if not ctx.args or not ctx.args[0].isdigit():
        raise ValueError("Use: /apagar ID (veja os IDs em /ultimos)")
    with db() as c:
        cur = c.execute("DELETE FROM purchases WHERE id = ?", (int(ctx.args[0]),))
    await update.message.reply_text("🗑️ Apagado." if cur.rowcount else "ID não encontrado.")


# ---------------------------------------------------------------- relatório automático


async def monthly_report(ctx: ContextTypes.DEFAULT_TYPE):
    """Roda todo dia às 09:00; no dia 1 envia o relatório do mês anterior."""
    if today().day != 1:
        return
    text = build_report(add_months(current_month(), -1))
    for chunk in split_text(text):
        await ctx.bot.send_message(OWNER_ID, render(chunk), parse_mode="HTML")


