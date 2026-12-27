import {authorized,json,readJsonLimited} from '../_lib.js';
import {mesmoProdutoEmOutrasLojas} from '../_compare_stores.js';

// O bot pergunta, pouco antes do post, se o mesmo produto está em outra loja.
//  POST (token do bot): {id,title,price,source} → {outras:[{id,loja,nome,preco,lido_em}]}
const MAX_REQUEST_BYTES=4000;

export async function onRequestPost({request,env}) {
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const grande=error?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const offer={title:String(body?.title||'').trim().slice(0,300),price:Number(body?.price),source:String(body?.source||'')};
  if(!offer.title||!(offer.price>0)||!offer.source) return json({error:'invalid_offer'},400);
  return json({outras:await mesmoProdutoEmOutrasLojas(env,offer)});
}
