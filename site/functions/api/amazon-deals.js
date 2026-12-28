import {authorized,extensaoAutorizada,json,readJsonLimited} from '../_lib.js';
import {conferirPublicadas} from '../_daily_prices.js';
import {anotarSemFalhar} from '../_caderno_precos.js';

// Ofertas do Dia da Amazon lidas pela extensão "Lista de Ofertas" no navegador
// do dono do canal (busca automática, ligada no ícone). O bot lê esta cópia e
// junta à lista de curadoria, que continua com prioridade.
const MAX_REQUEST_BYTES=200_000;
const MAX_DEALS=60;
const ASIN=/^[A-Z0-9]{10}$/;

function texto(valor,limite){
  const t=String(valor||'').replace(/[<>]/g,'').replace(/\s+/g,' ').trim();
  return t?t.slice(0,limite):'';
}
function preco(valor){
  const n=Number(valor);
  return Number.isFinite(n)&&n>0&&n<1_000_000?Math.round(n*100)/100:null;
}
function foto(valor){
  try{
    const u=new URL(String(valor||''));
    return u.protocol==='https:'&&/(^|\.)(media-amazon\.com|ssl-images-amazon\.com)$/.test(u.hostname)?u.href.slice(0,500):null;
  }catch{return null;}
}

// Página das Ofertas do Dia de onde veio ("beauty", "geral"); vazio se inválida.
export function nomePagina(valor){
  const nome=String(valor||'');
  return /^[a-z-]{1,40}$/.test(nome)?nome:'';
}

export function cleanDeal(raw){
  const deal={
    asin:String(raw?.asin||''),
    title:texto(raw?.title,300),
    price:preco(raw?.price),
    original_price:preco(raw?.original_price),
    image:foto(raw?.image),
    sales_month:Number.isInteger(raw?.sales_month)&&raw.sales_month>=0&&raw.sales_month<10_000_000?raw.sales_month:0,
    black_friday:raw?.black_friday===true,
    prime:raw?.prime===true,
    low_days:Number.isInteger(raw?.low_days)&&raw.low_days>0&&raw.low_days<=3650?raw.low_days:0,
  };
  // Só oferta de verdade: preço "de" da própria Amazon maior que o preço.
  if(!ASIN.test(deal.asin)||deal.title.length<3||!deal.price||!deal.image) return null;
  if(!deal.original_price||deal.original_price<=deal.price) return null;
  const pagina=nomePagina(raw?.pagina);
  if(pagina) deal.pagina=pagina;
  return deal;
}

// Reserva para quando o Mac fica fechado: 3 h esvaziava tudo na primeira
// leitura depois de um cochilo (23/12/2026: 162 ofertas viraram 16).
const JANELA_SEGUNDOS=12*3600;
const MAX_RESERVA=400;

// Novas primeiro (seen_at agora); das antigas, só as vistas há até 12 h. Da
// página que acabou de ser relida, a antiga que sumiu sai: o preço pode ter mudado.
export function juntarOfertas(novas,antigas,now){
  const vistas=new Set();
  const relidas=new Set(novas.map(d=>d.pagina).filter(Boolean));
  const saida=[];
  for(const d of novas){ if(!vistas.has(d.asin)){vistas.add(d.asin);saida.push({...d,seen_at:now});} }
  for(const d of Array.isArray(antigas)?antigas:[]){
    if(!d?.asin||vistas.has(d.asin)||now-(Number(d.seen_at)||0)>JANELA_SEGUNDOS||relidas.has(d.pagina)) continue;
    vistas.add(d.asin);saida.push(d);
  }
  return saida.slice(0,MAX_RESERVA);
}

async function ensureTable(env){
  await env.DB.prepare('CREATE TABLE IF NOT EXISTS amazon_deals(id INTEGER PRIMARY KEY CHECK(id=1),deals TEXT NOT NULL,captured_at INTEGER NOT NULL)').run();
}

