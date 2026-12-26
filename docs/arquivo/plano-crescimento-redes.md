# Crescimento pelas redes (09/12/2026)

Ponto de partida (7 dias até 09/12): 408 links criados e 7 cliques de pessoas
no redirecionador; canal com 82 membros. O painel da Amazon mostra milhares de
cliques, mas quase todos são leituras automáticas dos links (robôs). O que falta
é público, não recurso.

## O que entrou

1. **Placar das redes** (`relatorio.placar_redes`): toda segunda-feira o
   relatório traz, por rede, posts, cliques de pessoas, cliques a cada 100 posts
   e visitas ao site vindas dela. Rede com 20+ posts e nenhum retorno ganha
   "⚠️ … vale pausar?". Vendas por rede não aparecem: a Amazon esconde volumes
   baixos por tag.
2. **Post do dia** (`main.publicar_post_do_dia_se_preciso`): às 21h/22h (BRT),
   a oferta de hoje com maior desconto real (20% a 80%, sem desconto inflado)
   vai ao Bluesky e ao X com "📣 Link e mais ofertas no canal: t.me/CanalTaBarato".
   Uma vez por dia por rede. Configurável: `POST_DO_DIA_ATIVO`,
   `POST_DO_DIA_DIAS`, `POST_DO_DIA_HORAS`. Disparo manual: campanha
   `post_do_dia`.
3. **Shopee**: mínimo de vendas próprio (`SHOPEE_MIN_SALES`, padrão 20; as outras
   lojas seguem em `MIN_SALES`). A nova tentativa no "System Error" já existia.
4. **Cupom "funcionou / não funcionou"**: botões nos posts do canal de cupons
   (bot Python e radar do Worker). O Worker conta (`telegram-control/src/votos.js`,
   tabela `cupom_votos`, criada sozinha; quem votou fica só como resumo SHA-256),
   um voto por pessoa e por cupom, e mostra a contagem nos botões. No site,
   cupom com 3+ "não funcionou" e mais falhas que acertos desce para o fim dos
   ativos e ganha um aviso; com acertos, mostra "👍 N pessoas disseram que funcionou".
5. **Fotos menores no site**: cartões da Shopee usam a versão de 320 px
   (`_tn`, ~40 KB no lugar de ~1 MB). As do Mercado Livre já vinham pequenas.

## O que não deu

- **Ligar os anúncios da landing**: depende do ID do Pixel da Meta e da campanha,
  que são do usuário.
- **Vendas e nota que faltam no site**: Shopee está completa. Amazon (718) e
  Mercado Livre (847) não informam vendas, e a nota só viria pela Creators API
  (bloqueada) ou pela API do ML (403).

## Reserva da Shopee (09/12/2026, noite)

A busca geral da API da Shopee (`productOfferV2` com lista/palavra-chave) passou
a responder "System Error" o tempo todo; a consulta exata de um produto
(`shopId` + `itemId`) e as campanhas seguem funcionando.

- **Site** `GET /api/shopee-reserva` (PUBLISH_TOKEN): produtos da Shopee ativos,
  com preço lido nas últimas 48 h, nota ≥ 4 (ou sem nota), 5+ dias de preço nos
  últimos 30, preço atual 10%+ abaixo da média desses dias e sem publicação nos
  últimos 7 dias. Maior queda primeiro.
- **Bot** (`shopee.buscar_reserva`, `main._ofertas_da_reserva`): se a busca geral
  falha, está em espera ou não traz nenhuma oferta apta, lê a reserva, confere até 8 itens pela consulta exata
  e descarta o que sumiu ou subiu mais de 3%. O resto passa pelos filtros
  normais e disputa a vaga como qualquer oferta. O aviso "API fora" continua.
- **Relatório**: "🛟 Shopee pela reserva: N oferta(s)" no bloco Funcionamento
  (postadas com `origem='reserva'`).

## Horário dos posts e desconto medido da Shopee (09/12/2026, noite)

- **Horário**: o redirecionador devolve `by_post_hour` (links criados e cliques
  que receberam, pela hora do post em Brasília). O placar de segunda-feira ganha
  "Por horário do post": faixas de 3 h com posts, cliques e cliques a cada 100,
  mais "Melhor horário / pior" entre faixas com 10+ posts. Ajustar o horário de
  postagem continua manual (ex.: `HORAS_PICO`).
- **Desconto medido (Shopee)**: `GET /api/shopee-medias` dá a média de 30 dias
  (menor preço de cada dia, 5+ dias) de cada produto da Shopee no site. O bot
  anota `_desconto_medido` (queda sobre essa média) e usa o maior entre ele e o
  desconto da loja no filtro e na nota. O post continua mostrando o desconto da
  loja; com 7+ dias de média, o selo "abaixo do preço normal" aparece mesmo
  sem histórico próprio do bot.
