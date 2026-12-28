import {authorized,extensaoAutorizada,json,readJsonLimited} from '../_lib.js';
import {limparCupomMl} from '../_ml_cupom.js';

// Conferência de preço ao vivo, pouco antes do post.
//  POST (token do bot):      {pedidos:[ids]} — as próximas ofertas prováveis.
//  GET  (token da extensão): os pedidos ainda sem leitura recente.
//  POST (token da extensão): {leituras:[{id,preco,disponivel,cupom?,pix?,com_cupom?}]}.
//       Só no Mercado Livre: cupom de ativar (null = a página não tem) e se o
//       preço já conta com o Pix ou com um cupom.
//  GET  (token do bot):      as leituras da última hora.
// Uma linha só no banco, para gastar pouco: a extensão pergunta a cada 5 min.
const MAX_REQUEST_BYTES=10_000;
const MAX_PEDIDOS=12;
const ID=/^(amazon_[A-Z0-9]{10}|mercadolivre_MLB\d{6,15})$/;
const PEDIDO_VALE=40*60;
const LEITURA_NOVA=12*60;
const LEITURA_GUARDADA=3600;

export function limparLeitura(raw){
  const id=String(raw?.id||'');
  if(!ID.test(id)||typeof raw?.disponivel!=='boolean') return null;
  if(!raw.disponivel) return {id,preco:null,disponivel:false};
  const n=Number(raw.preco);
  if(!(Number.isFinite(n)&&n>0&&n<1_000_000)) return null;
  const condicoes={};
  if(id.startsWith('mercadolivre_')){
    if(raw.cupom!==undefined) condicoes.cupom=limparCupomMl(raw.cupom,n);
    for(const campo of ['pix','com_cupom']) if(typeof raw[campo]==='boolean') condicoes[campo]=raw[campo];
  }
  return {id,preco:Math.round(n*100)/100,disponivel:true,...condicoes};
}

async function estado(db){
  await db.prepare('CREATE TABLE IF NOT EXISTS conferencia(id INTEGER PRIMARY KEY CHECK(id=1),pedidos TEXT,pedidos_em INTEGER,leituras TEXT)').run();
  const linha=await db.prepare('SELECT pedidos,pedidos_em,leituras FROM conferencia WHERE id=1').first();
  return {pedidos:JSON.parse(linha?.pedidos||'[]'),pedidosEm:Number(linha?.pedidos_em||0),leituras:JSON.parse(linha?.leituras||'{}')};
}

export async function onRequestGet({request,env}){
  const agora=Math.floor(Date.now()/1000);
  const extensao=await extensaoAutorizada(request,env);
  if(!extensao&&!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  const {pedidos,pedidosEm,leituras}=await estado(env.DB);
  if(extensao){
    const valem=agora-pedidosEm<=PEDIDO_VALE?pedidos:[];
    return json({pedidos:valem.filter(id=>agora-(leituras[id]?.lido_em||0)>LEITURA_NOVA)});
  }
  return json({leituras:Object.fromEntries(Object.entries(leituras).filter(([,l])=>agora-l.lido_em<=LEITURA_GUARDADA))});
}

export async function onRequestPost({request,env}){
  const extensao=await extensaoAutorizada(request,env);
  if(!extensao&&!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const grande=error instanceof Error&&error.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const agora=Math.floor(Date.now()/1000);
  if(!extensao){
    if(!Array.isArray(body?.pedidos)) return json({error:'invalid_pedidos'},400);
    const pedidos=[...new Set(body.pedidos.map(String).filter(id=>ID.test(id)))].slice(0,MAX_PEDIDOS);
    await estado(env.DB);
    await env.DB.prepare('INSERT INTO conferencia(id,pedidos,pedidos_em) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET pedidos=excluded.pedidos,pedidos_em=excluded.pedidos_em')
      .bind(JSON.stringify(pedidos),agora).run();
    return json({ok:true,pedidos:pedidos.length},201);
  }
  const novas=(Array.isArray(body?.leituras)?body.leituras:[]).slice(0,MAX_PEDIDOS).map(limparLeitura).filter(Boolean);
  if(!novas.length) return json({error:'no_readings'},422);
  const {leituras}=await estado(env.DB);
  const guardar=Object.fromEntries(Object.entries(leituras).filter(([,l])=>agora-l.lido_em<=LEITURA_GUARDADA));
  for(const {id,...l} of novas) guardar[id]={...l,lido_em:agora};
  await env.DB.prepare('INSERT INTO conferencia(id,leituras) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET leituras=excluded.leituras')
    .bind(JSON.stringify(guardar)).run();
  return json({ok:true,leituras:novas.length},201);
}
