# Extensão: Tá Barato · Ofertas (Mercado Livre + Amazon)

Uma extensão só (versão 2.0, 13/12/2026) no lugar de `extensao-mercadolivre`
e `extensao-amazon`. Faz tudo o que as duas faziam, com um token só e uma
janela só.

## O que ela faz

| Rotina | Quando | Para onde vai |
|---|---|---|
| ML · mais vendidos (4 categorias em rodízio) + página Ofertas | a cada 25 min | `/api/ml-list` |
| ML · cupons públicos de campanha | a cada 30 min | `/api/ml-coupons` |
| ML · cupons com hora marcada (até 31/12/2026) | a cada 15 min, ou a cada minuto perto do resgate | `/api/ml-campanha` |
| ML · produtos de catálogo do monitor de preços | de hora em hora | `/api/ml-monitor` |
| Amazon · lista de ideias "Ofertas" (cópia para o bot) | a cada 30 min | `/api/amazon-list` |
| Amazon · busca automática: Ofertas do Dia e buscas (se ligada) | a cada 20 min | `/api/amazon-deals` |
| Preço ao vivo das próximas ofertas (as duas lojas) | pergunta ao site a cada 5 min | `/api/conferencia` |
| Preços antigos · releitura lenta (as duas lojas) | até 12 páginas a cada 30 min (6 por loja: as que falharam, as clicadas e as paradas nas listas) | `/api/fila-precos` |
| Amazon · checkbox "Adicionar às Ofertas" e filtros | nas páginas da Amazon | lista de ideias na Amazon |
| Amazon · limpeza da lista (máx. 400 produtos) | a cada 3 dias, na 1ª página da Amazon aberta | lista de ideias na Amazon |

### Dois computadores (desde a 2.8.0)

Com a extensão em dois computadores, só um lê por vez: cada um pergunta ao site
(`/api/extensao-vez`) a cada 2 min. Quem está lendo continua com a vez; se passar
10 min sem aparecer (Mac fechado, computador desligado), o outro assume. O botão
"Ler neste computador" passa a vez na hora, e os botões "Agora" funcionam nos
dois. Dê um nome a cada um na janela da extensão: ele aparece em `/admin/saude`.

### Mercado Livre

Desde 23/11/2026 o Mercado Livre recusa o preço de produtos de catálogo à API
do bot (403 `PA_UNAUTHORIZED_RESULT_FROM_POLICIES`). A extensão lê as páginas
no seu navegador, logado, e o bot usa essa cópia (até 3 h de idade,
`MERCADOLIVRE_COPIA_MAX_HORAS`; cada produto vale 90 min).

- Lê 4 categorias por vez, com pausa de 4 s entre elas, dentro de uma aba do
  Mercado Livre (a sua ou uma na janela do bot, fechada no fim).
