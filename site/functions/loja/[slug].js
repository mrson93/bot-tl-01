import {safeUrl} from '../_lib.js';
import {recordPublicMetric} from '../_abuse.js';
import {canal,comCanal} from '../_canal.js';

export async function onRequestGet(context) {
  const {params,env,request}=context;
  const slug=String(params.slug||'').toLowerCase().replace(/[^a-z0-9-]/g,'');
  // Canal do clique (?c=): primeiro um link próprio do canal (Shopee, que não
  // deixa trocar o sub_id); senão troca só a tag/etiqueta no link da loja.
  const c=canal(new URL(request?.url||'https://x/').searchParams.get('c'));
  const doCanal=c&&await env.DB.prepare('SELECT destination FROM store_links WHERE slug=?').bind(`${slug}-${c}`).first();
  const row=doCanal||await env.DB.prepare('SELECT destination FROM store_links WHERE slug=?').bind(slug).first();
  const base=row&&safeUrl(row.destination,env.ALLOWED_DESTINATION_HOSTS);
  const destination=base&&(doCanal?base:(safeUrl(comCanal(base,c),env.ALLOWED_DESTINATION_HOSTS)||base));
  if(!destination) return new Response('Loja não encontrada',{status:404});
  context.waitUntil(recordPublicMetric(context,'store-click',slug,()=>env.DB.prepare(
    'INSERT INTO clicks(offer_id,clicked_at) VALUES(?,?)',
  ).bind(`store:${slug}`,Math.floor(Date.now()/1000)).run()));
  return new Response(null,{status:302,headers:{Location:destination,'Cache-Control':'no-store'}});
}
