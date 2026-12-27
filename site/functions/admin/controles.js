import {adminIdentity} from '../_admin.js';
import {PAINEL_CSS,navegacao,negado} from '../_painel.js';
import {html,responseHtml,STYLESHEET} from '../_site.js';

export function paginaControles(email) {
  return `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Controles do bot | Tá Barato</title><link rel="stylesheet" href="${STYLESHEET}"><link rel="stylesheet" href="${PAINEL_CSS}"><script type="module" src="/admin-controles.js?v=20261227-1"></script></head><body class="admin-body"><main class="admin-page painel controles">${navegacao('controles')}<header class="admin-head"><div><p class="eyebrow">PAINEL</p><h1>Controles do bot</h1><p>Conectado como ${html(email)}</p></div></header>
<p id="painel-situacao" class="painel-nota" role="status">Carregando…</p>
<div id="painel-conteudo" hidden>
<section id="controles-login" class="painel-alertas" hidden><h2>Entre de novo para alterar</h2><p>Por segurança, mudar um ajuste pede um login feito há menos de 1 hora. Ver os valores continua liberado.</p><p><a href="/cdn-cgi/access/logout">Sair e entrar de novo</a></p></section>
<section class="painel-cartao"><h2>Ritmo do bot</h2><div id="c-modo" class="controle-modos" role="radiogroup" aria-label="Ritmo do bot"></div></section>
<div id="c-categorias"></div>
<section class="painel-cartao"><h2>Últimas alterações</h2><ul id="c-historico" class="saude-lista"></ul></section>
</div>
<div id="controles-barra" class="controles-barra" hidden><strong id="controles-total"></strong><button type="button" id="controles-descartar">Descartar</button><button type="button" id="controles-revisar" class="principal">Revisar</button></div>
<dialog id="controles-dialogo" aria-labelledby="dialogo-titulo"><h2 id="dialogo-titulo">Confirma as alterações?</h2><ul id="dialogo-lista"></ul><p id="dialogo-aviso" role="status"></p><div class="dialogo-botoes"><button type="button" id="dialogo-voltar">Voltar</button><button type="button" id="dialogo-confirmar" class="principal">Confirmar</button></div></dialog>
</main></body></html>`;
}

export async function onRequestGet({request,env}) {
  const identity=await adminIdentity(request,env);
  if(!identity) return negado();
  const page=responseHtml(paginaControles(identity.email),200,'no-store');
  page.headers.set('X-Robots-Tag','noindex, nofollow');
  return page;
}
