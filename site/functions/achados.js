import {SITE,footer,head,header,html,money,responseHtml} from './_site.js';

function card(item){
  const imagem=item.imagem
    ?`<img src="${html(item.imagem)}" alt="${html(item.titulo)}" loading="lazy">`
    :'<span class="story-placeholder" aria-hidden="true">🛍️</span>';
  const antes=item.antes&&item.queda
    ?`<small class="achados-antes">${item.media_30d?'média de 30 dias':'antes'}: <s>${html(money(item.antes))}</s> · -${item.queda}%</small>`:'';
  return `<article class="story-offer-card"><div class="story-offer-media">${imagem}</div><div class="story-offer-body"><div class="card-kicker"><span class="source">${item.n}. ${html(item.loja||'Loja')}</span></div><h2>${html(item.titulo)}</h2><span class="price">${html(money(item.preco))}</span>${antes}<a class="buy" href="${html(item.link)}" rel="nofollow sponsored noopener">Ver na loja ↗</a></div></article>`;
}

const data=(t)=>new Date((t-3*3600)*1000).toISOString().slice(0,10).split('-').reverse().join('/');

export async function onRequestGet({env}){
  let listas=[];
  try{
    const {results}=await env.DB.prepare('SELECT id,tema,criado_em,itens FROM achados ORDER BY criado_em DESC LIMIT 7').all();
    listas=(results||[]).map(r=>({...r,itens:JSON.parse(r.itens||'[]')}));
  }catch(error){
    if(!String(error?.message||error).toLowerCase().includes('no such table')) throw error;
  }
  const [ultima,...antigas]=listas;
  const title='Achados do Instagram | Tá Barato';
  const description='Os links dos achados publicados no Instagram do Tá Barato, na mesma ordem do post.';
  const principal=ultima
    ?`<section><h2 class="achados-tema">${html(ultima.tema)} <small>· ${data(ultima.criado_em)}</small></h2><div class="story-offer-grid">${ultima.itens.map(card).join('')}</div></section>`
    :'<div class="empty"><span>⏳</span><h2>O próximo post sai hoje às 20h</h2><a class="buy" href="/?sort=recent">Ver ofertas recentes</a></div>';
  const anteriores=antigas.map(l=>`<details class="achados-anteriores"><summary>${html(l.tema)} · ${data(l.criado_em)}</summary><div class="story-offer-grid">${l.itens.map(card).join('')}</div></details>`).join('');
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title,description,canonical:`${SITE}/achados`})}</head><body>${header()}<main class="stories-page"><div class="collection-heading"><p class="eyebrow">VISTO NO INSTAGRAM</p><h1>Achados do post</h1><p>Os números são os mesmos dos slides. Toque no produto para abrir na loja.</p></div>${principal}${anteriores?`<h2 class="achados-tema">Posts anteriores</h2>${anteriores}`:''}<p class="stories-note">Preços e estoque podem mudar. Os links podem gerar comissão para o canal, sem custo adicional para você.</p></main>${footer()}</body></html>`,200,'public, max-age=300, stale-while-revalidate=900');
}
