# Passo a passo: anúncio do canal no Meta (19/12/2026)

Objetivo: trazer gente nova para o @CanalTaBarato e medir **quanto custa cada entrada no canal**.

## 1. Pegar os criativos (no Mac)
1. No Terminal, na pasta do projeto, rode `python3 criativos_anuncio.py`.
2. Abra a pasta `criativos/<data de hoje>/`. Cada tema tem `feed-1080x1080.jpg`, `story-1080x1920.jpg` e `textos.txt`.
3. Para o teste, use o tema **geral** (ou **eletronicos**).
4. No fim do `textos.txt`, confira a lista "Ofertas usadas": se algum produto parecer estranho, gere de novo outro dia ou use outro tema.

Os criativos usam preços da semana. Gere de novo a cada 7 dias, para os preços não ficarem velhos.

## 2. (Opcional) Pixel da Meta
1. No Gerenciador de Eventos (business.facebook.com/events_manager), crie um **Pixel** (Conectar dados → Web).
2. Copie o **ID do Pixel** (só números) e me mande. Ele é público, não é senha.
3. Eu cadastro o ID no site. A página `/entrar` passa a pedir consentimento e manda `PageView` e `Lead` (clique em "Entrar no canal").

Sem o Pixel o teste funciona do mesmo jeito: a nossa contagem própria (`/convites`) continua valendo.

## 3. Criar a campanha (Gerenciador de Anúncios: adsmanager.facebook.com)
1. **+ Criar** → objetivo **Tráfego** (ou **Leads**, se já tiver o Pixel com o evento Lead).
2. **Campanha:** nome "Canal Tá Barato – teste dez/26". Orçamento no nível do conjunto.
3. **Conjunto de anúncios:**
   - Local da conversão: **Site**.
   - Orçamento: **R$ 20 por dia**, com data de término em **7 dias**.
   - Público: **Brasil**, **18 a 55 anos**, todos os gêneros, sem interesses (deixe o **Advantage+** escolher).
   - Posicionamentos: **Advantage+** (automático).
4. **Anúncio 1 – "preços que saíram":**
   - Formato: imagem única. Envie o **feed** e, no posicionamento de Stories/Reels, o **story**.
   - Texto principal, título e descrição: copie do bloco "Anúncio 1" do `textos.txt`.
   - Botão: **Saiba mais**.
   - Link do site: o do Anúncio 1 (`.../entrar?v=b&utm_...`).
5. **Anúncio 2 – "intenção de compra":** duplique o Anúncio 1, troque o texto pelo bloco "Anúncio 2" e o link pelo `.../entrar?v=c&utm_...`.
6. Revise e **Publicar**. O Meta leva de algumas horas a 1 dia para aprovar.

## 4. Acompanhar (a partir do 2º dia)
1. No privado do bot do Telegram, mande **/convites**: mostra visitas → cliques → **entradas no canal** por versão (b e c).
2. No Gerenciador: veja o **valor gasto** por anúncio.
3. **Custo por entrada** = valor gasto ÷ entradas (do /convites).
4. Ou me pergunte "como estão os anúncios?" que eu junto os números.

## 5. Decidir (no 7º dia)
- **Até R$ 1,50 por entrada:** está bom. Desligue o anúncio pior, mantenha o melhor e teste outro tema (eletrônicos, casa).
- **Entre R$ 1,50 e R$ 3:** ajuste o gancho ou o tema antes de aumentar o orçamento.
- **Acima de R$ 3:** pause e me avise; trocamos o criativo.
- Olhe também a comissão no painel de afiliados (ML e Amazon) no período e quantas pessoas **saíram** do canal.

## Cuidados
- Não prometa preço no anúncio além do que está na arte; o aviso "preços do dia" precisa ficar.
- Mantenha "Contém links de afiliado" no texto.
- Comece pequeno (R$ 20/dia). Só aumente depois de ver o custo por entrada.
