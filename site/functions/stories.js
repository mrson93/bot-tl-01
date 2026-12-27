import {SITE,ageLabel,footer,head,header,html,money,responseHtml} from './_site.js';
import {CACHE_LISTA,lerTop5,secaoTop5} from './_achados.js';
import {numerosRecentes} from './_story_numeros.js';

const STORY_LIFETIME=24*60*60;

function card(story,now,numero) {
  const source=story.shop||story.source||'Instagram';
  const image=story.image_url
    ?`<img src="${html(story.image_url)}" alt="${html(story.title)}" loading="lazy">`
    :'<span class="story-placeholder" aria-hidden="true">🛍️</span>';
  return `<article class="story-offer-card"><div class="story-offer-media">${numero?`<span class="achados-numero story-numero">${numero}</span>`:''}${image}</div><div class="story-offer-body"><div class="card-kicker"><span class="source">${html(source)}</span><time>${html(ageLabel(story.published_at,now))}</time></div><h2>${html(story.title)}</h2><span class="price">${html(money(story.price))}</span><a class="buy" href="/story-go/${encodeURIComponent(story.media_id)}" target="_blank" rel="nofollow sponsored noopener">Ver esta oferta ↗</a></div></article>`;
}

export async function onRequestGet({env}) {
  const now=Math.floor(Date.now()/1000);
  let stories=[];
  const top5=await lerTop5(env.DB,now);
  try {
    const result=await env.DB.prepare(`SELECT s.media_id,s.offer_id,s.title,s.price,s.published_at,s.link,
      o.image_url,o.shop,o.source
      FROM instagram_story_offers s
      LEFT JOIN offers o ON o.id=s.offer_id
      WHERE s.published_at>=? AND s.expires_at>?
        AND (o.availability IS NULL OR o.availability!='unavailable')
      ORDER BY s.published_at DESC LIMIT 48`).bind(now-STORY_LIFETIME,now).all();
    stories=result.results||[];
  } catch (error) {
    if(!String(error?.message||error).toLowerCase().includes('no such table')) throw error;
  }
  const numeros=stories.length?await numerosRecentes(env.DB,now-STORY_LIFETIME-3600):new Map();
  const canonical=`${SITE}/stories`;
  const title='Ofertas dos Stories do Instagram | Tá Barato';
  const description='Encontre as ofertas publicadas nos Stories do Tá Barato nas últimas 24 horas.';
  const content=stories.length
    ?`<div class="story-offer-grid">${stories.map(story=>card(story,now,numeros.get(story.link))).join('')}</div>`
    :top5?'':'<div class="empty"><span>⏳</span><h2>Nenhum Story ativo agora</h2><p>Veja as ofertas mais recentes do canal enquanto preparamos os próximos Stories.</p><a class="buy" href="/?sort=recent">Ver ofertas recentes</a></div>';
  const telegram=`<section class="stories-telegram"><div><p class="eyebrow">OFERTAS EM TEMPO REAL</p><h2>Entre no canal gratuito do Telegram</h2><p>Receba as oportunidades assim que forem encontradas e não dependa do algoritmo das redes sociais.</p></div><a class="buy" href="https://t.me/CanalTaBarato" rel="noopener noreferrer">Entrar no Telegram ↗</a></section>`;
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title,description,canonical})}</head><body>${header()}<main class="stories-page"><div class="collection-heading"><p class="eyebrow">VISTO NO INSTAGRAM</p><h1>Ofertas dos Stories</h1><p>As ofertas publicadas nas últimas 24 horas aparecem aqui, com as mais recentes primeiro. Procure o produto ou o número que você viu no Story.</p>${stories.length?`<strong>${stories.length} ${stories.length===1?'oferta ativa':'ofertas ativas'}</strong>`:''}</div>${secaoTop5(top5)}${telegram}${content}<p class="stories-note">Preços e estoque podem mudar. Os links podem gerar comissão para o canal, sem custo adicional para você.</p></main>${footer()}</body></html>`,200,CACHE_LISTA);
}
