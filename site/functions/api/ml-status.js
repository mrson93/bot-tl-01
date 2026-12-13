import {authorized,extensaoAutorizada,json,readJsonLimited} from '../_lib.js';

// Resultado de cada leitura da extensão do Mercado Livre (ok ou o erro). O
// Worker avisa o dono quando ela para (Mac dormindo, verificação do ML) e o
// relatório diário mostra as horas sem leitura. Guarda só o tipo da leitura,
// o horário e uma frase curta do erro: nada da página nem da conta.
const TIPOS=new Set(['lista','cupons','campanha','monitor','amazon-lista','amazon-busca']);
// Leituras da Amazon (mesma extensão desde 13/12/2026) ficam com o próprio
// tipo e não entram na conta de horas do Mercado Livre.
export const eAmazon=tipo=>String(tipo||'').startsWith('amazon-');
const MAX_REQUEST_BYTES=2_000;

export function verificacao(erro){
  return /verifica/i.test(String(erro||''));
}

export function limparStatus(body){
  const tipo=String(body?.tipo||'');
  if(!TIPOS.has(tipo)||typeof body?.ok!=='boolean') return null;
  const erro=body.ok?'':String(body?.erro||'erro desconhecido').replace(/\s+/g,' ').trim().slice(0,160);
  return {tipo,ok:body.ok,erro};
}

export async function ensureTables(db){
  await db.prepare('CREATE TABLE IF NOT EXISTS ml_status(tipo TEXT PRIMARY KEY,ultimo_ok INTEGER,ultimo_erro_em INTEGER,ultimo_erro TEXT)').run();
  await db.prepare('CREATE TABLE IF NOT EXISTS ml_status_hora(hora INTEGER PRIMARY KEY,ok INTEGER NOT NULL DEFAULT 0,erros INTEGER NOT NULL DEFAULT 0,verificacao INTEGER NOT NULL DEFAULT 0)').run();
}

export async function onRequestPost({request,env}){
  if(!await extensaoAutorizada(request,env)) return json({error:'unauthorized'},401);
  if(Number(request.headers.get('Content-Length')||0)>MAX_REQUEST_BYTES) return json({error:'too_large'},413);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const tooLarge=error instanceof Error&&error.message==='too_large';
    return json({error:tooLarge?'too_large':'invalid_json'},tooLarge?413:400);
  }
  const status=limparStatus(body);
  if(!status) return json({error:'invalid_status'},400);
  const agora=Math.floor(Date.now()/1000);
  await ensureTables(env.DB);
  if(status.ok){
    await env.DB.prepare('INSERT INTO ml_status(tipo,ultimo_ok) VALUES(?,?) ON CONFLICT(tipo) DO UPDATE SET ultimo_ok=excluded.ultimo_ok')
      .bind(status.tipo,agora).run();
  }else{
    await env.DB.prepare('INSERT INTO ml_status(tipo,ultimo_erro_em,ultimo_erro) VALUES(?,?,?) ON CONFLICT(tipo) DO UPDATE SET ultimo_erro_em=excluded.ultimo_erro_em,ultimo_erro=excluded.ultimo_erro')
      .bind(status.tipo,agora,status.erro).run();
  }
  if(eAmazon(status.tipo)) return json({ok:true});
  const pediu=!status.ok&&verificacao(status.erro)?1:0;
  await env.DB.prepare('INSERT INTO ml_status_hora(hora,ok,erros,verificacao) VALUES(?,?,?,?) ON CONFLICT(hora) DO UPDATE SET ok=ok+excluded.ok,erros=erros+excluded.erros,verificacao=verificacao+excluded.verificacao')
    .bind(Math.floor(agora/3600),status.ok?1:0,status.ok?0:1,pediu).run();
  return json({ok:true});
}

// Resumo de um período para o relatório diário do bot.
export function resumir(linhas,start,end){
  const horas=Math.max(0,Math.ceil((end-start)/3600));
  let comLeitura=0,erros=0,pedidos=0;
  for(const linha of linhas||[]){
    if(Number(linha.ok)>0) comLeitura+=1;
    erros+=Number(linha.erros||0);
    pedidos+=Number(linha.verificacao||0);
  }
  return {horas,horas_com_leitura:comLeitura,horas_sem_leitura:Math.max(0,horas-comLeitura),erros,verificacao:pedidos};
}

export async function onRequestGet({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  const url=new URL(request.url);
  const start=Number(url.searchParams.get('start')),end=Number(url.searchParams.get('end'));
  if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<=0||end<=start||end-start>8*86400){
    return json({error:'invalid_range'},400);
  }
  await ensureTables(env.DB);
  const {results}=await env.DB.prepare('SELECT hora,ok,erros,verificacao FROM ml_status_hora WHERE hora>=? AND hora<?')
    .bind(Math.floor(start/3600),Math.ceil(end/3600)).all();
  const ultimo=await env.DB.prepare('SELECT MAX(ultimo_ok) AS ultimo_ok FROM ml_status WHERE tipo NOT LIKE \'amazon-%\'').first();
  return json({...resumir(results,start,end),ultimo_ok:Number(ultimo?.ultimo_ok||0)||null});
}
