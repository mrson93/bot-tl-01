import {authorized,json,readJsonLimited} from '../_lib.js';
import {DIAS_GUARDADOS,diaBrasilia} from '../_caderno_precos.js';

// Preços por dia de cada produto, para o bot provar "menor preço que vimos" e
// medir o desconto anunciado. Junta o caderno (tudo que as listas trouxeram) com
// o histórico das ofertas publicadas. O bot pergunta uma vez por dia por produto.
const MAX_REQUEST_BYTES=30_000;
const MAX_IDS=300;
const ID=/^[a-z]{3,20}_[A-Za-z0-9_]{4,60}$/;
const JUNTOS="group_concat(observed_on||'='||price,';')";

//  POST {ids:[...]}: {historicos:{id:"2026-12-28=29.99;..."}}
export async function onRequestPost({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(erro){
    const grande=erro?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const ids=[...new Set((Array.isArray(body?.ids)?body.ids:[]).map(String))].filter(id=>ID.test(id));
  if(!ids.length||ids.length>MAX_IDS) return json({error:'invalid_ids'},400);
  const lista=JSON.stringify(ids),desde=diaBrasilia(Math.floor(Date.now()/1000)-DIAS_GUARDADOS*86400);
  const [caderno,site]=await env.DB.batch([
    env.DB.prepare('SELECT id,precos FROM caderno_precos WHERE id IN (SELECT value FROM json_each(?1))').bind(lista),
    env.DB.prepare(`SELECT offer_id id,${JUNTOS} precos FROM offer_prices
      WHERE offer_id IN (SELECT value FROM json_each(?1)) AND observed_on>=?2 GROUP BY offer_id`).bind(lista,desde),
  ]);
  const historicos={};
  for(const r of [...(caderno.results||[]),...(site.results||[])]) historicos[r.id]=historicos[r.id]?`${historicos[r.id]};${r.precos}`:r.precos;
  return json({historicos});
}

// Para o balanço da semana: ofertas conferidas nos últimos 7 dias, com 20% ou
// mais de desconto anunciado e 7 ou mais dias de preço.
//  GET ?balanco=1: {ofertas:[[id, preço, % anunciado, "dia=preço;..."]]}
export const ANUNCIADO_MIN=20,DIAS_MIN=7;
export function consultaBalanco(){
  return `SELECT o.id,o.price preco,MAX(COALESCE(o.discount,0),CASE WHEN o.original_price>o.price THEN (1-o.price/o.original_price)*100 ELSE 0 END) anunciado,
      h.precos FROM offers o JOIN (SELECT offer_id,${JUNTOS} precos FROM offer_prices WHERE observed_on>=?2 GROUP BY offer_id HAVING COUNT(*)>=${DIAS_MIN}) h ON h.offer_id=o.id
    WHERE o.availability='active' AND o.last_checked_at>=?1
      AND MAX(COALESCE(o.discount,0),CASE WHEN o.original_price>o.price THEN (1-o.price/o.original_price)*100 ELSE 0 END)>=${ANUNCIADO_MIN}`;
}
export async function onRequestGet({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  if(new URL(request.url).searchParams.get('balanco')!=='1') return json({error:'invalid_query'},400);
  const now=Math.floor(Date.now()/1000),semana=now-7*86400;
  const [site,caderno]=await env.DB.batch([
    env.DB.prepare(consultaBalanco()).bind(semana,diaBrasilia(now-DIAS_GUARDADOS*86400)),
    // Do caderno, só o que não é oferta publicada (já contada acima); o preço é o do último dia.
    env.DB.prepare(`SELECT c.id,NULL preco,c.anunciado,c.precos FROM caderno_precos c
      WHERE c.visto_em>=?1 AND c.anunciado>=${ANUNCIADO_MIN} AND length(c.precos)>=${DIAS_MIN*12+DIAS_MIN-1}
        AND NOT EXISTS(SELECT 1 FROM offers o WHERE o.id=c.id)`).bind(semana),
  ]);
  const ofertas=[...(site.results||[]),...(caderno.results||[])].map(r=>[r.id,r.preco,Math.round(r.anunciado*10)/10,r.precos]);
  return json({ofertas});
}
