import {safeUrl} from '../_lib.js';
import {recordPublicMetric} from '../_abuse.js';
import {linkAfiliadoShopee} from '../_product_search.js';
import {canal,comCanal} from '../_canal.js';

export async function onRequestGet(context) {
  const {params,env}=context;
  const id=String(params.id||'');
  const now=Math.floor(Date.now()/1000);
  const row=await env.DB.prepare(`SELECT destination FROM coupons WHERE id=?
    AND (expires_at IS NULL OR expires_at>?)`).bind(id,now).first();
  let destination=row&&safeUrl(row.destination,env.ALLOWED_DESTINATION_HOSTS);
  if(!destination) return new Response('Cupom não encontrado ou expirado',{status:404});
  // Cupom do painel com link comum da Shopee (não o curto de afiliado): converte
  // no primeiro clique e guarda, para a venda contar como afiliado.
  if(/^https:\/\/(www\.)?shopee\.com\.br\//i.test(destination)){
    const afiliado=await linkAfiliadoShopee(env,destination,'cupom',context.fetcher||fetch);
    if(afiliado){
      destination=afiliado;
      context.waitUntil(env.DB.prepare('UPDATE coupons SET destination=? WHERE id=?').bind(afiliado,id).run());
    }
  }
  // Clique vindo de um post de cupom (?c=bsky...): leva o canal até a loja.
  const c=canal(new URL(context.request?.url||'https://x/').searchParams.get('c'));
  if(c){
    // Página de cupons da loja (atalho cupons-*): usa a versão do canal, se houver.
    const loja=await env.DB.prepare("SELECT slug FROM store_links WHERE destination=? AND slug LIKE 'cupons-%' LIMIT 1").bind(destination).first();
    const variante=loja&&await env.DB.prepare('SELECT destination FROM store_links WHERE slug=?').bind(`${loja.slug}-${c}`).first();
    destination=(variante&&safeUrl(variante.destination,env.ALLOWED_DESTINATION_HOSTS))
      ||safeUrl(comCanal(destination,c),env.ALLOWED_DESTINATION_HOSTS)||destination;
  }
  context.waitUntil(recordPublicMetric(context,'coupon-click',id,async()=>{
    await env.DB.prepare('INSERT INTO clicks(offer_id,clicked_at) VALUES(?,?)').bind(`coupon:${id}`,now).run();
    // De qual rede veio, para comparar cupom com oferta. Se falhar, o clique já está contado.
    await env.DB.prepare(`INSERT INTO cupom_cliques_diarios(dia,canal,cupom_id,quantidade)
      VALUES(date(?,'unixepoch','-3 hours'),?,?,1)
      ON CONFLICT(dia,canal,cupom_id) DO UPDATE SET quantidade=quantidade+1`).bind(now,c||'site',id).run()
      .catch(error=>console.warn(JSON.stringify({event:'coupon_channel_click_failed',reason:String(error?.message||error).slice(0,120)})));
  }));
  return Response.redirect(destination,302);
}