// Última leitura de cada página: quantos produtos ela mostrou e quantos
// passaram no desconto. Serve para achar página que não rende; se falhar, a
// cópia das ofertas já foi salva e segue valendo.
async function registrarLeitura(env,leitura,enviadas,now){
  const pagina=nomePagina(leitura?.pagina);
  const lidas=Number(leitura?.lidas);
  if(!pagina||!Number.isInteger(lidas)||lidas<0||lidas>10_000) return;
  try{
    await env.DB.prepare('CREATE TABLE IF NOT EXISTS amazon_leituras(pagina TEXT PRIMARY KEY,lidas INTEGER NOT NULL,enviadas INTEGER NOT NULL,lida_em INTEGER NOT NULL)').run();
    await env.DB.prepare('INSERT INTO amazon_leituras(pagina,lidas,enviadas,lida_em) VALUES(?,?,?,?) ON CONFLICT(pagina) DO UPDATE SET lidas=excluded.lidas,enviadas=excluded.enviadas,lida_em=excluded.lida_em')
      .bind(pagina,lidas,enviadas,now).run();
  }catch{/* diagnóstico não pode derrubar o envio */}
}

// A mesma leitura confere o preço das ofertas da Amazon já publicadas no site,
// sem abrir nenhuma página a mais (26/12/2026: 53 estavam paradas há mais de 2
// dias e 42 com preço errado). Preço só para membros Prime fica de fora: não é o
// preço de todo mundo. Se falhar, a cópia das ofertas já foi salva e segue valendo.
const RECONFERIR_SEGUNDOS=6*3600;
export async function conferirAmazon(env,deals,now){
  const porId=new Map(deals.filter(d=>!d.prime).map(d=>[`amazon_${d.asin}`,{price:d.price,original_price:d.original_price}]));
  try{return await conferirPublicadas(env,porId,now,RECONFERIR_SEGUNDOS);}
  catch(erro){console.error(JSON.stringify({event:'amazon_conferencia',result:'failed',reason:String(erro?.message||erro).slice(0,80)}));return null;}
}

// Só a extensão grava, com o mesmo token da cópia da lista.
export async function onRequestPost({request,env}){
  if(!await extensaoAutorizada(request,env)) return json({error:'unauthorized'},401);
  if(Number(request.headers.get('Content-Length')||0)>MAX_REQUEST_BYTES) return json({error:'too_large'},413);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const tooLarge=error instanceof Error&&error.message==='too_large';
    return json({error:tooLarge?'too_large':'invalid_json'},tooLarge?413:400);
  }
  const raw=Array.isArray(body?.deals)?body.deals:null;
  if(!raw||raw.length>MAX_DEALS) return json({error:'invalid_deals'},400);
  const seen=new Set();
  const deals=raw.map(cleanDeal).filter(d=>d&&!seen.has(d.asin)&&seen.add(d.asin));
  // Lista vazia vale: a busca rodou e nada passou nos filtros (mostra que está viva).
  const now=Math.floor(Date.now()/1000);
  await ensureTable(env);
  // Cada busca lê uma categoria: junta com as das últimas 12 h.
  const anterior=await env.DB.prepare('SELECT deals FROM amazon_deals WHERE id=1').first();
  const juntas=juntarOfertas(deals,anterior?JSON.parse(anterior.deals||'[]'):[],now);
  await env.DB.prepare('INSERT INTO amazon_deals(id,deals,captured_at) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET deals=excluded.deals,captured_at=excluded.captured_at')
    .bind(JSON.stringify(juntas),now).run();
  await registrarLeitura(env,body?.leitura,deals.length,now);
  const refreshed=await conferirAmazon(env,deals,now);
  // Preço só para membros Prime não é o preço de todo mundo: fica fora do caderno.
  const anotados=await anotarSemFalhar(env,deals.filter(d=>!d.prime).map(d=>({id:`amazon_${d.asin}`,price:d.price,original_price:d.original_price})),now);
  return json({ok:true,deals:deals.length,refreshed,anotados,captured_at:now},201);
}

// O bot lê com o mesmo token que já usa para publicar no site.
export async function onRequestGet({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  await ensureTable(env);
  const row=await env.DB.prepare('SELECT deals,captured_at FROM amazon_deals WHERE id=1').first();
  if(!row) return json({error:'not_found'},404);
  return json({captured_at:row.captured_at,deals:JSON.parse(row.deals||'[]')});
}
