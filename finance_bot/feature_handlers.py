"""Conversas para planejamento financeiro e despesas fixas."""
from .database import save_purchase
from .planning import (build_leisure, installments_text, recurring_page, save_recurring,
                       set_reserve, stop_recurring)
from .utils import add_months, current_month, money, norm_tag, parse_amount, parse_month
from .handlers import CANCEL, MENU_BTN, kb, owner_only, send, send_chunks

FEATURE_TYPES = {"ongoing", "fixed", "reserve"}


def navigation(prefix, page, more):
    buttons = []
    if page:
        buttons.append(("‹ Anterior", f"{prefix}:{page - 1}"))
    if more:
        buttons.append(("Próxima ›", f"{prefix}:{page + 1}"))
    return [buttons] if buttons else []


async def show_fixed(update, page=0):
    rows = recurring_page(page)
    text = ["🔁 DESPESAS FIXAS", "━━━━━━━━━━━━━━━━━━━━",
            "Previstas todo mês, sem precisar cadastrar novamente.", ""]
    buttons = []
    for rid, desc, amount, due, start in rows[:8]:
        text.extend([f"#{rid} · {desc}", f"{money(amount)}/mês · dia {due} · desde {start}", ""])
        buttons.append([(f"Encerrar #{rid} · {desc[:20]}", f"fixed:stop:{rid}")])
    if not rows:
        text.append("Nenhuma despesa fixa ativa.")
    text.append("Incluídas como previsão nos relatórios; não indicam quitação.")
    buttons += navigation("fixed:page", page, len(rows) > 8)
    buttons += [[("➕ Nova despesa fixa", "new:fixed")], [("🏠 Menu", "menu")]]
    await send(update, '\n'.join(text), kb(buttons))


async def ask_first_month(update, ctx):
    ctx.user_data['await'] = 'feature_month'
    await send(update, "🗓 PRIMEIRO MÊS\n━━━━━━━━━━━━━━━━━━━━\n"
               "Em qual mês entra a próxima parcela ou a primeira cobrança fixa?\n\n"
               "Escolha abaixo ou digite MM/AAAA.", kb([
                   [("Este mês", "feature:month:0"), ("Próximo mês", "feature:month:1")], CANCEL]))


async def ask_description(update, ctx):
    ctx.user_data['await'] = 'feature_desc'
    await send(update, "📝 DESCRIÇÃO\n━━━━━━━━━━━━━━━━━━━━\n"
               "Como deseja identificar este pagamento?\n\n"
               "Ex.: Notebook #eu ou Netflix #mae\nSem pessoa informada, será usado #eu.", kb([CANCEL]))


