# Plano: 5 melhorias de funcionamento (08/12/2026)

O que já existe e será aproveitado:
- **Relatório diário no privado** (`relatorio.py`): saúde de cada loja por rodada e alerta de "0 cliques com 10+ posts".
- **Aviso de extensão parada** (`telegram-control/src/campanha.js`): só para os cupons do 12.12, depois de 2 h sem leitura, no máximo a cada 6 h.
- **Cota do Buffer** (`buffer_facebook.py` + `turnos.py`): divide o saldo do mês pelos dias restantes, com cota por turno.

## 1. Contador de cliques: saber o que está sendo descartado
Arquivos: `redirector/src/abuse.js`, `redirector/src/index.js`, testes do redirector.
- `shouldRecordClick` passa a devolver o motivo:
  - `ok`
  - `robo` (navegador de robô)
  - `pais` (com o código do país)
  - `limite` (limite de acessos)
  - `repetido` (o mesmo clique em menos de 5 min)
  - `sem_segredo`
- Nova tabela `click_drops(dia, motivo, quantidade)`. Ela é criada sozinha na primeira vez, como já acontece com `abuse_events`. Guarda só contagens: sem IP e sem navegador.
- O `/api/stats` passa a devolver os descartes do período.
- O relatório diário ganha a linha "Links: X cliques contados · Y descartados (robô N, fora do BR N, ...)".
- Depois de 2 ou 3 dias de dados, decidimos se vale afrouxar algum filtro (por exemplo, o navegador interno do Telegram ou o país). **Neste passo nada muda na contagem**, só a medição.

## 2. Shopee fora do ar: aviso e retorno
Arquivos: `shopee.py`/`main.py` (estado), `telegram_poster` (mensagem no privado), testes.
- O bot guarda desde quando a Shopee está falhando em todas as páginas.
- Com mais de 2 h de falha seguida, manda **um** aviso no privado ("API da Shopee fora desde HH:MM: System Error"). Quando ela volta, manda "✅ Shopee voltou às HH:MM".
- Enquanto a API está fora, as rodadas da Shopee ficam mais espaçadas (a cada 30 min em vez de toda rodada), para não gastar tempo e tentativas.
- **Fica de fora:** republicar ofertas antigas da Shopee. Sem a API não dá para conferir se o preço ainda vale, e um preço errado no canal é pior do que menos ofertas.

## 3. Extensão do ML: aviso geral e com o motivo
Arquivos: `extensao-mercadolivre/fundo.js` (1.12.0), `site/functions/api/` (novo `ml-status.js`), `telegram-control/src/campanha.js`, testes.
- A extensão manda ao site o resultado de cada leitura (ok ou o erro, por exemplo "pediu verificação"), usando o mesmo token que já usa.
- O Worker avisa no privado quando:
  - houver **45 min** sem leitura (hoje são 2 h, e só durante a campanha); ou
  - o ML pedir verificação.
- O aviso diz o motivo provável: "o Mercado Livre pediu verificação: abra mercadolivre.com.br no Chrome" ou "sem notícia da extensão: o Mac pode ter dormido".
- O aviso se repete no máximo a cada 3 h. Quando a leitura volta, chega um "✅ voltou".
- Passa a valer para a lista de ofertas e para o monitor de preços, não só para os cupons.

## 4. Cota do X à noite
Arquivos: `buffer_facebook.py`/`buffer_x.py`, `turnos.py`, testes.
- Hoje a cota é de 24 h corridas: o que se gasta de manhã e à tarde faz faltar à noite, que é o horário de mais clique.
- Muda para **reservar a parte da noite**: das chamadas do dia ao Buffer, a manhã e a tarde só podem usar até 55%. O resto fica para depois das 18h.
- O X continua postando só as melhores ofertas, como hoje.

## 5. Resumo diário de funcionamento
Arquivo: `relatorio.py` (o relatório que já chega no privado), testes.

Novas linhas:
- ofertas publicadas por loja no dia;
- horas sem leitura da extensão do ML (vem do item 3);
- posts do X que ficaram sem sair por falta de cota (vem do item 4);
- cliques contados e descartados (vem do item 1).

## Ordem, testes e publicação
1. Código dos 5 itens com testes. Rodar as 3 suítes (Python, site e Worker) e os testes do redirector. Commit local.
2. Peço OK para publicar. Não há migração manual: as tabelas novas se criam sozinhas.
3. Com o OK, a publicação é:
   - `git push` (bot e site);
   - deploy do Worker `telegram-control`;
   - deploy do redirector `ta-barato-links`;
   - recarregar a extensão (1.12.0) no Chrome. **Essa parte é sua.**
4. Conferência no dia seguinte: linhas novas no relatório e descartes do contador.
