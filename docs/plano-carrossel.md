# Plano: carrossel automático no Instagram (12/12/2026)

Ideia tirada do @gfortunaalves: posts que o público **salva e manda para os
amigos** crescem o perfil mais rápido do que post de venda direta. No nosso caso,
isso é uma lista curta de achados com preço real.

## Como fica o post

Imagens 1080×1350 (4:5, o formato que ocupa mais tela no feed), com 7 slides:

1. **Capa**: um gancho grande com o tema do dia, por exemplo "5 ACHADOS DE CASA
   ABAIXO DE R$ 50", e uma miniatura das 5 fotos. Embaixo, "arrasta pro lado →".
2. **Slides 2 a 6**, um produto em cada:
   - número grande (1 a 5) e foto do produto;
   - nome curto;
   - preço de hoje e média de 30 dias riscada, com o selo da queda (-X%);
   - loja.
3. **Fechamento**:
   - "💾 Salva pra não perder" e "📤 Manda pra quem precisa";
   - "🔗 Links no perfil: canaltabarato.com.br/achados";
   - o canal do Telegram.

**Legenda:**
- o gancho e a lista numerada (nome e preço);
- "Links no perfil";
- "#ad" e "Preços podem mudar";
- até 5 hashtags.

## Temas (um por dia, em rodízio)

| Tema | Regra |
|---|---|
| Achados de casa abaixo de R$ 50 / R$ 100 | casa e cozinha, com teto de preço |
| Caiu de preço esta semana | maiores quedas reais sobre a média de 30 dias |
| Os mais clicados da semana | cliques dos últimos 7 dias, que já temos no D1 |
| Presentes até R$ 100 | em dezembro, para o Natal; depois, Dia das Mães etc. |
| Achados de cozinha | só cozinha |

Se um tema não tiver 5 produtos bons no dia, o bot passa para o próximo tema.
Se nenhum tiver, ele não posta.

## Como os produtos são escolhidos

O critério é o mesmo dos Reels, que já está pronto no commit dos Reels:
- ofertas dos últimos 7 dias com **queda real** de preço; descontos inflados ficam de fora;
- o bot confere o preço na hora pela API, e o produto precisa ter foto;
- no máximo 2 produtos da mesma categoria e nada que tenha saído num carrossel nos últimos 14 dias;
- Shopee e Amazon (quando a API da Amazon for liberada). O Mercado Livre entra se a consulta funcionar.

## Links: página fixa no site

O Instagram não deixa link clicável na legenda. Por isso:
- **Página nova `canaltabarato.com.br/achados`**: mostra os produtos do último
  carrossel, na mesma ordem e com os mesmos números, cada um com o link de afiliado
  (etiqueta própria `carrossel`, para medir as vendas). Também lista os carrosséis
  dos dias anteriores.
- **Você coloca esse link na bio do Instagram uma vez**, e ele serve para sempre.
- **Fase 2 (opcional)**: "comente QUERO" no post, para a pessoa receber os links
  no Direct. Isso exige ativar os comentários no webhook da Meta. Fica para depois
  de medir a fase 1.

## Quando posta

- **1 carrossel por dia às 20h**. Configurável em `CAROSSEL_HORAS`.
- Somado aos Reels (12h e 19h), fica próximo do ritmo de 2 a 3 posts por dia
  que deu certo para ele.
- Facebook (opcional, `CAROSSEL_FACEBOOK_ATIVO`): o mesmo post como álbum de fotos na página.

## O que será feito (arquivos)

- `carrossel_card.py`: desenha os 7 slides com PIL, reaproveitando as fontes, o
  logo e o download de fotos do `story_card.py`.
- `carrossel.py`: temas, escolha dos produtos, legenda e publicação. A publicação
  usa a API do Instagram para carrossel:
  1. um contêiner por imagem, marcado como `is_carousel_item`;
  2. o contêiner do carrossel com os 7 filhos;
  3. a publicação.
  As imagens ficam no site pelo mesmo caminho das imagens dos Stories.
- `store.py`: tabela `carrosseis`, para não repetir produto em 14 dias e para o relatório.
- `main.py`:
  - chama o carrossel na hora certa;
  - campanha manual `carrossel`, para testar pelo painel;
  - linha no relatório diário.
- Site:
  - `POST /api/achados`, por onde o bot grava a lista;
  - página `/achados`, que lê só a última lista. É uma leitura pequena, para
    não voltar o problema de limite do D1.
- `config.py` e `bot.yml`: `CAROSSEL_ATIVO`, `CAROSSEL_HORAS`,
  `CAROSSEL_FACEBOOK_ATIVO` e `CAROSSEL_HASHTAGS`.
- Testes: slides gerados de verdade, escolha dos produtos, legenda, chamadas da
  API (simuladas), página do site.

## Antes de publicar

- O código fica num commit local, junto com os Reels. Nada vai ao ar sem o seu OK.
- Antes disso, mando para você um carrossel de exemplo, com as 7 imagens.
- Custo: zero. Usa a mesma API do Instagram que já está ligada, e as imagens são geradas pelo próprio bot.
- Sem rótulo de IA: as imagens são cartões gráficos com foto real do produto.

## Situação (12/12/2026)

- **Pronto em commit local**, depois dos commits dos Reels e dos cupons. Nada foi publicado ainda.
- **Depois do push:**
  1. pôr `canaltabarato.com.br/achados` na bio do Instagram;
  2. testar pelo painel com a campanha `carrossel`.
