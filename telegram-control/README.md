# Painel privado pelo Telegram

Este Cloudflare Worker recebe comandos do administrador no mesmo bot que envia
os relatórios. Ele não armazena mensagens, IDs, credenciais de lojas ou dados de
vendas. As configurações operacionais e as dez últimas mudanças ficam em GitHub
Actions Variables, nunca em arquivos ou commits.

Não é necessário domínio próprio. A instalação atual usa
`https://bot-tl-01.SUA_CONTA.workers.dev`; os comandos entram
somente pela rota protegida `/telegram`.

## Comandos

- `/painel` ou `/start`: mostra os controles;
- `/status`: modo e última execução bem-sucedida;
- `/executar`: pede confirmação e inicia uma rodada de ofertas imediatamente;
- `/ritmo economico`: aproximadamente 22 Actions por dia;
- `/ritmo normal`: aproximadamente 53 Actions por dia;
- `/ritmo rapido`: aproximadamente 79 Actions por dia;
- `/pausar`: interrompe bot e monitor sem reservar runner;
- `/retomar`: volta no modo econômico;
- `/relatorio`: solicita o relatório privado imediatamente;
- `/config`: abre lojas, filtros, horários, variedade, relatório e seleção;
- `/distribuicao 30 30 25 15`: ajusta, nessa ordem, as metas percentuais de Shopee, Mercado Livre, Amazon e AliExpress;
- `/historico`: mostra as últimas mudanças feitas pelo painel;
- `/definir NOME VALOR`: alternativa avançada para outras configurações; percentuais são alterados juntos.

Os mesmos controles aparecem como botões. A execução manual pede uma confirmação
antes de chamar o GitHub, pois pode resultar em uma nova publicação. Comandos de grupos, canais ou usuários
diferentes de `TELEGRAM_ADMIN_ID` são ignorados sem resposta.

## Proteções

- o Telegram autentica cada webhook com `TELEGRAM_WEBHOOK_SECRET`;
- remetente, conversa privada e administrador precisam ter o mesmo ID autorizado;
- o corpo aceito tem no máximo 32 KiB;
- modos e configurações estão em listas fechadas, sem edição de arquivos pelo Telegram;
- valores passam por faixas seguras, confirmação e proteção contra desligar todas as lojas;
- tokens, destinos, IDs administrativos e chaves de criptografia não são configuráveis pelo bot;
- o token do GitHub pode acessar somente este repositório;
- erros enviados ao administrador não incluem resposta de API, token ou ID;
- não há banco, analytics, cookies ou `console.log` no controlador.

## Implantação

1. Revise `wrangler.jsonc`, que contém somente o nome do Worker e configurações
   públicas. Tokens e IDs administrativos permanecem em secrets.
2. Crie um token de acesso refinado no GitHub, limitado apenas ao repositório
   `bot-tl-01`, com `Actions: read and write` e `Variables: read and write`.
3. Configure estes seis valores exclusivamente como secrets do Worker:

   - `TELEGRAM_BOT_TOKEN`;
   - `TELEGRAM_ADMIN_ID`;
   - `TELEGRAM_WEBHOOK_SECRET` (valor aleatório, diferente de todos os tokens);
   - `GITHUB_TOKEN`;
   - `GITHUB_BILLING_TOKEN` (token separado: somente este repositório, `Actions: read`,
     `Administration: read and write` e `Plan: read` na conta);
   - `SCHEDULER_SHARED_SECRET` (usado somente entre os dois Workers).

4. Publique o Worker e registre como webhook a URL
   `https://SEU-WORKER.workers.dev/telegram`, enviando o mesmo
   `TELEGRAM_WEBHOOK_SECRET` em `secret_token`.
5. Cadastre os comandos do bot com `setMyCommands` e confirme com `getWebhookInfo`.

Na instalação atual, o token temporário usado para publicar no Cloudflare foi
revogado depois da configuração. O secret `GITHUB_TOKEN` usa o token refinado
`bot-tl-01-control` (sem data de expiração; Actions e Variables em leitura e
escrita). Se for gerado de novo, o valor novo precisa ir para o mesmo secret.

