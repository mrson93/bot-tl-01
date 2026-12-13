import {authorized,extensaoAutorizada,json,readJsonLimited} from '../_lib.js';

// Produtos de catálogo do Mercado Livre no monitor de preços: desde 23/11/2026
// a API do Mercado Livre responde 403 na lista de vendedores do catálogo. A
// extensão "Tá Barato · Mercado Livre" lê a página /p/<id> no navegador e
// guarda aqui preço e estoque; o bot usa essa leitura quando a API recusa.
//  GET  (token da extensão): quais produtos ler.
//  POST (token da extensão): leituras da página.
//  GET  (token do bot):      leituras guardadas.
const MAX_REQUEST_BYTES=50_000;
const MAX_PRODUTOS=100;
const ID=/^MLB\d{6,15}$/;

const texto=(valor,limite)=>String(valor||'').replace(/\s+/g,' ').trim().slice(0,limite);
function preco(valor){
  const n=Number(valor);
  return Number.isFinite(n)&&n>0&&n<1_000_000?Math.round(n*100)/100:null;
}

export function cleanReading(raw){
  const id=String(raw?.id_produto||'').toUpperCase();
  if(!ID.test(id)) return null;
  const valor=preco(raw?.preco);
  return {id_produto:id,preco:valor,disponivel:Boolean(raw?.disponivel)&&valor!==null,nome:texto(raw?.nome,200)||null};
}

async function ensureTable(db){
  await db.prepare(`CREATE TABLE IF NOT EXISTS ml_monitor_paginas(id_produto TEXT PRIMARY KEY,preco REAL,
    disponivel INTEGER NOT NULL,nome TEXT,lido_em INTEGER NOT NULL)`).run();
}

// Produtos de catálogo do Mercado Livre que a coleta lê (do canal ou com alerta ativo).
const MONITORADO=`p.loja='mercadolivre' AND p.tipo='catalogo' AND ((p.ativo=1 AND p.canal=1)
  OR EXISTS(SELECT 1 FROM alerta_precos a WHERE a.produto_id=p.id AND a.ativo=1 AND a.expira_em>?))`;

export async function onRequestGet({request,env}){
  const agora=Math.floor(Date.now()/1000);
  if(await extensaoAutorizada(request,env)){
    const {results=[]}=await env.DB.prepare(`SELECT p.id_produto FROM monitor_produtos p WHERE ${MONITORADO} ORDER BY p.id LIMIT ${MAX_PRODUTOS}`)
      .bind(agora).all();
    return json({produtos:results.map(r=>r.id_produto).filter(id=>ID.test(String(id)))});
  }
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  await ensureTable(env.DB);
  const {results=[]}=await env.DB.prepare('SELECT id_produto,preco,disponivel,nome,lido_em FROM ml_monitor_paginas').all();
  return json({leituras:Object.fromEntries(results.map(r=>[r.id_produto,{...r,disponivel:Boolean(r.disponivel)}]))});
}

export async function onRequestPost({request,env}){
  if(!await extensaoAutorizada(request,env)) return json({error:'unauthorized'},401);
  if(Number(request.headers.get('Content-Length')||0)>MAX_REQUEST_BYTES) return json({error:'too_large'},413);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const tooLarge=error instanceof Error&&error.message==='too_large';
    return json({error:tooLarge?'too_large':'invalid_json'},tooLarge?413:400);
  }
  const raw=Array.isArray(body?.leituras)?body.leituras:[];
  if(!raw.length||raw.length>MAX_PRODUTOS) return json({error:'invalid_readings'},400);
  const leituras=raw.map(cleanReading).filter(Boolean);
  if(!leituras.length) return json({error:'no_readings'},422);
  const agora=Math.floor(Date.now()/1000);
  await ensureTable(env.DB);
  for(const l of leituras){
    await env.DB.prepare(`INSERT INTO ml_monitor_paginas(id_produto,preco,disponivel,nome,lido_em) VALUES(?,?,?,?,?)
      ON CONFLICT(id_produto) DO UPDATE SET preco=excluded.preco,disponivel=excluded.disponivel,nome=excluded.nome,lido_em=excluded.lido_em`)
      .bind(l.id_produto,l.preco,l.disponivel?1:0,l.nome,agora).run();
  }
  return json({ok:true,leituras:leituras.length},201);
}
