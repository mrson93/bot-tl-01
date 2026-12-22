import {SITE,footer,head,header,html,responseHtml} from './_site.js';
import {card,lerTop5,secaoTop5} from './_achados.js';

const data=(t)=>new Date((t-3*3600)*1000).toISOString().slice(0,10).split('-').reverse().join('/');

export async function onRequestGet({env}){
  let listas=[];
  const top5=await lerTop5(env.DB);
  try{
    const {results}=await env.DB.prepare("SELECT id,tema,criado_em,itens FROM achados WHERE id NOT LIKE '%-top5' ORDER BY criado_em DESC LIMIT 7").all();
    listas=(results||[]).map(r=>({...r,itens:JSON.parse(r.itens||'[]')}));
  }catch(error){
    if(!String(error?.message||error).toLowerCase().includes('no such table')) throw error;
  }
  const [ultima,...antigas]=listas;
  const title='Achados do Instagram | Tá Barato';
  const description='Os links dos achados publicados no Instagram do Tá Barato, na mesma ordem do post.';
  const principal=ultima
    ?`<section id="post"><h2 class="achados-tema">${html(ultima.tema)} <small>· ${data(ultima.criado_em)}</small></h2><div class="story-offer-grid achados-lista">${ultima.itens.map(card).join('')}</div></section>`
    :top5?'':'<div class="empty"><span>⏳</span><h2>O próximo post sai hoje às 20h</h2><a class="buy" href="/?sort=recent">Ver ofertas recentes</a></div>';
  const anteriores=antigas.map(l=>`<details class="achados-anteriores"><summary>${html(l.tema)} · ${data(l.criado_em)}</summary><div class="story-offer-grid achados-lista">${l.itens.map(card).join('')}</div></details>`).join('');
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title,description,canonical:`${SITE}/achados`})}</head><body>${header()}<main class="stories-page"><div class="collection-heading"><p class="eyebrow">VISTO NO INSTAGRAM</p><h1>${top5?'Achados do Instagram':'Achados do post'}</h1><p>Os números são os mesmos ${top5?'dos Stories e dos posts':'dos slides'}. Toque no produto para abrir na loja.</p>${top5&&ultima?'<nav class="achados-atalhos" aria-label="De onde você veio"><a href="#top5">Vim do Story</a><a href="#post">Vim do post</a></nav>':''}</div>${secaoTop5(top5)}${principal}${anteriores?`<h2 class="achados-tema">Posts anteriores</h2>${anteriores}`:''}<p class="stories-note">Preços e estoque podem mudar. Os links podem gerar comissão para o canal, sem custo adicional para você.</p></main>${footer()}</body></html>`,200,'public, max-age=300, stale-while-revalidate=900');
}
