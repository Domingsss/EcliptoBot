import calendar
from .database import db
from .utils import current_month, money, parse_month
from .config import METHOD_ICON
from .planning import leisure_data, recurring_for_month


def month_data(month):
    month = parse_month(month)
    with db() as c:
        rows = c.execute(
            """SELECT p.tag, p.kind, SUM(e.amount)
               FROM entries e JOIN purchases p ON p.id = e.purchase_id
               WHERE e.month = ? GROUP BY p.tag, p.kind""",
            (month,),
        ).fetchall()
    income = sum(a for t, k, a in rows if k == "receita")
    people = {}
    for tag, kind, amount in rows:
        if kind != "receita":
            people.setdefault(tag, {"cartao": 0, "avista": 0})[kind] += amount
    for _, _, tag, amount, _ in recurring_for_month(month):
        people.setdefault(tag, {"cartao": 0, "avista": 0})['avista'] += amount
    return income, people


def build_dashboard():
    month = current_month()
    data = leisure_data(month)
    income_label = "Renda estimada" if data['estimated'] else "Recebido no mês"
    return '\n'.join([
        "💰 MEU PAINEL FINANCEIRO", f"{month} · visão do mês", "━━━━━━━━━━━━━━━━━━━━", "",
        f"{income_label}: {money(data['basis'])}",
        f"Gastos e parcelas: {money(data['expenses'])}", f"Fixos previstos: {money(data['fixed'])}", "",
        f"🛟 Reserva: {money(data['reserve'])}",
        f"🎉 Sobra estimada para lazer: {money(data['available'])}", "",
        "Escolha abaixo o que deseja organizar.",
    ])


def build_summary(month):
    month = parse_month(month)
    income, people = month_data(month)
    card = sum(v["cartao"] for v in people.values())
    cash = sum(v["avista"] for v in people.values())
    fixed = sum(row[3] for row in recurring_for_month(month))
    spent = card + cash
    data = leisure_data(month)
    lines = [f"📊 RESUMO DO MÊS · {month}", "━━━━━━━━━━━━━━━━━━━━", "",
             f"💰 Recebido: {money(income)}", "", "COMPROMISSOS DO MÊS",
             f"💳 Cartão: {money(card)}", f"💠 À vista: {money(cash - fixed)}",
             f"🔁 Fixos previstos: {money(fixed)}", "",
             f"Total gasto: {money(spent)}", f"Saldo: {money(income - spent)}",
             "", f"🛟 Reserva mensal: {money(data['reserve'])}",
             f"🎉 Disponível estimado para lazer: {money(data['available'])}"]
    if data['estimated']:
        lines.append(f"Base estimada de renda: {money(data['basis'])} (média de meses com receita nos 3 anteriores).")
    lines += ["", "👥 POR PESSOA · inclui fixos"]
    if not people:
        lines.append("Nenhum gasto cadastrado neste mês.")
    for tag, values in sorted(people.items(), key=lambda x: -(x[1]["cartao"] + x[1]["avista"])):
        lines += [f"#{tag} · {money(values['cartao'] + values['avista'])}",
                  f"  Cartão {money(values['cartao'])} · demais {money(values['avista'])}"]
    lines += ["", "Os fixos são previsões mensais; o saldo inclui esses compromissos."]
    return '\n'.join(lines)


def build_report(month):
    month = parse_month(month)
    with db() as c:
        rows = c.execute(
            """SELECT p.tag, p.kind, p.method, p.description, e.num, p.parcelas, e.amount
               FROM entries e JOIN purchases p ON p.id = e.purchase_id
               WHERE e.month = ? AND p.kind != 'receita'
               ORDER BY p.tag, p.id""", (month,),
        ).fetchall()
    out = [build_summary(month), "", "🧾 DETALHES DOS LANÇAMENTOS", "━━━━━━━━━━━━━━━━━━━━"]
    grouped = {}
    for row in rows:
        grouped.setdefault(row[0], []).append(row)
    for tag, items in grouped.items():
        out.append(f"\n👤 #{tag} · {money(sum(item[6] for item in items))}")
        for _, kind, method, desc, num, parcelas, amount in items:
            icon = METHOD_ICON.get(method) or ("💳" if kind == "cartao" else "💵")
            installment = f" · parcela {num}/{parcelas}" if parcelas > 1 else ""
            out += [f"{icon} {desc}", f"  {money(amount)}{installment}"]
    if not rows:
        out.append("Nenhum gasto avulso ou parcela neste mês.")
    fixed = recurring_for_month(month)
    out += ["", "🔁 DESPESAS FIXAS PREVISTAS", "━━━━━━━━━━━━━━━━━━━━"]
    year, month_number = map(int, month.split('-'))
    last_day = calendar.monthrange(year, month_number)[1]
    for rid, desc, tag, amount, due in fixed:
        out += [f"#{rid} · {desc} · #{tag}",
                f"  {money(amount)} · vence {min(due, last_day):02d}/{month_number:02d}"]
    if not fixed:
        out.append("Nenhuma despesa fixa prevista.")
    return '\n'.join(out)


def last_text(n=10):
    with db() as c:
        rows = c.execute(
            "SELECT id, kind, method, description, tag, total, parcelas, paid_installments FROM purchases"
            " ORDER BY id DESC LIMIT ?", (n,),
        ).fetchall()
    if not rows:
        return "📋 ÚLTIMOS LANÇAMENTOS\n━━━━━━━━━━━━━━━━━━━━\nNenhum lançamento ainda."
    lines = ["📋 ÚLTIMOS LANÇAMENTOS", "━━━━━━━━━━━━━━━━━━━━"]
    for pid, kind, method, desc, tag, total, parcelas, paid in rows:
        icon = "💰" if kind == "receita" else (METHOD_ICON.get(method) or ("💳" if kind == "cartao" else "💵"))
        lines += ["", f"#{pid} {icon} {desc}", f"{money(total)} · #{tag}"]
        if parcelas > 1:
            lines.append(f"{parcelas} parcelas no total" + (f" · {paid} já pagas no cadastro" if paid else ""))
    lines += ["", "Despesas recorrentes ficam no menu 🔁 Despesas fixas."]
    return '\n'.join(lines)
