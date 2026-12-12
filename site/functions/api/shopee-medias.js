import {authorized,json} from '../_lib.js';
import {garantirMedias} from '../_shopee_medias.js';

// Média de 30 dias do preço de cada produto da Shopee no site (menor preço de
// cada dia). O bot usa como "desconto medido": a Shopee costuma informar
// desconto baixo ou nenhum, e a queda real sobre a média é o que importa.
export const DIAS_MINIMOS=5;

export function consultaMedias(){
  return 'SELECT offer_id, media, dias FROM shopee_medias WHERE dias>=?1';
}

export async function onRequestGet({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  await garantirMedias(env.DB);
  const {results}=await env.DB.prepare(consultaMedias()).bind(DIAS_MINIMOS).all();
  const medias={};
  for(const r of results||[]){
    const media=Number(r.media);
    if(/^shopee_\d+_\d+$/.test(String(r.offer_id||''))&&media>0) medias[r.offer_id]=[Math.round(media*100)/100,Number(r.dias)||0];
  }
  return json({medias});
}
