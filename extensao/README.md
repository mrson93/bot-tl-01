# Extensão: Tá Barato · Ofertas (Mercado Livre + Amazon)

Uma extensão só (versão 2.0, 13/12/2026) no lugar de `extensao-mercadolivre`
e `extensao-amazon`. Faz tudo o que as duas faziam, com um token só e uma
janela só.

## O que ela faz

| Rotina | Quando | Para onde vai |
|---|---|---|
| ML · mais vendidos (4 categorias em rodízio) + página Ofertas | de hora em hora | `/api/ml-list` |
| ML · cupons públicos de campanha | a cada 30 min | `/api/ml-coupons` |
| ML · cupons com hora marcada (até 31/12/2026) | a cada 15 min, ou a cada minuto perto do resgate | `/api/ml-campanha` |
| ML · produtos de catálogo do monitor de preços | de hora em hora | `/api/ml-monitor` |
| Amazon · lista de ideias "Ofertas" (cópia para o bot) | a cada 30 min | `/api/amazon-list` |
| Amazon · busca nas Ofertas do Dia (se ligada) | a cada 60 min | `/api/amazon-deals` |
| Amazon · checkbox "Adicionar às Ofertas" e filtros | nas páginas da Amazon | lista de ideias na Amazon |
| Amazon · limpeza da lista (máx. 400 produtos) | a cada 3 dias, na 1ª página da Amazon aberta | lista de ideias na Amazon |

Os detalhes de cada loja continuam valendo como descritos em
`extensao-mercadolivre/README.md` e `extensao-amazon/README.md`: o que é lido,
o que é enviado, os filtros e a limpeza.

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
  mesma aba de segundo plano.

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
5. Remova as duas extensões antigas. Se ficarem as três, cada leitura é
   feita duas vezes.
6. Clique em **Agora** na linha "ML · mais vendidos" e na linha "Amazon ·
   lista de ofertas" e confira os ✓.

Se você mudou as categorias do Mercado Livre na extensão antiga, cole-as de
novo. Em branco, a extensão usa as mesmas categorias do bot.

## Arquivos

- `fundo.js`: agenda os alarmes das duas lojas, despacha cada alarme e cada
  botão para a rotina certa e dispara o envio atrasado.
- `comum.js`: token, envio ao site, aviso de status, trava e esperas.
- `mercadolivre/rotinas.js`: as quatro rotinas do Mercado Livre e a aba
  compartilhada. Os arquivos `leitura.js`, `cupons.js`, `campanha.js` e
  `monitor.js` são os leitores de página, sem mudança.
- `amazon/rotinas.js`: a lista e a busca automática. `listagem.js` (checkbox
  e filtros), `limpeza.js` e `escolha.js` são os mesmos de antes.
- `janela.html` e `janela.js`: a janela do ícone.

Depois de atualizar os arquivos, clique em **Recarregar** (↻) na extensão.
