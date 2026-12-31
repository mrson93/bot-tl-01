import {authorized,json} from '../_lib.js';
import {PRECO_RECENTE_S,SLUG_CREATINA,TEMAS} from '../_tema_ofertas.js';

// Ofertas do site inteiro sobre o assunto da thread semanal, com preço lido nos
// últimos 3 dias. Aqui a busca é larga, só pelo nome; quem decide se o produto
// serve (tamanho, dose, acessório) é o bot, em thread_semanal.py.
const BUSCAS={creatina:TEMAS[SLUG_CREATINA].busca,air_fryer:TEMAS['melhor-air-fryer-ate-600-reais'].busca};
const LOJAS=['Shopee','Amazon','Mercado Livre'];
const MAXIMO=300;

//  GET ?tema=air_fryer (token do bot): {ofertas:[{id,title,price,...,destination}]}
export async function onRequestGet({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  const tema=new URL(request.url).searchParams.get('tema');
  if(!Object.hasOwn(BUSCAS,tema)) return json({error:'invalid_tema'},400);
  const busca=BUSCAS[tema],desde=Math.floor(Date.now()/1000)-PRECO_RECENTE_S;
  const {results}=await env.DB.prepare(`SELECT id,title,price,discount,source,shop,image_url,destination,category
    FROM offers WHERE availability='active' AND price>0 AND COALESCE(last_seen_at,published_at)>=?
    AND source IN (${LOJAS.map(()=>'?').join(',')}) AND (${busca.map(()=>'title LIKE ?').join(' OR ')})
    ORDER BY COALESCE(last_seen_at,published_at) DESC LIMIT ${MAXIMO}`)
    .bind(desde,...LOJAS,...busca.map(b=>`%${b}%`)).all();
  return json({ofertas:results||[]});
}
