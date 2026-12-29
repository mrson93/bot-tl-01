import {sqlPrecoVivo,precoAntigo,tituloCurto} from '../_site.js';
import {json} from '../_lib.js';
import {cachedJson} from '../_cache_json.js';
import {COLUNAS_STATS,JOIN_STATS,statsProntos} from '../_offer_stats.js';
import {condicaoTitulo,termosDeBusca} from '../_busca_texto.js';
import {DIAS_NORMAL} from '../_preco_normal.js';
import {ehInflado,nivelDoPreco,sqlFaixaDoPreco} from '../_veredito.js';

// Filtros e lojas mudam pouco e percorriam a tabela toda a cada visita.
export const FACETAS_CACHE_S=1800;
export const TOTAL_CACHE_S=600;
// Onde o desconto da loja pesa na ordem, o preço medido vem antes: sem isto, 40 das
// 48 primeiras de "Em alta" eram de desconto inflado (28/12/2026). "bons" é a ordem
// de abertura: abaixo do normal, da queda mais nova para a mais velha. "Em alta"
// continua pela procura; só manda para o fim o inflado e o acima do normal.
const FAIXA=sqlFaixaDoPreco();
const SORTS={bons:`${FAIXA},MAX(COALESCE(o.price_changed_at,0),o.published_at) DESC`,recent:'o.published_at DESC',discount:`${FAIXA},o.discount DESC,COALESCE(o.last_checked_at,o.published_at) DESC`,'price-asc':'o.price ASC,COALESCE(o.last_checked_at,o.published_at) DESC','price-desc':'o.price DESC,COALESCE(o.last_checked_at,o.published_at) DESC',rating:'o.rating DESC,COALESCE(o.last_checked_at,o.published_at) DESC',sales:'o.sales DESC,COALESCE(o.last_checked_at,o.published_at) DESC',trending:`(${FAIXA})=2,(COALESCE(c.quantity,0)*20+o.discount*.7+COALESCE(o.rating,0)*5+MIN(COALESCE(o.sales,0),100000)/5000.0) DESC,COALESCE(o.last_checked_at,o.published_at) DESC`};
export const titleSearchTerms=value=>termosDeBusca(value);
// Selo de preço do card: a regra única de _veredito.js, com o preço normal que
// _offer_stats.js deixa pronto. Sem 7 dias de histórico não há selo.
export const DIAS_SELO=DIAS_NORMAL;
export function descontoAnunciado(offer) {
  const p=Number(offer?.price),o=Number(offer?.original_price);
  return Math.max(Number(offer?.discount)||0,p>0&&o>p?(1-p/o)*100:0);
}
// Desconto inflado (08/12/2026): a loja anuncia 20%+ de desconto, mas o preço é
// o de sempre. O card troca o "−45%" pelo selo.
export function priceLevel(price,normal,days,anunciado=0) {
  return ehInflado(price,normal,days,anunciado)?'inflado':nivelDoPreco(price,normal,days);
}
export function withPriceLevel({history_days,history_min,history_avg,history_normal,history_normal_days,...offer}) {
  if(offer.title) offer.short_title=tituloCurto(offer);
  // Favorita com preço antigo: aparece, mas sem o desconto daquela época.
  if(precoAntigo(offer)) return {...offer,discount:0,original_price:null,price_level:null};
  return {...offer,price_level:priceLevel(offer.price,history_normal,history_normal_days,descontoAnunciado(offer))};
}
export async function onRequestGet({request,env}) {
  const p=new URL(request.url).searchParams,limit=Math.max(1,Math.min(48,Number(p.get('limit'))||24)),offset=Math.max(0,Math.min(5000,Number(p.get('offset'))||0));
  const requestedHours=Math.max(0,Math.min(720,Number(p.get('hours'))||0));
  const conditions=["o.availability!='unavailable'"],values=[];
  if(p.has('ids')){
    const ids=[...new Set(String(p.get('ids')||'').split(',').map(id=>id.trim()).filter(id=>/^[a-zA-Z0-9:_-]{1,160}$/.test(id)))].slice(0,100);
    if(!ids.length)return json({offers:[],total:0,best_discount:0,latest_checked_at:null,facets:{sources:[],categories:[],shops:[]},limit,offset,has_more:false},200,'public, max-age=30');
    conditions.push(`o.id IN (${ids.map(()=>'?').join(',')})`);values.push(...ids);
  }
  else conditions.push(sqlPrecoVivo('o.'));
  if(requestedHours){conditions.push('COALESCE(o.cataloged_at,o.published_at)>=?');values.push(Math.floor(Date.now()/1000)-requestedHours*3600);}
  const add=(sql,value)=>{if(value!==null&&value!==''){conditions.push(sql);values.push(value);}};
  for(const term of titleSearchTerms(p.get('q')))add(condicaoTitulo('o.title'),term);
  add('o.source=?',String(p.get('source')||'').slice(0,30));add('o.category=?',String(p.get('category')||'').slice(0,40));add('o.shop=?',String(p.get('shop')||'').slice(0,100));
  add('o.price>=?',p.has('min_price')&&Number.isFinite(Number(p.get('min_price')))?Math.max(0,Number(p.get('min_price'))):null);add('o.price<=?',p.has('max_price')&&Number.isFinite(Number(p.get('max_price')))?Math.max(0,Number(p.get('max_price'))):null);add('o.rating>=?',p.has('min_rating')&&Number.isFinite(Number(p.get('min_rating')))?Math.max(0,Number(p.get('min_rating'))):null);
  if(p.get('coupon')==='1')conditions.push("o.coupon_code IS NOT NULL AND TRIM(o.coupon_code)!='' AND (o.coupon_expires_at IS NULL OR o.coupon_expires_at>strftime('%s','now'))");
  const where=conditions.join(' AND '),clickSince=Math.floor(Date.now()/1000)-86400,join=` FROM offers o LEFT JOIN (SELECT offer_id,COUNT(*) quantity FROM clicks WHERE clicked_at>=? GROUP BY offer_id)c ON c.offer_id=o.id `,sort=SORTS[p.get('sort')]||SORTS.trending;
  await statsProntos(env);
  const [rows,meta,facetas]=await Promise.all([
    env.DB.prepare(`SELECT o.id,o.title,o.price,o.original_price,o.discount,o.rating,o.sales,o.shop,o.image_url,o.source,o.category,o.published_at,o.cataloged_at,o.last_checked_at,o.last_seen_at,o.availability,o.price_changed_at,o.coupon_code,o.coupon_condition,o.coupon_expires_at,o.payment_label,COALESCE(c.quantity,0)clicks_24h,${COLUNAS_STATS}${join}${JOIN_STATS} WHERE ${where} ORDER BY ${sort} LIMIT ? OFFSET ?`).bind(clickSince,...values,limit,offset).all(),
    cachedJson(`offers-total:${where}:${JSON.stringify(values)}`,TOTAL_CACHE_S,async()=>
      await env.DB.prepare(`SELECT COUNT(*)total,MAX(COALESCE(last_checked_at,published_at))latest,MAX(discount)best_discount FROM offers o WHERE ${where}`).bind(...values).first()||{}),
    cachedJson('offers-facetas',FACETAS_CACHE_S,async()=>{
      const [facets,shops]=await env.DB.batch([
        env.DB.prepare(`SELECT group_concat(DISTINCT source)sources,group_concat(DISTINCT category)categories FROM offers WHERE availability!='unavailable' AND ${sqlPrecoVivo()}`),
        env.DB.prepare(`SELECT shop FROM offers WHERE availability!='unavailable' AND ${sqlPrecoVivo()} AND shop IS NOT NULL AND TRIM(shop)!='' GROUP BY shop ORDER BY shop LIMIT 300`)]);
      return {facet:(facets.results||[])[0]||{},shops:(shops.results||[]).map(x=>x.shop)};
    })]);
  const facet=facetas.facet||{};
  return json({offers:(rows.results||[]).map(withPriceLevel),total:Number(meta.total)||0,best_discount:Number(meta.best_discount)||0,latest_checked_at:Number(meta.latest)||null,facets:{sources:String(facet.sources||'').split(',').filter(Boolean),categories:String(facet.categories||'').split(',').filter(Boolean),shops:facetas.shops||[]},limit,offset,has_more:offset+(rows.results||[]).length<(Number(meta.total)||0)},200,'public, max-age=600, stale-while-revalidate=1800');
}
