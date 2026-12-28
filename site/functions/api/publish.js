import {authorized,json,readJsonLimited,safeUrl} from '../_lib.js';
import {notifyIndexNow} from '../_indexnow.js';
import {notifyOfferAlerts} from '../_telegram_alerts.js';
import {normalizeCategory,offerPath,slugify} from '../_site.js';
import {levarAoSite} from '../_caderno_precos.js';

export const CAMPANHAS=new Set(['black_friday']);

export async function onRequestPost(context) {
  const {request,env}=context;
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  if(Number(request.headers.get('Content-Length')||0)>32768) return json({error:'too_large'},413);
  let body;try{body=await readJsonLimited(request,32768);}catch(error){
    return json({error:error?.message==='too_large'?'too_large':'invalid_json'},error?.message==='too_large'?413:400);
  }
  const destination=safeUrl(body.destination,env.ALLOWED_DESTINATION_HOSTS);
  const image=safeUrl(body.image_url);
  const id=String(body.id||'').slice(0,100), title=String(body.title||'').trim().slice(0,180);
  const price=Number(body.price), discount=Math.max(0,Math.min(100,Number(body.discount)||0));
  const couponCode=String(body.coupon_code||'').trim().slice(0,60)||null;
  const couponCondition=String(body.coupon_condition||'').trim().slice(0,220)||null;
  const couponExpires=Number(body.coupon_expires_at)||null;
  const paymentLabel=String(body.payment_label||'').trim().slice(0,60)||null;
  if(!id||!title||!destination||!image||!Number.isFinite(price)||price<=0) return json({error:'invalid_offer'},400);
  const now=Math.floor(Date.now()/1000);
  const source=String(body.source||'').slice(0,30);
  const category=normalizeCategory(body.category,title);
  const shop=String(body.shop||'').slice(0,100);
  const day=new Date(now*1000).toISOString().slice(0,10);
  await env.DB.batch([env.DB.prepare(`INSERT INTO offers(id,title,price,original_price,discount,rating,sales,shop,image_url,destination,source,category,published_at,coupon_code,coupon_condition,coupon_expires_at,payment_label,cataloged_at,last_checked_at,last_seen_at,availability,refresh_failures,price_changed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,price_changed_at=CASE WHEN offers.price<>excluded.price THEN excluded.last_checked_at ELSE COALESCE(offers.price_changed_at,excluded.last_checked_at) END,price=excluded.price,original_price=excluded.original_price,discount=excluded.discount,rating=excluded.rating,sales=excluded.sales,shop=excluded.shop,image_url=excluded.image_url,destination=excluded.destination,source=excluded.source,category=excluded.category,published_at=excluded.published_at,coupon_code=excluded.coupon_code,coupon_condition=excluded.coupon_condition,coupon_expires_at=excluded.coupon_expires_at,payment_label=excluded.payment_label,last_checked_at=excluded.last_checked_at,last_seen_at=excluded.last_seen_at,availability='active',refresh_failures=0`).bind(id,title,price,Number(body.original_price)||null,discount,Number(body.rating)||null,Number(body.sales)||null,shop,image,destination,source,category,now,couponCode,couponCondition,couponExpires,paymentLabel,now,now,now,'active',0,now),env.DB.prepare(`INSERT INTO offer_prices(offer_id,observed_on,price,observed_at) VALUES(?,?,?,?) ON CONFLICT(offer_id,observed_on) DO UPDATE SET price=excluded.price,observed_at=excluded.observed_at`).bind(id,day,price,now)]);
  // Selo de campanha da própria loja (hoje: "Oferta Black Friday" da Amazon).
  if(CAMPANHAS.has(body.campaign)) await env.DB.prepare('UPDATE offers SET campaign=?,campaign_at=? WHERE id=?').bind(body.campaign,now,id).run();
  // Quem pediu alerta da palavra recebe a oferta no privado, sem atrasar a resposta.
  context.waitUntil(notifyOfferAlerts(env,{id,title,price,discount}).catch(error=>console.error(JSON.stringify({event:'telegram_alert',result:'failed',reason:String(error?.message||error).slice(0,80)}))));
  context.waitUntil(levarAoSite(env,id).catch(error=>console.error(JSON.stringify({event:'caderno_precos',result:'failed',reason:String(error?.message||error).slice(0,80)}))));
  context.waitUntil(notifyIndexNow([offerPath({id,title}),`/categorias/${slugify(category)}`,shop?`/lojas/${slugify(shop)}`:'/']));
  return json({ok:true},201);
}
