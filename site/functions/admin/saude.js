import {adminIdentity} from '../_admin.js';
import {PAINEL_CSS,navegacao,negado} from '../_painel.js';
import {html,responseHtml,STYLESHEET} from '../_site.js';

export function paginaSaude(email) {
  return `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Saúde do bot | Tá Barato</title><link rel="stylesheet" href="${STYLESHEET}"><link rel="stylesheet" href="${PAINEL_CSS}"><script type="module" src="/admin-saude.js?v=20261227-1"></script></head><body class="admin-body"><main class="admin-page painel">${navegacao('saude')}<header class="admin-head"><div><p class="eyebrow">PAINEL</p><h1>Saúde do bot</h1><p>Conectado como ${html(email)}</p></div></header>
<div class="painel-filtros"><button type="button" id="saude-atualizar">Atualizar</button><p id="painel-situacao" role="status">Carregando…</p></div>
<div id="painel-conteudo" hidden>
<section id="saude-geral" class="saude-geral" aria-live="polite"></section>
<div class="painel-grade">
<section class="painel-cartao"><h2>Bot</h2><ul id="s-bot" class="saude-lista"></ul></section>
<section class="painel-cartao"><h2>Agenda de hoje</h2><ul id="s-agenda" class="saude-lista"></ul></section>
<section class="painel-cartao"><h2>Lojas</h2><ul id="s-lojas" class="saude-lista"></ul></section>
<section class="painel-cartao"><h2>Canais</h2><ul id="s-canais" class="saude-lista"></ul></section>
<section class="painel-cartao"><h2>Extensão no Mac</h2><ul id="s-extensao" class="saude-lista"></ul></section>
<section class="painel-cartao"><h2>Banco e filas</h2><ul id="s-banco" class="saude-lista"></ul></section>
<section class="painel-cartao"><h2>Publicações por hora</h2><div id="g-horas" class="grafico"></div><p class="painel-nota">Últimas 24 horas: ofertas, alertas de cupom e divulgações.</p></section>
<section class="painel-cartao"><h2>Uso do banco por dia</h2><div id="g-banco" class="grafico"></div><p class="painel-nota">Em % do limite gratuito de 5 milhões de linhas lidas. O dia do banco vira às 21h.</p></section>
<section class="painel-cartao"><h2>Por que ofertas ficaram de fora</h2><div id="g-rejeicoes"></div><p class="painel-nota">Últimas 24 horas. A mesma oferta conta de novo a cada rodada.</p></section>
</div>
</div></main></body></html>`;
}

export async function onRequestGet({request,env}) {
  const identity=await adminIdentity(request,env);
  if(!identity) return negado();
  const page=responseHtml(paginaSaude(identity.email),200,'no-store');
  page.headers.set('X-Robots-Tag','noindex, nofollow');
  return page;
}
