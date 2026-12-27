import {adminIdentity} from './_admin.js';
import {PAINEL_CSS,navegacao,negado} from './_painel.js';
import {html,responseHtml,STYLESHEET} from './_site.js';

export function paginaRelatorio(email) {
  return `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Painel | Tá Barato</title><link rel="stylesheet" href="${STYLESHEET}"><link rel="stylesheet" href="${PAINEL_CSS}"><script type="module" src="/admin-painel.js?v=20261227-2"></script></head><body class="admin-body"><main class="admin-page painel">${navegacao('relatorio')}<header class="admin-head"><div><p class="eyebrow">PAINEL</p><h1>Relatório</h1><p>Conectado como ${html(email)}</p></div></header>
<div class="painel-filtros" role="group" aria-label="Período"><button type="button" data-dias="7">7 dias</button><button type="button" data-dias="30" aria-pressed="true">30 dias</button><button type="button" data-dias="84">12 semanas</button><p id="painel-situacao" role="status">Carregando…</p></div>
<div id="painel-conteudo" hidden>
<section id="painel-alertas" class="painel-alertas" aria-label="Atenção" hidden></section>
<section id="painel-numeros" class="painel-numeros" aria-label="Totais do período"></section>
<div class="painel-grade">
<section class="painel-cartao"><h2>Visitas no site</h2><div id="g-visitas" class="grafico"></div></section>
<section class="painel-cartao"><h2>Cliques para as lojas</h2><div id="g-cliques" class="grafico"></div></section>
<section class="painel-cartao"><h2>Vendas</h2><div id="g-vendas" class="grafico"></div></section>
<section class="painel-cartao"><h2>Comissão da Shopee</h2><div id="g-comissao" class="grafico"></div></section>
<section class="painel-cartao"><h2>Cliques por loja</h2><div id="g-lojas"></div><p class="painel-nota">Mercado Livre conta só os cliques do site; os das redes ficam no painel de afiliados de lá.</p></section>
<section class="painel-cartao"><h2>Cliques por rede</h2><div id="g-redes"></div></section>
<section class="painel-cartao"><h2>Cliques a cada 100 posts, por rede</h2><div id="g-taxa"></div><p class="painel-nota">Só redes com pelo menos 2 posts por dia; as outras estão na tabela Redes.</p></section>
<section class="painel-cartao"><h2>Cliques a cada 100 posts, por horário do post</h2><div id="g-horas" class="grafico"></div><p id="painel-horas-nota" class="painel-nota"></p></section>
<section class="painel-cartao"><h2>Mais clicados</h2><div id="t-clicados"></div></section>
<section class="painel-cartao"><h2>Mais vendidos</h2><div id="t-vendidos"></div></section>
</div>
<section class="painel-cartao"><h2>Lojas</h2><div id="t-lojas" class="painel-tabela"></div><p class="painel-nota">Amazon e Mercado Livre não informam vendas por aqui: elas ficam no painel de afiliados de cada um.</p></section>
<section class="painel-cartao"><h2>Redes</h2><div id="t-redes" class="painel-tabela"></div></section>
<details class="painel-cartao"><summary>Números dia a dia</summary><div id="t-dias" class="painel-tabela"></div></details>
<details class="painel-cartao"><summary id="painel-texto-titulo">Relatório completo</summary><pre id="painel-texto"></pre></details>
<p class="painel-nota">Vendas e comissão são o retrato do dia seguinte: incluem pendentes e não mudam se a loja cancelar depois. A comparação com o período anterior usa a média por dia.</p>
</div></main></body></html>`;
}

export async function onRequestGet({request,env}) {
  const identity=await adminIdentity(request,env);
  if(!identity) return negado();
  // Endereço antigo do painel do blog, com a matéria na busca.
  const url=new URL(request.url);
  if(url.searchParams.has('post')) return new Response(null,{status:302,headers:{Location:`/admin/blog${url.search}`,'Cache-Control':'no-store'}});
  const page=responseHtml(paginaRelatorio(identity.email),200,'no-store');
  page.headers.set('X-Robots-Tag','noindex, nofollow');
  return page;
}