async def feature_button(update, ctx):
    data = update.callback_query.data
    d = ctx.user_data
    if data == 'leisure':
        await send(update, build_leisure(current_month()), kb([
            [("🛟 Definir reserva mensal", "new:reserve")], [("🏠 Menu", "menu")]]))
    elif data == 'fixed' or data.startswith('fixed:page:'):
        page = int(data.rsplit(':', 1)[1]) if data != 'fixed' else 0
        await show_fixed(update, max(0, page))
    elif data.startswith('fixed:stop:'):
        rid = int(data.rsplit(':', 1)[1])
        await send(update, f"🔁 ENCERRAR DESPESA FIXA #{rid}\n━━━━━━━━━━━━━━━━━━━━\n"
                   "A cobrança deste mês e o histórico serão mantidos.\n"
                   "As previsões a partir do próximo mês serão removidas.", kb([
                       [("Confirmar encerramento", f"fixed:confirm:{rid}")],
                       [("‹ Voltar", "fixed")]]))
    elif data.startswith('fixed:confirm:'):
        stop_recurring(int(data.rsplit(':', 1)[1]))
        await show_fixed(update)
    elif data == 'installments' or data.startswith('installments:page:'):
        page = int(data.rsplit(':', 1)[1]) if data != 'installments' else 0
        page = max(0, page)
        text, more = installments_text(page=page)
        await send(update, text, kb(navigation('installments:page', page, more) + [
            [("➕ Compra já em andamento", "new:ongoing")], [("🏠 Menu", "menu")]]))
    elif data in ('new:ongoing', 'new:fixed', 'new:reserve'):
        kind = data.split(':')[1]
        d['draft'], d['await'] = {'type': kind}, 'feature_amount'
        if kind == 'ongoing':
            text = ("💳 COMPRA JÁ EM ANDAMENTO\n━━━━━━━━━━━━━━━━━━━━\n"
                    "Etapa 1 · Qual é o valor TOTAL original da compra?\n\n"
                    "Ex.: compra de 10 × R$ 100 → digite 1000.\n"
                    "Depois vamos informar quantas parcelas você já pagou.")
        elif kind == 'fixed':
            text = ("🔁 NOVA DESPESA FIXA\n━━━━━━━━━━━━━━━━━━━━\n"
                    "Qual é o valor mensal?\n\nEx.: 39,90\n"
                    "Ela será prevista todo mês até você encerrar.")
        else:
            text = ("🛟 RESERVA MENSAL\n━━━━━━━━━━━━━━━━━━━━\n"
                    "Quanto deseja separar antes de calcular a sobra para lazer?\n\n"
                    "Ex.: 500 ou 0 para não reservar.\nVale para todas as estimativas mensais.")
        await send(update, text, kb([CANCEL]))
    elif data.startswith('feature:month:'):
        if d.get('await') != 'feature_month' or d.get('draft', {}).get('type') not in FEATURE_TYPES:
            await send(update, "Esta etapa expirou. Abra uma nova operação pelo menu.", MENU_BTN)
            return True
        offset = data.rsplit(':', 1)[1]
        if offset not in {'0', '1'}:
            return True
        d['draft']['month'] = add_months(current_month(), int(offset))
        await ask_description(update, ctx)
    elif data == 'feature:save':
        draft = d.get('draft', {})
        if d.get('await') != 'feature_confirm' or draft.get('type') not in {'fixed', 'ongoing'}:
            await send(update, "Esta operação expirou ou já foi salva.", MENU_BTN)
            return True
        if draft['type'] == 'ongoing':
            rid = save_purchase('cartao', draft['desc'], draft['tag'], draft['amount'],
                                draft['parcelas'], draft['month'], 'cartao', draft['paid'])
            text = (f"✅ PARCELAMENTO #{rid} CADASTRADO\n━━━━━━━━━━━━━━━━━━━━\n"
                    f"{draft['desc']} · #{draft['tag']}\n\n"
                    f"Já pagas: {draft['paid']} de {draft['parcelas']}\n"
                    f"Restantes: {draft['parcelas'] - draft['paid']}\n"
                    f"Próxima: {draft['paid'] + 1}/{draft['parcelas']} em {draft['month']}\n\n"
                    "Somente as parcelas restantes entram nos relatórios.")
        else:
            rid = save_recurring(draft['desc'], draft['amount'], draft['tag'], draft['due'], draft['month'])
            text = (f"✅ DESPESA FIXA #{rid} CADASTRADA\n━━━━━━━━━━━━━━━━━━━━\n"
                    f"{draft['desc']} · #{draft['tag']}\n\n"
                    f"Mensalidade: {money(draft['amount'])}\nVencimento: dia {draft['due']}\n"
                    f"A partir de: {draft['month']}\n\nIncluída automaticamente nas previsões mensais.\n"
                    "Não registre novamente como gasto, para evitar duplicidade.")
        d.pop('draft', None)
        d['await'] = None
        await send(update, text, MENU_BTN)
    else:
        return False
    return True