- Envia só dados do produto: nome, preços, foto, link, parcelas e loja.
- Desde a 2.9.0, também o cupom de ativar que o anúncio mostra ("R$ 183 com
  Cupom"), no cartão da página de Ofertas e na página do produto lida antes do
  post. Ele não tem código. Cupom por seguir a loja não entra.
- Desde a 2.9.1, diz também quando o preço da página de Ofertas é o do Pix e
  quando o preço mostrado já conta com um cupom ("com Cupom" ao lado do preço).
- Dos cupons, só os públicos de campanha. Os de seguidor, de loja e da aba
  "Meus cupons" são pessoais e ficam de fora.

### Amazon

- **Checkbox "Adicionar às Ofertas":** usa a mesma chamada do botão da Amazon
  (`/create/api/addToList`), um produto por vez. Fica vermelho se a Amazon
  recusar; a mensagem aparece ao passar o mouse.
- **Limpeza:** a lista aceita no máximo 400 produtos. A cada 3 dias saem os que
  perderam a promoção e os com desconto abaixo de 20% que não são populares.
  Produto adicionado nas últimas 24 h nunca sai.
- **Cópia da lista:** a Amazon recusa boa parte das leituras vindas do GitHub;
  o bot usa a cópia com até 90 min (`AMAZON_LISTA_SITE_MINUTOS`).
- **Busca automática:** uma página por vez, em rodízio (Ofertas do Dia e buscas
  por palavra, em `amazon/escolha.js`), lendo a cada tela rolada. Nas buscas só
  vale o preço riscado e produto com 50+ compras no mês. Envia até 40 produtos com desconto de 20% ou mais, calculado do
  preço "de" da própria Amazon. O bot ignora leitura com mais de 2 h.
- **Qual página rende:** a tabela `amazon_leituras` do site guarda, por página,
  quantos produtos foram lidos e quantos passaram.

### O que melhorou em relação às duas antigas

- **Um token só.** O site aceita o `ML_LIST_TOKEN` ou o `AMAZON_LIST_TOKEN`
  em todos os endereços da extensão. Cole qualquer um dos dois.
- **Resumo no topo da janela.** Cada rotina mostra o último envio (✓ ou ✗) e
  tem o botão "Agora".
- **A Amazon tem as proteções que antes só o Mercado Livre tinha:**
  - recupera o envio atrasado ao abrir uma página da Amazon (lista sem envio
    há mais de 40 min);
  - não deixa dois envios da mesma rotina rodarem juntos;
  - avisa o site de cada leitura, e o bot manda "Extensão (Amazon) sem ler"
    no Telegram quando ela para.
- **Menos abas.** As rotinas do Mercado Livre que caem na mesma hora usam a
  mesma aba, na janela do bot.
- **Encher reserva (2.4.0).** Antes de fechar o Mac, o botão "Agora" da linha
  "Amazon · encher reserva" lê as 12 páginas em sequência (uns 3 min). O site
  guarda as ofertas por 12 h e o bot as usa por até 24 h com o Mac fechado. Se
  parar antes do fim, um novo clique continua da página seguinte.
- **Buscas que variam (2.5.0).** Continuam 11 por dia: as 5 que mais trouxeram
  produto novo e 6 em rodízio, de uma lista de 40 palavras (`amazon/escolha.js`).
- **Preço ao vivo (2.5.0).** O bot diz quais ofertas devem sair em seguida (até
  8) e a extensão lê a página delas para confirmar preço e estoque
  (`conferencia.js`). Leitura duvidosa não é enviada. Se a Amazon ou o Mercado
  Livre pedir verificação, a leitura para por 2 h.
- **Releitura lenta (2.6.0).** A cada 30 min, até 3 produtos da Amazon e 2 do
  Mercado Livre que já estão no site, receberam clique em 30 dias e estão há
  mais de 24 h sem leitura; os mais clicados primeiro. O site corrige o preço e,
  depois de três leituras seguidas como esgotado, tira a oferta. Se a loja pedir
  verificação, só esta fila para por 24 h (as outras leituras, por 2 h).
- **Produto pedido no painel (2.7.0).** A cada minuto, pergunta ao site se o dono
  colou um link da Amazon ou do Mercado Livre em `/admin/conteudo`. Se colou, abre
  a página uma vez e devolve nome, foto e preço para a prévia. Sem pedido, não
  abre página nenhuma. Shopee e AliExpress não passam por aqui (vão pela API).
- **Janela do bot (2.10.0).** As guias abrem numa janela só da extensão,
  minimizada, e não na que você está usando. Uma página fixa (`trabalho.html`)
  segura a janela enquanto há leitura e (2.11.0) 15 s depois da última ela fecha
  inteira, sem deixar nada minimizado. A janela em que você estiver não é fechada.
  Recarregar a extensão com a janela aberta deixava uma guia em branco minimizada
  (o navegador troca a página da extensão por ela): agora essa também é fechada.
  Reaberta junto com o navegador, minimiza sozinha. Uma guia sua aberta ali faz a janela
  virar sua, e a extensão cria outra. Sem conseguir criar a janela, a guia abre em
  segundo plano na sua, como antes.
- **Guia esquecida (2.3.2).** Se a leitura for interrompida (Mac dormindo,
  extensão recarregada), a guia que sobrou é fechada na rotina seguinte,
  depois de 10 min. Guias suas nunca são fechadas, nem (2.3.3) uma guia que
  uma leitura ainda esteja usando quando o Mac acorda.

## Instalar e trocar as antigas (uma vez)

O Chrome guarda as configurações de cada extensão separadas, por isso as
opções não passam sozinhas das antigas para a nova.

1. Abra `chrome://extensions` (no Brave, `brave://extensions`), com o **Modo
   do desenvolvedor** ligado.
2. Antes de remover as antigas, abra o ícone da extensão da Amazon e anote
   a **Vitrine** e o **Código da lista**, se você mudou o código padrão.
3. Clique em **Carregar sem compactação** e escolha a pasta `extensao`.
4. No ícone da nova extensão:
   - cole o token em **Token do site** e clique em **Salvar token**. Ela
     confere o token na hora com a leitura de cupons;
   - em **Amazon**, preencha a **Vitrine** (e a lista, se mudou) e clique em
     **Salvar**;
   - se a busca automática estava ligada, marque **Buscar ofertas sozinha**
     de novo. O ícone mostra "OFF" enquanto ela estiver desligada.
5. Remova as duas extensões antigas, se ainda estiverem no navegador: com elas
   cada leitura é feita duas vezes. As pastas saíram do projeto em 21/12/2026
   e continuam no histórico do Git.
6. Clique em **Agora** na linha "ML · mais vendidos" e na linha "Amazon ·
   lista de ofertas" e confira os ✓.

Se você mudou as categorias do Mercado Livre na extensão antiga, cole-as de
novo. Em branco, a extensão usa as mesmas categorias do bot.

## Arquivos

- `fundo.js`: agenda os alarmes das duas lojas, despacha cada alarme e cada
  botão para a rotina certa e dispara o envio atrasado.
- `comum.js`: token, envio ao site, aviso de status, trava, esperas e a janela
  do bot.
- `mercadolivre/rotinas.js`: as quatro rotinas do Mercado Livre e a aba
  compartilhada. Os arquivos `leitura.js`, `cupons.js`, `campanha.js` e
  `monitor.js` são os leitores de página, sem mudança.
- `amazon/rotinas.js`: a lista e a busca automática. `listagem.js` (checkbox
  e filtros), `limpeza.js` e `escolha.js` são os mesmos de antes.
- `janela.html` e `janela.js`: a janela do ícone.
- `trabalho.html` e `trabalho.js`: a página fixa da janela do bot.

Depois de atualizar os arquivos, clique em **Recarregar** (↻) na extensão.
