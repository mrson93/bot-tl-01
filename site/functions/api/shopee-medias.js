import {authorized,json} from '../_lib.js';

// Média de 30 dias do preço de cada produto da Shopee no site (menor preço de
// cada dia). O bot usa como "desconto medido": a Shopee costuma informar
// desconto baixo ou nenhum, e a queda real sobre a média é o que importa.
export const DIAS_MINIMOS=5;

export function consultaMedias(){
  return `WITH h AS (
      SELECT p.offer_id, p.observed_on, MIN(p.price) AS preco
      FROM offer_prices p JOIN offers o ON o.id=p.offer_id
      WHERE o.source='Shopee' AND p.observed_on>=date(?1,'unixepoch','-3 hours','-30 days')
      GROUP BY p.offer_id, p.observed_on)
    SELECT offer_id, AVG(preco) AS media, COUNT(*) AS dias FROM h
    GROUP BY offer_id HAVING COUNT(*)>=?2`;
}

export async function onRequestGet({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  const {results}=await env.DB.prepare(consultaMedias()).bind(Math.floor(Date.now()/1000),DIAS_MINIMOS).all();
  const medias={};
  for(const r of results||[]){
    const media=Number(r.media);
    if(/^shopee_\d+_\d+$/.test(String(r.offer_id||''))&&media>0) medias[r.offer_id]=[Math.round(media*100)/100,Number(r.dias)||0];
  }
  return json({medias});
}
