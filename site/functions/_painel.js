// Partes comuns das páginas do painel administrativo.
export const PAINEL_CSS='/admin-painel.css?v=20261227-5';

const PAGINAS=[['relatorio','/admin','Relatório'],['saude','/admin/saude','Saúde'],['conteudo','/admin/conteudo','Conteúdo'],['controles','/admin/controles','Controles'],['blog','/admin/blog','Blog']];

export function navegacao(atual) {
  return `<nav class="painel-nav" aria-label="Painel">${PAGINAS.map(([id,href,nome])=>
    `<a href="${href}"${id===atual?' aria-current="page"':''}>${nome}</a>`).join('')}<a class="painel-sair" href="/cdn-cgi/access/logout">Sair</a></nav>`;
}

export function negado() {
  return new Response('Painel administrativo protegido pelo Cloudflare Access.',{status:401,headers:{
    'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store','X-Robots-Tag':'noindex, nofollow'}});
}
