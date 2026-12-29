import {COLUNAS_STATS,JOIN_STATS,statsProntos} from './_offer_stats.js';
import {SITE,footer,head,header,html,label,notFound,offerCard,offerPath,
  responseHtml,shorten,slugify,sqlPrecoVivo} from './_site.js';
import {indexableCollection,indexableStore} from './_indexing.js';
import {categoryIntro} from './_category_intros.js';
import {withPriceLevel} from './api/offers.js';
import {porFaixa} from './_veredito.js';
import {cachedJson} from './_cache_json.js';

const CONFIG={
  category:{column:'category',plural:'categorias',heading:name=>`Ofertas de ${label(name)}`,
    description:name=>`Produtos de ${label(name)} com preço revisado, desconto, avaliação e vendas para comparar.`},
  shop:{column:'shop',plural:'lojas',heading:name=>`Ofertas da loja ${name}`,
    description:name=>`Produtos da ${name} com preço atualizado, desconto e condições para comparar.`}
};

// A lista de lojas e categorias muda pouco; relê-la a cada visita lia a tabela
// inteira de ofertas. Fica guardada na memória do isolate por 10 minutos.
const VALUES_TTL_MS=10*60*1000;
const valuesMemo=new Map();

async function collectionValues(env,column) {
  const memo=valuesMemo.get(column);
  if(memo&&memo.expires>Date.now()) return memo.rows;
  // Os robôs abrem muitas páginas de loja: a lista (que varre o catálogo
  // inteiro) fica 24 h no cache da Cloudflare, além da memória da instância.
  const rows=await cachedJson(`collection-values:${column}`,24*3600,()=>lerValores(env,column));
  valuesMemo.set(column,{rows,expires:Date.now()+VALUES_TTL_MS});
  return rows;
}

async function lerValores(env,column) {
  return (await env.DB.prepare(
    `SELECT DISTINCT ${column} value FROM offers WHERE availability!='unavailable' AND ${column} IS NOT NULL AND TRIM(${column})!=''`
  ).all()).results||[];
}

// Loja que entrou hoje ainda não está na lista de 24 h: confere numa segunda
// lista, de 6 h, antes de responder "não encontrada".
async function acharValor(env,column,slug) {
  const igual=row=>slugify(row.value)===slug;
  return (await collectionValues(env,column)).find(igual)
    ||(await cachedJson(`collection-values-novos:${column}`,6*3600,()=>lerValores(env,column))).find(igual);
}

const POR_PAGINA=100;

export async function collectionPage(env,kind,requestedSlug,pagina=1) {
  pagina=Math.max(1,Math.min(50,Math.floor(Number(pagina))||1));
  const config=CONFIG[kind];
  if(!config) return notFound();
  const selected=await acharValor(env,config.column,requestedSlug);
  if(!selected) return notFound(kind==='category'?'Categoria não encontrada':'Loja não encontrada');

  const clickSince=Math.floor(Date.now()/1000)-86400;
  await statsProntos(env);
  const offers=await env.DB.prepare(`SELECT o.id,o.title,o.price,o.original_price,
    o.discount,o.rating,o.sales,o.shop,o.image_url,o.source,o.category,
    o.published_at,o.cataloged_at,o.last_checked_at,o.last_seen_at,o.availability,o.coupon_code,o.coupon_condition,o.coupon_expires_at,
    o.payment_label,COALESCE(c.quantity,0) clicks_24h,
    ${COLUNAS_STATS} FROM offers o
    LEFT JOIN (SELECT offer_id,COUNT(*) quantity FROM clicks WHERE clicked_at>=? GROUP BY offer_id) c ON c.offer_id=o.id
    ${JOIN_STATS}
    WHERE o.${config.column}=? AND o.availability!='unavailable' AND ${sqlPrecoVivo('o.')} ORDER BY COALESCE(o.last_checked_at,o.published_at) DESC LIMIT ${POR_PAGINA+1} OFFSET ${(pagina-1)*POR_PAGINA}`
  ).bind(clickSince,selected.value).all();
  // Um a mais que a página: diz se existe a próxima.
  const temProxima=(offers.results||[]).length>POR_PAGINA;
  if(temProxima) offers.results=offers.results.slice(0,POR_PAGINA);
  if(pagina>1&&!(offers.results||[]).length) return notFound('Página não encontrada');
  const heading=config.heading(selected.value);
  const description=shorten(config.description(selected.value),155);
  const base=`/${config.plural}/${slugify(selected.value)}`;
  const canonical=`${SITE}${base}${pagina>1?`?pagina=${pagina}`:''}`;
  const paginas=(pagina>1||temProxima)?`<nav class="pagination" aria-label="Páginas">${pagina>1?`<a href="${base}${pagina>2?`?pagina=${pagina-1}`:''}" rel="prev">← Anteriores</a>`:''}<span>Página ${pagina}</span>${temProxima?`<a href="${base}?pagina=${pagina+1}" rel="next">Mais ofertas →</a>`:''}</nav>`:'';
  // As 100 da página saem do índice; só a ordem entre elas muda aqui.
  const rows=porFaixa((offers.results||[]).map(withPriceLevel));
  const total=(pagina-1)*POR_PAGINA+rows.length;
  const indexable=kind==='shop'?indexableStore(total):indexableCollection(total);
  const structured=JSON.stringify({'@context':'https://schema.org','@type':'CollectionPage',
    name:heading,description,url:canonical,mainEntity:{'@type':'ItemList',
      itemListElement:rows.map((offer,index)=>({'@type':'ListItem',position:index+1,
        url:`${SITE}${offerPath(offer)}`}))}}).replace(/</g,'\\u003c');
  const body=rows.length?`<div class="offer-grid collection-grid">${rows.map(offerCard).join('')}</div>`:
    '<div class="empty"><h2>Nenhum produto com preço recente</h2><p>Só listamos ofertas com o preço lido nos últimos 30 dias. Volte em breve para conferir novos achados.</p></div>';
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title:`${shorten(heading,50)} | Tá Barato`,description,canonical,structured,indexable})}</head><body>${header(kind==='category'?'':'offers',kind==='category'?slugify(selected.value):'')}
    <main class="collection-page"><a class="offer-back" href="/">← Todo o catálogo</a><div class="collection-heading"><p class="eyebrow">CATÁLOGO ATUALIZADO</p><h1>${html(heading)}</h1><p>${html(description)}</p><strong>${rows.length} ${rows.length===1?'produto':'produtos'}${pagina>1?` · página ${pagina}`:''}</strong></div>${kind==='category'&&pagina===1?categoryIntro(slugify(selected.value)):''}${body}${paginas}</main>${footer()}</body></html>`,200,undefined,indexable);
}
