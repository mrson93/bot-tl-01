const OFFICIAL_HOST='canaltabarato.com.br';
const LEGACY_HOST='canaltabarato.pages.dev';

function secured(response) {
  const headers=new Headers(response.headers);
  headers.set('Strict-Transport-Security','max-age=31536000');
  headers.set('X-Content-Type-Options','nosniff');
  headers.set('Referrer-Policy','strict-origin-when-cross-origin');
  headers.set('Permissions-Policy','camera=(), microphone=(), geolocation=()');
  return new Response(response.body,{status:response.status,statusText:response.statusText,headers});
}

// Funções do Pages não passam pelo cache da Cloudflare: sem isto, cada visita
// (e cada robô de busca) consultava o D1 e estourava a cota diária de leituras.
const PRIVATE_PATH=/^\/(admin|api\/admin)(\/|$)/;
const TRACKING_PARAM=/^(utm_|fbclid$|gclid$|ttclid$|igshid$)/;

function cacheKey(request) {
  const url=new URL(request.url);
  for(const name of [...url.searchParams.keys()]) if(TRACKING_PARAM.test(name)) url.searchParams.delete(name);
  url.searchParams.sort();
  return new Request(url.toString(),{method:'GET'});
}

function cacheable(request,url) {
  if(request.method!=='GET'||PRIVATE_PATH.test(url.pathname)) return false;
  if(request.headers.get('Authorization')) return false;
  return !/(^|;\s*)CF_Authorization=/.test(request.headers.get('Cookie')||'');
}

// Cópia de reserva: se o D1 passar da cota (ou cair), a página falha com 500
// ou com exceção. Aí entregamos a última versão boa, de até 1 dia.
export const RESERVA_S=86400;
function chaveReserva(key) {
  const url=new URL(key.url);
  url.searchParams.set('__reserva','1');
  return new Request(url.toString(),{method:'GET'});
}

async function reserva(cache,key) {
  try{
    const copia=await cache.match(chaveReserva(key));
    if(!copia) return null;
    const headers=new Headers(copia.headers);
    headers.set('Cache-Control','no-store');
    headers.set('X-Copia-Reserva','1');
    return new Response(copia.body,{status:200,headers});
  }catch{return null;}
}

export async function withEdgeCache(context,url) {
  const cache=globalThis.caches?.default;
  if(!cache||!cacheable(context.request,url)) return context.next();
  const key=cacheKey(context.request);
  const hit=await cache.match(key);
  if(hit) return hit;
  let response;
  try{response=await context.next();}
  catch(erro){
    const copia=await reserva(cache,key);
    if(copia) return copia;
    throw erro;
  }
  if(response.status>=500){
    const copia=await reserva(cache,key);
    if(copia) return copia;
    return response;
  }
  const control=response.headers.get('Cache-Control')||'';
  if(response.status===200&&/\bpublic\b/.test(control)&&/max-age=[1-9]/.test(control)&&!response.headers.has('Set-Cookie')){
    const headers=new Headers(response.headers);
    headers.set('Cache-Control',`public, max-age=${RESERVA_S}`);
    const copia=new Response(response.clone().body,{status:200,headers});
    context.waitUntil(Promise.all([cache.put(key,response.clone()),cache.put(chaveReserva(key),copia)]));
  }
  return response;
}

export async function onRequest(context) {
  const url=new URL(context.request.url);
  const legacyPage=url.hostname===LEGACY_HOST&&!url.pathname.startsWith('/api/');
  const alternateHost=url.hostname===`www.${OFFICIAL_HOST}`;
  if(legacyPage||alternateHost){
    url.protocol='https:';
    url.hostname=OFFICIAL_HOST;
    url.port='';
    return secured(Response.redirect(url.toString(),301));
  }
  return secured(await withEdgeCache(context,url));
}