async def feature_text(update, ctx, text):
    d, dr = ctx.user_data, ctx.user_data['draft']
    step = d.get('await')
    if step == 'feature_amount':
        amount = 0 if dr['type'] == 'reserve' and text.strip() == '0' else parse_amount(text)
        dr['amount'] = amount
        if dr['type'] == 'reserve':
            set_reserve(amount)
            d.pop('draft', None)
            d['await'] = None
            await send(update, f"✅ Reserva mensal definida: {money(amount)}\n\n" + build_leisure(current_month()), MENU_BTN)
        elif dr['type'] == 'ongoing':
            d['await'] = 'feature_total'
            await send(update, "💳 TOTAL DE PARCELAS\n━━━━━━━━━━━━━━━━━━━━\n"
                       "Em quantas parcelas a compra foi feita?\nDigite um número entre 2 e 60.", kb([CANCEL]))
        else:
            d['await'] = 'feature_due'
            await send(update, "🗓 VENCIMENTO\n━━━━━━━━━━━━━━━━━━━━\n"
                       "Qual é o dia do mês? Digite de 1 a 31.\n"
                       "Em meses mais curtos, usamos o último dia do mês.", kb([CANCEL]))
    elif step == 'feature_total':
        if not text.isdecimal() or not 2 <= int(text) <= 60:
            raise ValueError("Digite um total de 2 a 60 parcelas.")
        dr['parcelas'] = int(text)
        d['await'] = 'feature_paid'
        await send(update, "✅ PARCELAS JÁ PAGAS\n━━━━━━━━━━━━━━━━━━━━\n"
                   f"Das {dr['parcelas']} parcelas, quantas você já pagou?\n"
                   f"Digite de 0 a {dr['parcelas'] - 1}.", kb([CANCEL]))
    elif step == 'feature_paid':
        if not text.isdecimal() or not 0 <= int(text) < dr['parcelas']:
            raise ValueError("Informe menos parcelas pagas que o total da compra.")
        dr['paid'] = int(text)
        await ask_first_month(update, ctx)
    elif step == 'feature_due':
        if not text.isdecimal() or not 1 <= int(text) <= 31:
            raise ValueError("Digite um dia entre 1 e 31.")
        dr['due'] = int(text)
        await ask_first_month(update, ctx)
    elif step == 'feature_month':
        dr['month'] = parse_month(text)
        await ask_description(update, ctx)
    elif step == 'feature_desc':
        tokens = text.split()
        tags = [norm_tag(t) for t in tokens if t.startswith('#')]
        desc = ' '.join(t for t in tokens if not t.startswith('#'))
        if not desc or len(desc) > 200:
            raise ValueError("Use uma descrição de 1 a 200 caracteres.")
        dr['desc'], dr['tag'] = desc, tags[-1] if tags else 'eu'
        lines = ["📋 CONFIRA O CADASTRO", "━━━━━━━━━━━━━━━━━━━━", f"{desc} · #{dr['tag']}", ""]
        if dr['type'] == 'ongoing':
            base, rest = divmod(dr['amount'], dr['parcelas'])
            remaining = base * (dr['parcelas'] - dr['paid']) + (rest if dr['paid'] == 0 else 0)
            final_month = parse_month(add_months(dr['month'], dr['parcelas'] - dr['paid'] - 1))
            lines += [f"Total original: {money(dr['amount'])}",
                      f"Já pagas: {dr['paid']}/{dr['parcelas']}",
                      f"A partir da parcela: {dr['paid'] + 1}/{dr['parcelas']}",
                      f"Valor por parcela: ~{money(base)}", f"Total restante: {money(remaining)}",
                      f"Cronograma: {dr['month']} → {final_month}",
                      "", "Parcelas já pagas não serão lançadas novamente."]
        else:
            lines += [f"Valor mensal: {money(dr['amount'])}", f"Vencimento: dia {dr['due']}",
                      f"Primeiro mês: {dr['month']}", "", "Repete até você encerrar pelo menu Despesas fixas."]
        d['await'] = 'feature_confirm'
        await send(update, '\n'.join(lines), kb([[("✅ Confirmar cadastro", "feature:save")], CANCEL]))
    else:
        await send(update, "Use os botões da etapa atual ou volte ao menu.", MENU_BTN)


@owner_only
async def lazer(update, ctx):
    await send_chunks(update.message, build_leisure(parse_month(ctx.args[0] if ctx.args else None)),
                      kb([[("🛟 Definir reserva", "new:reserve")], [("🏠 Menu", "menu")]]))


@owner_only
async def fixos(update, ctx):
    await show_fixed(update)


@owner_only
async def parcelas(update, ctx):
    text, more = installments_text()
    await send(update, text, kb(navigation('installments:page', 0, more) + [
        [("➕ Compra em andamento", "new:ongoing")], [("🏠 Menu", "menu")]]))


@owner_only
async def andamento(update, ctx):
    # O cadastro guiado também está disponível sem precisar decorar argumentos.
    ctx.user_data['draft'] = {'type': 'ongoing'}
    ctx.user_data['await'] = 'feature_amount'
    await send(update, "💳 COMPRA EM ANDAMENTO\n━━━━━━━━━━━━━━━━━━━━\n"
               "Qual é o valor TOTAL original da compra?\nEx.: 10 × R$ 100 → digite 1000.", kb([CANCEL]))


@owner_only
async def fixo(update, ctx):
    ctx.user_data['draft'] = {'type': 'fixed'}
    ctx.user_data['await'] = 'feature_amount'
    await send(update, "🔁 NOVA DESPESA FIXA\n━━━━━━━━━━━━━━━━━━━━\nQual é o valor mensal?", kb([CANCEL]))
