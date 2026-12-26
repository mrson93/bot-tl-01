# Plano: selos de preço e economia contra o preço normal (08/12/2026)

Ideia tirada do muitobarato.app: mostrar se o preço é bom de verdade comparando com o que nós vimos, e não com o "de/por" da loja.

## O que já existe
- **Posts:**
  - "📉 Menor preço que vimos nos últimos N dias" (histórico próprio do bot, 30 dias, menor preço de cada dia);
  - "📉 Menor preço em N dias, segundo a Amazon";
  - "📉 Baixou de R$ X desde o nosso último post".
- **Site, cards:** selos 🟢 Preço baixo / 🟡 Na média / 🔴 Preço alto, comparando com os últimos 30 dias (`priceLevel` em `site/functions/api/offers.js`).
- **Site, página da oferta:** veredito "Melhor preço observado / Abaixo da média / Acima da média", com menor preço e média dos 30 dias.

## O que falta (e este plano faz)

### 1. Bot: "abaixo do preço normal" nos posts
Arquivos: `store.py`, `telegram_poster.py` (o Bluesky já usa a mesma linha), testes.
- `store.historico_preco` passa a devolver também a **mediana** dos menores preços diários (o "preço normal").
- O histórico do bot passa de 30 para **90 dias**. É uma linha por produto por dia no banco local, pouco espaço.
- Nova linha no post quando **não** cabe "menor preço":
  - texto: "📊 R$ 40 abaixo do preço normal (R$ 189 nos últimos N dias)";
  - só com pelo menos 7 dias observados e o preço 5% ou mais abaixo da mediana.
- A ordem de prioridade continua: "baixou desde o último post" → selo da loja → "menor preço que vimos" → "abaixo do preço normal". Sai **uma** linha só.

### 2. Bot: desconto inflado
Desconto inflado é quando a loja anuncia um desconto de 20% ou mais, mas o preço de hoje não está nem 3% abaixo do preço normal que vimos (com pelo menos 7 dias observados).
- **No post:** sai o "De ~~R$ X~~ por" e o "% OFF" da loja. Fica só o preço, para não repetir um desconto que nós sabemos que não é real.
- **Na escolha:** a oferta ganha uma penalidade na nota (`pontuacao`), para as ofertas de verdade passarem na frente.
- **Não é rejeitada por enquanto.** Na Shopee muita coisa vive com "de/por" fixo, e cortar tudo de uma vez pode derrubar o volume. O relatório diário passa a contar quantas apareceram. Com alguns dias de números, decidimos se vale rejeitar.

### 3. Site: selo "Desconto inflado" e preço normal
Arquivos: `site/functions/api/offers.js`, `site/functions/_site.js`, `site/public/app.js`, `site/functions/oferta/[id].js`, CSS, testes.
- **Cards:** quando a loja anuncia 20% ou mais e o nível é "na média" ou "alto", o card mostra 🟠 **Desconto inflado** no lugar do "−45%", e o preço riscado some.
- **Página da oferta:**
  - novo item "Preço normal (mediana)" ao lado de "Menor observado" e "Média";
  - linha "R$ X abaixo do normal" quando for o caso;
  - veredito novo "Desconto da loja inflado", com a explicação.
- Tudo usa o histórico que o site já guarda (`offer_prices`). Não precisa de tabela nova.

### 4. Medição
No bloco "⚙️ FUNCIONAMENTO" do relatório, uma linha nova: "Selos: N posts com 'abaixo do normal' · M ofertas com desconto inflado (de/por escondido)".

## Fica de fora (para depois)
- Rejeitar automaticamente as ofertas com desconto inflado: decidimos com os números do item 4.
- Comparar o mesmo produto entre lojas.
- Os votos "funcionou / não funcionou" nos cupons.

## Testes e publicação
1. Rodar as suítes (Python, site e Worker). Commit local.
2. Peço OK para publicar. Só `git push`: não há Worker, migração nem extensão envolvidos.
