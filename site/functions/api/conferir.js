import {dentroDoLimite,isAutomatedAgent} from '../_abuse.js';
import {json,readJsonLimited} from '../_lib.js';
import {diaBrasilia} from '../_caderno_precos.js';
import {conferir,contarConferencia,dadosDaPagina} from '../_conferir.js';
import {usuarioDoBot} from '../_inline.js';
import {parsePrice} from '../_price_alerts.js';

// Página /conferir: {link, preco} -> veredito. O teto por dia protege a cota de
// leitura do D1; o link consultado não é guardado.
export const MAX_POR_DIA=3000;

// O "compartilhar" dos apps manda um texto com o link no meio.
export function linkDoTexto(texto) {
  const achado=String(texto||'').slice(0,1500).match(/https?:\/\/[^\s"'<>]+/i);
  return achado?achado[0].replace(/^http:/i,'https:').replace(/[),.;!]+$/,''):'';
}

export async function onRequestPost({request,env}) {
  const origem=request.headers.get('Origin'),site=request.headers.get('Sec-Fetch-Site');
  if(origem!==new URL(request.url).origin||(site&&site!=='same-origin')||isAutomatedAgent(request.headers.get('User-Agent'))) return json({error:'forbidden'},403);
  if(!String(request.headers.get('Content-Type')||'').toLowerCase().startsWith('application/json')) return json({error:'unsupported_media_type'},415);
  let corpo;
  try{corpo=await readJsonLimited(request,4096);}catch(erro){
    const grande=erro?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const link=linkDoTexto(corpo?.link),digitado=String(corpo?.preco||'').trim().slice(0,30),precoVisto=digitado?parsePrice(digitado):null;
  if(!link) return json({error:'sem_link'},400);
  if(digitado&&!precoVisto) return json({error:'preco_invalido'},400);
  if(!await dentroDoLimite({env,request,purpose:'conferir',limiter:env.FEEDBACK_RATE_LIMITER})) return json({error:'rate_limited'},429);
  const now=Math.floor(Date.now()/1000);
  try{
    const hoje=await env.DB.prepare("SELECT SUM(quantidade) total FROM conferencias WHERE dia=? AND origem='site'").bind(diaBrasilia(now)).first();
    if(Number(hoje?.total)>=MAX_POR_DIA) return json({error:'limite_do_dia'},503);
    const r=await conferir(env,{link,precoVisto},now);
    await contarConferencia(env,'site',r,now);
    return json(dadosDaPagina(r,usuarioDoBot(env)));
  }catch(erro){
    console.error(JSON.stringify({event:'conferir',result:'failed',reason:String(erro?.message||erro).slice(0,80)}));
    return json({error:'indisponivel'},503);
  }
}