O monitor de franquia é habilitado por `USAGE_MONITOR_ENABLED=true` no
`wrangler.jsonc`. A cada execução do agendador ele confere o relatório de uso
do GitHub e os jobs recentes em uma chamada separada da publicação de ofertas.
O histórico de jobs é conferido em lotes até ficar completo; enquanto houver
execuções pendentes, o monitor sinaliza que a medição ainda não é confiável.
Ele inclui conservadoramente o consumo de Actions
da conta e publica o repositório quando a estimativa chega a 1.980 de 2.000
minutos. O valor inicial de 236 minutos públicos de outubro/2026 é descontado;
nos meses seguintes o desconto é zero. Erros são notificados ao administrador,
mas a troca automática não garante ausência de cobrança: relatórios, jobs e
agendamentos podem atrasar.

Com o repositório público não há limite de minutos: o monitor lê a visibilidade
com o `GITHUB_TOKEN` e para ali. O `GITHUB_BILLING_TOKEN` deixou de ser aceito
(401) em 01/2027 e só precisa ser criado de novo se o repositório voltar a ser
privado; nesse caso o administrador recebe o aviso a cada hora até a troca.

Nunca coloque os seis secrets no `wrangler.jsonc`, em commits, prints ou
mensagens. O arquivo `.dev.vars` é ignorado pelo Git.

## Agendador isolado

O Worker `bot-tl-01-scheduler` funciona como disparador separado, substituindo o
cron que deixou de gerar eventos no controlador principal. Ele chama o controlador por um
Service Binding privado e envia um segredo compartilhado. Não possui rota
pública funcional, não recebe comandos e não conhece as credenciais do GitHub
ou do Telegram. Sua configuração versionada fica em `scheduler/wrangler.jsonc`.

## Funcionamento dos modos

O workflow é iniciado somente pelo painel ou pelo controlador Cloudflare. O controlador consulta
o relógio a cada minuto e despacha o GitHub somente na hora sorteada, sem criar
Actions descartadas. No modo rápido, o intervalo é sorteado entre 8–11 minutos
no pico e 16–22 minutos fora dele.
Se a variável estiver ausente ou inválida, o modo Econômico é usado.

## Configurações operacionais

O painel grava somente variáveis permitidas. É possível controlar:

- ativação, distribuição percentual e páginas consultadas de cada loja;
- desconto, nota, vendas, preço e comissão mínimos;
- início, fim, horários de pico e ofertas por rodada;
- intervalo de um a três minutos entre posts da mesma rodada;
- repetição, queda de preço e proteção contra produtos semelhantes;
- horário do relatório, alertas e falhas consecutivas;
- peso da comissão, validade do histórico e teste A/B.

O Worker agendador verifica o relógio a cada minuto, mas o controlador inicia uma Action apenas quando
chega a hora sorteada da próxima rodada ou do relatório. O botão **Restaurar
padrões** preserva credenciais e o modo de ritmo atual.

Em **Lojas → Ajustar distribuição**, envie quatro números inteiros que somem 100%.
Os padrões são 30% Shopee, 30% Mercado Livre, 25% Amazon e 15% AliExpress.
São metas da seleção, não uma garantia por rodada: quando uma loja não tem oferta
elegível, as demais podem ocupar a vaga. Para desligar uma loja, use seu controle
de ativação.

## Cupons pelo painel

As lojas não entregam cupons pela API (a Shopee só manda campanhas de
categoria), então o site só mostra cupons cadastrados aqui:

    /cupom Loja | CÓDIGO (ou -) | condição | dd/mm | link
    /cupons
    /cupom_apagar <código>

Shopee aceita qualquer link da loja: o site troca pelo link curto de afiliado
(subId `cupom`) no primeiro clique e guarda. Mercado Livre, Amazon e AliExpress
só aceitam o link curto de afiliado (`meli.la`, `amzn.to`,
`s.click.aliexpress.com`). Sem cupom ativo, o item Cupons some do menu e o
bloco da página inicial vira "Menor preço".
