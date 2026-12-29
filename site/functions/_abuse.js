const MIN_SECRET_LENGTH=32;
// Redes buscam o link para montar a prévia logo após o post; isso não é clique.
const AUTOMATED_AGENT=/bot(?:[\/\s;),\d.]|$)|crawler|spider|facebookexternalhit|facebookcatalog|meta-externalagent|cardyb|whatsapp|embedly|skypeuripreview|preview|headless|lighthouse|lightpanda|skywatch|piiksi|\+https?:\/\/|curl\/|wget\/|python-|go-http-client|axios\/|node-fetch|okhttp/i;

export function isAutomatedAgent(agent) {
  const value=String(agent||'').trim();
  return !value||(AUTOMATED_AGENT.test(value)&&!/cubot/i.test(value));
}

// Os links são de lojas brasileiras e o canal é em português. Fora do Brasil,
// quase tudo que abre um link é robô de datacenter se passando por navegador
// (medido em 13/11/2026: 21 acessos em 9 minutos, nenhum do Brasil).
export function isLikelyPerson(request,env={}) {
  if(request.method&&request.method!=='GET') return false;
  if(isAutomatedAgent(request.headers.get('User-Agent'))) return false;
  const country=String(request.cf?.country||request.headers.get('CF-IPCountry')||'').toUpperCase();
  const allowed=String(env.CLICK_COUNTRIES||'BR').toUpperCase().split(',').map(c=>c.trim()).filter(Boolean);
  // País desconhecido (testes, desenvolvimento local) não bloqueia.
  return !country||country==='XX'||allowed.includes(country);
}

function bytesToHex(bytes) {
  return Array.from(bytes,byte=>byte.toString(16).padStart(2,'0')).join('');
}

async function hmac(secret,value) {
  const encoder=new TextEncoder();
  const key=await crypto.subtle.importKey(
    'raw',encoder.encode(secret),{name:'HMAC',hash:'SHA-256'},false,['sign'],
  );
  return bytesToHex(new Uint8Array(await crypto.subtle.sign('HMAC',key,encoder.encode(value))));
}

function clientMaterial(request) {
  const ip=String(request.headers.get('CF-Connecting-IP')||'unknown').slice(0,64);
  const agent=String(request.headers.get('User-Agent')||'unknown').slice(0,180);
  return `${ip}\n${agent}`;
}

async function insertOnce(env,eventKey,expiresAt) {
  const insert=()=>env.DB.prepare(
    'INSERT OR IGNORE INTO abuse_events(event_key,expires_at) VALUES(?,?)',
  ).bind(eventKey,expiresAt).run();
  try{return await insert();}catch(error){
    if(!String(error?.message||error).toLowerCase().includes('no such table')) throw error;
    await env.DB.prepare(
      'CREATE TABLE IF NOT EXISTS abuse_events(event_key TEXT PRIMARY KEY,expires_at INTEGER NOT NULL)',
    ).run();
    await env.DB.prepare(
      'CREATE INDEX IF NOT EXISTS idx_abuse_events_expires ON abuse_events(expires_at)',
    ).run();
    return insert();
  }
}

/**
 * Reserva uma ação pública por cliente/recurso/janela sem persistir IP ou UA.
 * Se o segredo estiver ausente, falha fechado e deixa o chamador decidir se
 * responde com erro (feedback) ou apenas ignora telemetria (redirecionamentos).
 */
export async function claimPublicAction({env,request,purpose,resource,windowSeconds,limiter}) {
  const secret=String(env.ABUSE_HASH_SECRET||'');
  if(secret.length<MIN_SECRET_LENGTH) return {accepted:false,reason:'misconfigured'};

  const clientKey=await hmac(secret,clientMaterial(request));
  if(limiter?.limit){
    try{
      const result=await limiter.limit({key:`${purpose}:${clientKey}`});
      if(!result.success) return {accepted:false,reason:'rate_limited'};
    }catch{
      return {accepted:false,reason:'rate_limiter_error'};
    }
  }

  const now=Math.floor(Date.now()/1000),bucket=Math.floor(now/windowSeconds);
  const eventKey=await hmac(secret,`${purpose}\n${resource}\n${bucket}\n${clientKey}`);
  const result=await insertOnce(env,eventKey,(bucket+2)*windowSeconds);
  const accepted=Number(result?.meta?.changes||0)>0;

  // Limpeza determinística e rara: aproximadamente 1/64 dos eventos únicos.
  if(accepted&&Number.parseInt(eventKey.slice(0,2),16)%64===0){
    await env.DB.prepare('DELETE FROM abuse_events WHERE expires_at<?').bind(now).run();
  }
  return {accepted,reason:accepted?'accepted':'duplicate'};
}

// Só o limite por minuto, sem gravar nada: para consultas públicas de leitura.
// Sem o limitador configurado, deixa passar (quem chama tem o teto do dia).
export async function dentroDoLimite({env,request,purpose,limiter}) {
  const secret=String(env.ABUSE_HASH_SECRET||'');
  if(!limiter?.limit||secret.length<MIN_SECRET_LENGTH) return true;
  try{return (await limiter.limit({key:`${purpose}:${await hmac(secret,clientMaterial(request))}`})).success;}
  catch{return true;}
}

export async function recordPublicMetric(context,purpose,resource,write) {
  if(!isLikelyPerson(context.request,context.env)) return {accepted:false,reason:'automated'};
  const result=await claimPublicAction({
    env:context.env,request:context.request,purpose,resource,windowSeconds:300,
    limiter:context.env.METRICS_RATE_LIMITER,
  });
  if(!result.accepted) return result;
  await write();
  return result;
}
