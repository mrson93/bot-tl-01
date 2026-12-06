import {authorized,json,readJsonLimited,safeUrl} from '../_lib.js';

const STORES={
  Shopee:{slug:'shopee',name:'Shopee'},
  'Shopee VIP':{slug:'shopee-vip',name:'Shopee VIP'},
  'Amazon Prime':{slug:'amazon-prime',name:'Amazon Prime'},
  'Cartão Amazon':{slug:'cartao-amazon',name:'Cartão Amazon'},
  AliExpress:{slug:'aliexpress',name:'AliExpress'},
  Amazon:{slug:'amazon',name:'Amazon'},
  'Mercado Livre':{slug:'mercadolivre',name:'Mercado Livre'},
  // Páginas de cupons de cada loja (link de afiliado sem mostrar o nosso
  // perfil): usadas pelos botões "Ativar na loja" dos cupons, fora da vitrine.
  'Cupons Shopee':{slug:'cupons-shopee',name:'Cupons Shopee'},
  'Cupons Mercado Livre':{slug:'cupons-mercadolivre',name:'Cupons Mercado Livre'},
  'Cupons Amazon':{slug:'cupons-amazon',name:'Cupons Amazon'},
  // Página da campanha de Natal/12.12 (cupons com hora marcada).
  'Cupons Mercado Livre Natal':{slug:'cupons-natal',name:'Cupons Mercado Livre'},
};
// Links do Mercado Livre: só com o código de afiliado (matt_tool).
const SLUGS_ML=new Set(['mercadolivre','cupons-mercadolivre','cupons-natal']);
// Página de cupons da Shopee com o sub_id de cada canal (o link curto da
// Shopee não deixa trocar o sub_id): /loja/cupons-shopee?c=bsky usa este.
for(const c of ['telegram','bsky','x','facebook','instagram','site','alerta']){
  STORES[`Cupons Shopee ${c}`]={slug:`cupons-shopee-${c}`,name:'Cupons Shopee'};
}

export async function onRequestGet({env}) {
  const result=await env.DB.prepare("SELECT slug,name,updated_at FROM store_links WHERE slug NOT LIKE 'cupons-%' ORDER BY name").all();
  return json({stores:result.results||[]},200,'public, max-age=300, stale-while-revalidate=900');
}

export async function onRequestPost({request,env}) {
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  if(Number(request.headers.get('Content-Length')||0)>8192) return json({error:'too_large'},413);
  let body;try{body=await readJsonLimited(request,8192);}catch(error){
    return json({error:error?.message==='too_large'?'too_large':'invalid_json'},error?.message==='too_large'?413:400);
  }
  const store=STORES[String(body.source||'').trim()];
  const destination=safeUrl(body.destination,env.ALLOWED_DESTINATION_HOSTS);
  if(!store||!destination) return json({error:'invalid_store'},400);
  // Mercado Livre só com o código de afiliado (e nunca o perfil /social/).
  if(SLUGS_ML.has(store.slug)){
    const u=new URL(destination);
    if(!u.searchParams.get('matt_tool')||u.pathname.startsWith('/social/')) return json({error:'invalid_store'},400);
  }
  const now=Math.floor(Date.now()/1000);
  await env.DB.prepare(`INSERT INTO store_links(slug,name,destination,updated_at)
    VALUES(?,?,?,?) ON CONFLICT(slug) DO UPDATE SET name=excluded.name,
    destination=excluded.destination,updated_at=excluded.updated_at`
  ).bind(store.slug,store.name,destination,now).run();
  return json({ok:true,slug:store.slug},201);
}
