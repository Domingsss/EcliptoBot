# Bot financeiro para Telegram

Requer Python 3.10 ou superior.

```bash
python3 -m venv .venv-linux
source .venv-linux/bin/activate
python -m pip install -r requirements.txt
export TELEGRAM_TOKEN="token_do_BotFather"
export OWNER_ID="seu_id_numerico"
python bot.py
```

O bot carrega automaticamente o arquivo `.env` da raiz, mesmo quando iniciado em outro diretório.
Preencha `TELEGRAM_TOKEN` e `OWNER_ID` nesse arquivo, usando `.env.example` como referência.
Variáveis já definidas no ambiente têm prioridade sobre o arquivo.
O banco padrão é `financeiro.db` na raiz do projeto, independentemente do diretório de execução.
O banco existente é mantido e a coluna `method` é migrada automaticamente quando necessário.

## Estrutura

- `bot.py`: ponto de entrada.
- `finance_bot/config.py`: configuração e validação.
- `finance_bot/database.py`: conexões, esquema e gravação transacional.
- `finance_bot/utils.py`: valores monetários, datas e argumentos.
- `finance_bot/reports.py`: consultas e relatórios.
- `finance_bot/handlers.py`: comandos e interação com botões.
- `finance_bot/app.py`: montagem e execução da aplicação.
- `tests/`: testes sem acesso ao Telegram ou ao banco real.

Use `/start` ou `/menu`. Atalhos: `/salario 5000`, `/gasto 45,90 Almoço #eu`,
`/cartao 1200 6x Notebook #pai`, `/resumo 11/2026`, `/relatorio`, `/ultimos 10`, `/apagar ID`.
As parcelas aceitas vão de 1 a 60. O relatório automático é enviado às 09h no primeiro dia
no fuso configurado. `CARD_CLOSING_DAY=0` desativa o fechamento; valores de 1 a 31
fazem compras posteriores ao dia indicado começarem no mês seguinte.

```bash
python3 -m unittest discover -s tests -v
```

A pasta `bottelgram - Copia` é uma cópia antiga preservada e não participa da aplicação.
O token anteriormente presente no código deve ser revogado no BotFather e substituído.

## Execução pelo VS Code no Linux

O ambiente Linux fica em `.venv-linux`; `.venv` contém o ambiente antigo do Windows.
Selecione `.venv-linux/bin/python` em **Python: Select Interpreter**.
Para depurar, use a configuração **Bot financeiro** (F5). Ela carrega as variáveis de
um arquivo `.env` na raiz, que pode ser criado a partir de `.env.example`.
No terminal, exporte as variáveis conforme o exemplo acima e execute
`.venv-linux/bin/python bot.py`. Também é possível executar
`.venv-linux/bin/python -m finance_bot.app` ou o arquivo `finance_bot/app.py` diretamente.

## Novos recursos

### Compras já em andamento

No menu, abra **Parcelas em andamento → Compra já em andamento**, ou use `/andamento`.
Informe o valor **total original**, o total de parcelas, quantas já foram pagas,
o mês da próxima parcela e a descrição. O cadastro só é salvo depois da confirmação.

Exemplo: compra de R$ 1.000 em 10 parcelas, das quais 6 já foram pagas.
O bot agenda apenas as parcelas **7/10, 8/10, 9/10 e 10/10**, de R$ 100.
As seis anteriores não entram novamente nos gastos. O primeiro mês é escolhido por você;
o dia de fechamento do cartão não altera esse mês informado.
Se a compra já estiver cadastrada pelo fluxo antigo, remova o lançamento antigo antes
de cadastrá-la novamente, para não duplicar o compromisso.
A tela `/parcelas` acompanha o cronograma por mês, sem confirmar quitações bancárias.

### Despesas fixas

Abra **Despesas fixas → Nova despesa fixa**, ou use `/fixo`.
Informe mensalidade, vencimento, primeiro mês e descrição (opcionalmente com `#pessoa`).
Assinaturas, aluguel e outras despesas aparecem como **previsões** em todos os meses
posteriores, até o encerramento. O vencimento usa o último dia do mês quando necessário.
Consultar relatórios várias vezes não cria lançamentos duplicados.

Use `/fixos` para consultar e encerrar uma despesa. O encerramento preserva o mês atual
e os meses anteriores e remove as previsões futuras. Para mudar um valor, encerre o
cadastro e crie outro com início no próximo mês. Não registre a mesma mensalidade também
como gasto avulso: a previsão fixa já está incluída nos totais.

### Disponível para lazer

Abra **Disponível para lazer**, ou use `/lazer [MM/AAAA]`.
A conta é: **renda − gastos e parcelas do mês − despesas fixas − reserva mensal**,
com resultado mínimo de zero. Inclui todas as pessoas cadastradas.
Se não houver receita no mês selecionado, usa a média dos meses com receitas dentro
dos **três meses anteriores**, identificando a renda como estimada. Sem qualquer receita
nessa janela, não presume uma renda disponível.

O botão **Definir reserva mensal** permite separar uma quantia antes dessa conta;
zero desativa a reserva. Esse valor se aplica a todas as estimativas mensais, inclusive
consultas de outros meses. As divisões por dia e por até sete dias consideram os dias
restantes do mês atual, incluindo hoje; nos outros meses, usam o mês inteiro.
Os valores dependem das despesas cadastradas e não confirmam saldo bancário.

### Mensagens

O menu abre com um painel financeiro do mês. Resumos e relatórios usam títulos em
negrito, seções e blocos de valores. Descrições são escapadas para não quebrar a
formatação HTML, e relatórios longos são divididos respeitando emojis e o limite do Telegram.

As tabelas existentes são preservadas; a atualização do esquema é automática na
próxima inicialização. Novos módulos: `planning.py`, `feature_handlers.py` e `presentation.py`.
