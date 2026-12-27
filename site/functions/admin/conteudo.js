import {adminIdentity} from '../_admin.js';
import {PAINEL_CSS,navegacao,negado} from '../_painel.js';
import {html,responseHtml,STYLESHEET} from '../_site.js';

export function paginaConteudo(email) {
  return `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Conteúdo | Tá Barato</title><link rel="stylesheet" href="${STYLESHEET}"><link rel="stylesheet" href="${PAINEL_CSS}"><script type="module" src="/admin-conteudo.js?v=20261227-1"></script></head><body class="admin-body"><main class="admin-page painel conteudo">${navegacao('conteudo')}<header class="admin-head"><div><p class="eyebrow">PAINEL</p><h1>Conteúdo</h1><p>Conectado como ${html(email)}</p></div></header>
<p id="painel-situacao" class="painel-nota" role="status">Carregando…</p>
<div id="painel-conteudo" hidden>
<section id="conteudo-login" class="painel-alertas" hidden><h2>Entre de novo para publicar</h2><p>Por segurança, publicar e aprovar pedem um login feito há menos de 1 hora. Buscar um produto e ver a prévia continua liberado.</p><p><a href="/cdn-cgi/access/logout">Sair e entrar de novo</a></p></section>
<section class="painel-cartao"><h2>Postar produto</h2>
<form id="k-form" class="conteudo-busca"><label for="k-link">Link do produto (Shopee, Amazon, Mercado Livre ou AliExpress)</label><div><input id="k-link" type="text" inputmode="url" autocomplete="off" maxlength="3000" placeholder="Cole aqui o link ou o texto de compartilhar"><button type="submit" class="principal">Buscar</button></div></form>
<div id="k-pedido" aria-live="polite"></div></section>
<section class="painel-cartao"><h2>Threads da semana</h2><div id="k-threads"></div></section>
<section class="painel-cartao"><h2>Publicados pelo painel</h2><ul id="k-recentes" class="saude-lista"></ul></section>
</div>
<dialog id="k-dialogo" class="painel-dialogo" aria-labelledby="k-dialogo-titulo"><h2 id="k-dialogo-titulo"></h2><div id="k-dialogo-corpo"></div><p id="k-dialogo-aviso" role="status"></p><div class="dialogo-botoes"><button type="button" id="k-voltar">Voltar</button><button type="button" id="k-confirmar" class="principal">Confirmar</button></div></dialog>
</main></body></html>`;
}

export async function onRequestGet({request,env}) {
  const identity=await adminIdentity(request,env);
  if(!identity) return negado();
  const page=responseHtml(paginaConteudo(identity.email),200,'no-store');
  page.headers.set('X-Robots-Tag','noindex, nofollow');
  return page;
}
