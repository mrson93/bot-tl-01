import {diaBrasilia} from './_caderno_precos.js';

// Preço normal: o do meio (mediana) entre os dias anotados antes de hoje. É a
// mesma conta dos posts (store.historico_preco); com menos de 7 dias, não há.
export const DIAS_NORMAL=7;
const DIA=86400,JANELA=90*DIA;

export function precoNormal(precos){
  const v=precos.map(Number).filter(p=>p>0).sort((a,b)=>a-b),meio=v.length>>1;
  if(v.length<DIAS_NORMAL) return null;
  return Math.round((v.length%2?v[meio]:(v[meio-1]+v[meio])/2)*100)/100;
}

export async function precoNormalDaOferta(env,ofertaId,now){
  const {results=[]}=await env.DB.prepare('SELECT price FROM offer_prices WHERE offer_id=? AND observed_on>=? AND observed_on<?')
    .bind(ofertaId,diaBrasilia(now-JANELA),diaBrasilia(now)).all();
  return precoNormal(results.map(r=>r.price));
}
