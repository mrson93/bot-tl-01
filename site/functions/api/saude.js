import {authorized,json,readJsonLimited} from '../_lib.js';
import {limpar} from './relatorio.js';

// O bot troca o retrato da própria saúde a cada rodada (só o último fica).
//  POST (token do bot): {dados:{gerado_em,...}} → {ok:true}
// Quem lê é /api/admin/saude, atrás do login.
const MAX_REQUEST_BYTES=30000,MAX_DADOS=20000;

export async function onRequestPost({request,env}) {
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const grande=error?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const dados=body?.dados;
  if(!dados||typeof dados!=='object'||Array.isArray(dados)||!Number.isInteger(dados.gerado_em)) return json({error:'invalid_data'},400);
  const texto=JSON.stringify(limpar(dados));
  if(texto.length>MAX_DADOS) return json({error:'data_too_large'},413);
  await env.DB.prepare(`INSERT INTO saude_bot(id,dados,atualizado_em) VALUES(1,?,?)
    ON CONFLICT(id) DO UPDATE SET dados=excluded.dados,atualizado_em=excluded.atualizado_em`)
    .bind(texto,Math.floor(Date.now()/1000)).run();
  return json({ok:true});
}
