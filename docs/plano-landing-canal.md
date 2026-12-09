# Plano: landing page do canal para anúncios (08/12/2026)

**Objetivo:** levar quem vem de anúncio (Meta) para o @CanalTaBarato e medir o custo por **entrada no canal**, não por clique.

**O que já existe:** `/comecar`, a página da bio com 4 caminhos (canal, alertas, preços, cupons). Ela continua igual. A landing page é outra coisa: um objetivo só e um botão só.

## 1. A página `/entrar`
Arquivos: `site/functions/entrar.js` (novo), `site/public/entrar.js` (script da página), CSS, testes.
- Uma tela, sem menu:
  - título e promessa;
  - **3 ofertas reais de hoje**, com o selo de preço que o site já calcula;
  - 3 provas curtas: preço conferido no histórico, cupons com hora marcada, sem spam;
  - **um botão grande "Entrar no canal"**.
- O número de inscritos só aparece se passar de um mínimo configurável. Canal pequeno não passa confiança.
- A página fica com `noindex`, porque é página de anúncio e não deve competir no Google. Também fica fora do sitemap.
- Página leve (sem imagens pesadas), para carregar rápido no celular.

## 2. Quatro versões para testar (`/entrar?v=a`, `b`, `c`, `d`)
Cada anúncio aponta para uma versão. Muda só o título e as provas:
- **a · Preço conferido:** "Ofertas que a gente confere antes de postar: se o desconto é falso, não vai pro canal".
- **b · História de economia:** "Paguei R$ X num produto que custava R$ Y": um caso real, tirado do histórico.
- **c · Cupons:** "Cupons do Mercado Livre e da Shopee avisados na hora em que liberam".
- **d · Simples:** "As melhores ofertas do dia no seu Telegram. Grátis."

Sem `?v`, a página mostra a versão **a**.

## 3. Medição sem dados pessoais
- **Visitas e cliques por versão:** tabela `lp_metricas(dia, versao, visitas, cliques)`, no mesmo esquema da contagem da página inicial (deduplicação temporária com HMAC, sem IP).
- **Entradas no canal por versão:**
  - Cada versão tem o **seu próprio link de convite** do Telegram (`t.me/+...`), criado pelo bot do canal com o nome da versão.
  - O Worker passa a receber as atualizações de membros do canal (`chat_member`). Quando alguém entra por um desses links, ele soma 1 em `canal_entradas(dia, link, entradas)`. Não guarda quem entrou.
  - **Precisa de duas coisas:**
    - o bot ser admin do canal com a permissão "convidar usuários";
    - incluir `chat_member` nas atualizações do webhook do Worker. Eu faço isso pelo código do Worker, sem você mexer em token.
- **Comando no privado do bot, `/convites`:**
  - cria os 4 links na primeira vez;
  - depois mostra, por versão: visitas → cliques → entradas, com as taxas e o total dos últimos 7 dias.
- **Relatório diário:** uma linha no bloco "⚙️ FUNCIONAMENTO" com as visitas, os cliques e as entradas do dia por versão.

## 4. Pixel da Meta (opcional, só com consentimento)
- Só entra se você me passar o **ID do pixel** (é público, não é segredo). Ele fica em uma variável do site, `META_PIXEL_ID`.
- Pela LGPD, a página mostra um aviso curto de cookies ("Aceitar / Recusar"). O pixel **só carrega depois de "Aceitar"**:
  - quem aceita conta para o anúncio;
  - quem recusa entra no canal do mesmo jeito, e a nossa contagem própria continua valendo.
- Eventos:
  - `PageView` ao abrir a página;
  - **`Lead` no clique do botão**.

  Com isso, no Gerenciador dá para criar a métrica Leads ÷ Visualizações da página de destino.
- A política de privacidade ganha a seção "Anúncios e Pixel da Meta".
- O script fica em um arquivo próprio (`/entrar.js`), porque o site não aceita script inline. O endereço do Facebook entra na política de segurança (CSP) **só desta página**.

## 5. O que fica com você
- Criar e pagar os anúncios no Gerenciador da Meta e montar os criativos.
- Me passar o ID do pixel, se quiser usar o pixel.
- Confirmar que o bot que posta no canal é admin com a permissão "convidar usuários".

## Fica de fora (para depois)
- Escolha automática da versão vencedora: com os números do `/convites`, você decide qual fica.
- Grupo de WhatsApp: o risco de banimento do número é alto, como o fio do Will mostrou.

## Testes e publicação
1. Rodar as suítes (Python, site e Worker). Commit local.
2. Peço OK para publicar:
   - `git push` (site);
   - deploy do Worker;
   - atualizar o webhook do Worker para receber `chat_member`.
3. Depois de publicar:
   - você manda `/convites` no privado do bot para criar os links;
   - eu abro `/entrar?v=a`, `b`, `c` e `d` e confiro as 4 versões e a contagem.
