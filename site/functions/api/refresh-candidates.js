import {authorized,json} from '../_lib.js';
import {candidatosDoDia} from '../_daily_prices.js';

export async function onRequestGet({request,env}) {
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  const params=new URL(request.url).searchParams;
  // ?daily=1&source=Mercado Livre: fila do histórico diário (quem não foi conferido hoje).
  if(params.get('daily')==='1') return json({candidates:await candidatosDoDia(env,String(params.get('source')||''),params.get('limit'),Math.floor(Date.now()/1000))});
  const requested=Number(new URL(request.url).searchParams.get('limit'))||6;
  const limit=Math.max(1,Math.min(20,Math.floor(requested)));
  const now=Math.floor(Date.now()/1000),day=86400;
  // O índice idx_offers_fila já descarta quem foi lido na última hora.
  const rows=await env.DB.prepare(`SELECT id,source,last_checked_at,clicks_7d FROM (
      SELECT o.id,o.source,o.last_checked_at,o.published_at,
        (SELECT COUNT(*) FROM clicks c WHERE c.offer_id=o.id AND c.clicked_at>=?1) clicks_7d
      FROM offers o
      WHERE o.source IN ('Shopee','AliExpress') AND o.availability IN ('active','unverified')
        AND COALESCE(o.last_checked_at,0)<=?2-3600)
    WHERE COALESCE(last_checked_at,0)<=?2-CASE
        WHEN published_at>=?2-?3 THEN 3600
        WHEN clicks_7d>0 THEN 7200
        WHEN published_at>=?2-7*?3 THEN 21600
        ELSE 86400 END
    ORDER BY COALESCE(last_checked_at,0) ASC,clicks_7d DESC
    LIMIT ?4`).bind(now-7*day,now,day,limit).all();
  return json({candidates:rows.results||[]});
}
