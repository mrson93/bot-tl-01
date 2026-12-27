import {safeUrl} from './_lib.js';
import {html,money} from './_site.js';

// Listas dos carrosséis do Instagram (página /achados, link da bio).
export const LINK_HOSTS='canaltabarato.com.br,shopee.com.br,amazon.com.br,amzn.to,mercadolivre.com.br';
export const IMAGEM_HOSTS='cf.shopee.com.br,susercontent.com,media-amazon.com,ssl-images-amazon.com,mlstatic.com';
export const GUARDAR=30;
// Curto e sem cópia vencida: com a lista antiga, o "Nº 3" do Story abriria outro produto.
export const CACHE_LISTA='public, max-age=15';

const texto=(v,limite)=>String(v??'').replace(/[<>]/g,'').replace(/\s+/g,' ').trim().slice(0,limite);
const numero=(v)=>{const n=Number(v);return Number.isFinite(n)&&n>0?Math.round(n*100)/100:null;};

export function limparItem(item,i){
  const link=safeUrl(item?.link,LINK_HOSTS);
  const titulo=texto(item?.titulo,140);
  const preco=numero(item?.preco);
  if(!link||!titulo||!preco) return null;
  const queda=Number(item?.queda);
  return {n:i+1,titulo,preco,antes:numero(item?.antes),
    queda:Number.isInteger(queda)&&queda>0&&queda<95?queda:null,media_30d:item?.media_30d===true,
    loja:texto(item?.loja,30),imagem:safeUrl(item?.imagem,IMAGEM_HOSTS)||'',link};
}

export function limparLista(corpo){
  const id=String(corpo?.id||'');
  if(!/^\d{10}-[a-z0-9]{2,20}$/.test(id)) return null;
  const tema=texto(corpo?.tema,80);
  const itens=(Array.isArray(corpo?.itens)?corpo.itens.slice(0,10):[]).map(limparItem);
  if(!tema||!itens.length||itens.some(i=>!i)) return null;
  const criado=Number(corpo?.criado_em);
  return {id,tema,criado_em:Number.isInteger(criado)&&criado>0?criado:Math.floor(Date.now()/1000),itens};
}

export async function garantirTabela(db){
  await db.prepare('CREATE TABLE IF NOT EXISTS achados(id TEXT PRIMARY KEY,tema TEXT NOT NULL,criado_em INTEGER NOT NULL,itens TEXT NOT NULL)').run();
}

export function card(item){
  const imagem=item.imagem
    ?`<img src="${html(item.imagem)}" alt="${html(item.titulo)}" loading="lazy">`
    :'<span class="story-placeholder" aria-hidden="true">🛍️</span>';
  const antes=item.antes&&item.queda
    ?`<small class="achados-antes">${item.media_30d?'média de 30 dias':'antes'}: <s>${html(money(item.antes))}</s> · -${item.queda}%</small>`:'';
  return `<article class="story-offer-card"><div class="story-offer-media"><span class="achados-numero" aria-hidden="true">${item.n}</span>${imagem}</div><div class="story-offer-body"><div class="card-kicker"><span class="source">${item.n}. ${html(item.loja||'Loja')}</span></div><h2>${html(item.titulo)}</h2><span class="price">${html(money(item.preco))}</span>${antes}<a class="buy" href="${html(item.link)}" target="_blank" rel="nofollow sponsored noopener">Ver na loja ↗</a></div></article>`;
}

// Top 5 dos Stories: vale enquanto a sequência pode estar no ar (24 h) e um
// pouco mais, para o intervalo até a próxima. Depois sai da página sozinho.
const TOP5_VALIDADE=26*60*60;

export async function lerTop5(db,agora=Math.floor(Date.now()/1000)){
  try{
    const {results}=await db.prepare("SELECT id,tema,criado_em,itens FROM achados WHERE id LIKE '%-top5' AND criado_em>? ORDER BY criado_em DESC LIMIT 2").bind(agora-TOP5_VALIDADE).all();
    const listas=(results||[]).map(r=>({...r,itens:JSON.parse(r.itens||'[]')}));
    return listas.length?{atual:listas[0],anterior:listas[1]||null}:null;
  }catch(error){
    if(!String(error?.message||error).toLowerCase().includes('no such table')) throw error;
    return null;
  }
}

const hora=(t)=>`${new Date((t-3*3600)*1000).toISOString().slice(11,13)}h`;
const grade=(l)=>`<div class="story-offer-grid achados-lista">${l.itens.map(card).join('')}</div>`;

// A sequência anterior ainda pode estar no ar com os mesmos números 1 a 5.
export function secaoTop5(top5){
  if(!top5) return '';
  const {atual,anterior}=top5;
  return `<section id="top5"><h2 class="achados-tema">${html(atual.tema)} <small>· Stories das ${hora(atual.criado_em)}</small></h2>${grade(atual)}${anterior?`<details class="achados-anteriores"><summary>${html(anterior.tema)} · Stories das ${hora(anterior.criado_em)}</summary>${grade(anterior)}</details>`:''}</section>`;
}
