"""Despesas recorrentes, parcelas pendentes e orçamento disponível."""
import calendar
from .database import db
from .utils import add_months, current_month, money, norm_tag, parse_month, today


def save_recurring(description, amount, tag="eu", due_day=1, start_month=None):
    if not description.strip() or len(description) > 200:
        raise ValueError("Use uma descrição de 1 a 200 caracteres.")
    if not isinstance(amount, int) or not 1 <= amount <= 9_223_372_036_854_775_807:
        raise ValueError("Valor mensal inválido.")
    if not 1 <= due_day <= 31:
        raise ValueError("O dia do vencimento deve estar entre 1 e 31.")
    start_month = parse_month(start_month)
    with db() as c:
        cur = c.execute(
            "INSERT INTO recurring(description, tag, amount, due_day, start_month) VALUES (?,?,?,?,?)",
            (description.strip(), norm_tag(tag), amount, due_day, start_month),
        )
        return cur.lastrowid


def recurring_for_month(month):
    month = parse_month(month)
    with db() as c:
        return c.execute(
            "SELECT id, description, tag, amount, due_day FROM recurring "
            "WHERE start_month <= ? AND (end_month IS NULL OR end_month >= ?) "
            "ORDER BY due_day, id", (month, month),
        ).fetchall()


def stop_recurring(rid, month=None):
    """Mantém o mês de encerramento e o histórico; elimina projeções posteriores."""
    month = parse_month(month)
    with db() as c:
        return c.execute(
            "UPDATE recurring SET end_month = ? WHERE id = ? "
            "AND (end_month IS NULL OR end_month > ?)", (month, rid, month),
        ).rowcount


def recurring_page(page=0):
    with db() as c:
        # Inclui as futuras; as já encerradas ficam apenas no histórico dos relatórios.
        return c.execute(
            "SELECT id, description, amount, due_day, start_month FROM recurring "
            "WHERE end_month IS NULL ORDER BY id DESC LIMIT 9 OFFSET ?", (page * 8,),
        ).fetchall()


def set_reserve(amount):
    if not isinstance(amount, int) or not 0 <= amount <= 9_223_372_036_854_775_807:
        raise ValueError("A reserva deve ser um valor maior ou igual a zero.")
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES ('reserve',?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (amount,))


def get_reserve():
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key='reserve'").fetchone()
    return row[0] if row else 0


def leisure_data(month):
    month = parse_month(month)
    with db() as c:
        income, expenses = c.execute(
            "SELECT COALESCE(SUM(CASE WHEN p.kind='receita' THEN e.amount ELSE 0 END),0), "
            "COALESCE(SUM(CASE WHEN p.kind!='receita' THEN e.amount ELSE 0 END),0) "
            "FROM entries e JOIN purchases p ON p.id=e.purchase_id WHERE e.month=?", (month,),
        ).fetchone()
        history = c.execute(
            "SELECT SUM(e.amount) FROM entries e JOIN purchases p ON p.id=e.purchase_id "
            "WHERE p.kind='receita' AND e.month >= ? AND e.month < ? GROUP BY e.month",
            (add_months(month, -3), month),
        ).fetchall()
    estimate = income == 0 and bool(history)
    basis = sum(row[0] for row in history) // len(history) if estimate else income
    fixed = sum(row[3] for row in recurring_for_month(month))
    reserve = get_reserve()
    available = max(0, basis - expenses - fixed - reserve)
    year, month_number = map(int, month.split('-'))
    days = calendar.monthrange(year, month_number)[1]
    if month == current_month():
        days -= today().day - 1
    return dict(income=income, basis=basis, estimated=estimate, history_count=len(history),
                expenses=expenses, fixed=fixed, reserve=reserve, available=available,
                daily=available // days, weekly=available * min(7, days) // days)


def build_leisure(month):
    month = parse_month(month)
    data = leisure_data(month)
    source = (f"Média de {data['history_count']} mês(es) com receitas nos 3 anteriores"
              if data['estimated'] else "Receitas registradas no mês")
    lines = [f"🎉 SEU ESPAÇO PARA LAZER · {month}", "━━━━━━━━━━━━━━━━━━━━",
             f"Base de renda: {money(data['basis'])}", source,
             "", f"− Gastos e parcelas: {money(data['expenses'])}",
             f"− Despesas fixas: {money(data['fixed'])}", f"− Reserva mensal: {money(data['reserve'])}",
             "", f"✨ Disponível estimado: {money(data['available'])}",
             f"Em até 7 dias: {money(data['weekly'])}", f"Por dia: {money(data['daily'])}",
             "", "Divisão pelo período restante do mês (inclui hoje)." if month == current_month()
             else "Divisão pelos dias do mês selecionado.",
             "Considera gastos de todas as pessoas cadastradas.",
             "É uma estimativa com os registros atuais; despesas não cadastradas reduzem essa sobra."]
    if not data['basis']:
        lines.append("\n💡 Cadastre sua renda para calcular o disponível.")
    if not data['reserve']:
        lines.append("💡 Defina uma reserva para separar o que deseja guardar.")
    return '\n'.join(lines)


def installments_text(month=None, page=0):
    month = parse_month(month)
    with db() as c:
        rows = c.execute(
            "SELECT p.id,p.description,p.parcelas,MIN(e.num),COUNT(*),SUM(e.amount),MIN(e.month),MAX(e.month) "
            "FROM purchases p JOIN entries e ON p.id=e.purchase_id "
            "WHERE p.kind='cartao' AND p.parcelas > 1 AND e.month>=? "
            "GROUP BY p.id ORDER BY MIN(e.month),p.id LIMIT 9 OFFSET ?", (month, page * 8),
        ).fetchall()
    lines = ["💳 PARCELAS EM ANDAMENTO", "━━━━━━━━━━━━━━━━━━━━", ""]
    for pid, desc, total, next_num, count, balance, first, last in rows[:8]:
        lines += [f"#{pid} · {desc}", f"Próxima: {next_num}/{total} · {first}",
                  f"{count} parcela(s) no cronograma · {money(balance)}", f"Termina em {last}", ""]
    if not rows:
        lines.append("Nenhuma parcela prevista a partir deste mês.")
    lines.append("O cronograma avança pelos meses; não confirma pagamentos bancários.")
    return '\n'.join(lines), len(rows) > 8
