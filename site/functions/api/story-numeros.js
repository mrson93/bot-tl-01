import {authorized,json,readJsonLimited,safeUrl} from '../_lib.js';
import {criarNumero} from '../_story_numeros.js';

const MAX_REQUEST_BYTES=16_384;

/** O bot reserva o número antes de desenhar o Story. */
export async function onRequestPost({request,env}) {
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;
  try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    return json({error:error?.message==='too_large'?'too_large':'invalid_json'},error?.message==='too_large'?413:400);
  }
  const offerId=String(body?.offer_id||'').slice(0,100);
  const link=safeUrl(body?.link,env.ALLOWED_DESTINATION_HOSTS);
  if(!offerId||!link||!env.ALLOWED_DESTINATION_HOSTS) return json({error:'invalid_story'},400);
  return json({numero:await criarNumero(env.DB,{offerId,link})},201);
}
