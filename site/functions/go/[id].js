import {safeUrl} from '../_lib.js';
import {recordPublicMetric} from '../_abuse.js';
import {offerPath} from '../_site.js';

// Link "Ver na loja" (site, anúncios): conta o clique e vai para o link de
// afiliado. Oferta que acabou não dá erro para quem veio de um anúncio: cai na
// página da oferta, que mostra o histórico e o aviso de indisponível.
export async function onRequestGet(context) {
  const {params,env,request}=context;
  const id=String(params.id||'');
  const row=await env.DB.prepare('SELECT title,destination,availability FROM offers WHERE id=?').bind(id).first();
  if(!row) return new Response('Oferta não encontrada',{status:404});
  const destination=row.availability!=='unavailable'&&safeUrl(row.destination,env.ALLOWED_DESTINATION_HOSTS);
  if(!destination) return Response.redirect(new URL(offerPath({id,title:row.title||'oferta'}),request.url).toString(),302);
  context.waitUntil(recordPublicMetric(context,'offer-click',id,()=>env.DB.prepare(
    'INSERT INTO clicks(offer_id,clicked_at) VALUES(?,?)',
  ).bind(id,Math.floor(Date.now()/1000)).run()));
  return Response.redirect(destination,302);
}
