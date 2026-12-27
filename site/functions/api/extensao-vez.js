import {extensaoAutorizada,json,readJsonLimited} from '../_lib.js';

// Dois computadores com a extensão: só um lê as lojas por vez. Quem está lendo
// renova a vez a cada 2 min; se passar 10 min quieto, o próximo que perguntar
// assume. Quem volta espera: a vez não troca enquanto o outro estiver lendo.
export const VEZ_VALE_S=600;
const MAX_REQUEST_BYTES=1_000,GUARDAR_S=30*86400;

export function limparComputador(body) {
  const id=String(body?.id||'').toLowerCase();
  if(!/^[a-f0-9-]{36}$/.test(id)) return null;
  const nome=String(body?.nome||'').replace(/[^\p{L}\p{N} ._-]/gu,'').replace(/\s+/g,' ').trim().slice(0,30);
  return {id,nome:nome||`Computador ${id.slice(0,4)}`,assumir:body?.assumir===true};
}

export async function onRequestPost({request,env}) {
  if(!await extensaoAutorizada(request,env)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const grande=error instanceof Error&&error.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const eu=limparComputador(body);
  if(!eu) return json({error:'invalid_computer'},400);
  const agora=Math.floor(Date.now()/1000);
  await env.DB.prepare('INSERT INTO extensao_computadores(id,nome,visto_em) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET nome=excluded.nome,visto_em=excluded.visto_em')
    .bind(eu.id,eu.nome,agora).run();
  // Uma instrução só: se os dois perguntarem juntos, o banco decide um.
  await env.DB.prepare(`INSERT INTO extensao_vez(id,computador,visto_em,desde) VALUES(1,?1,?2,?2) ON CONFLICT(id) DO UPDATE SET
    desde=CASE WHEN extensao_vez.computador=excluded.computador THEN extensao_vez.desde ELSE excluded.desde END,
    computador=excluded.computador,visto_em=excluded.visto_em
    WHERE extensao_vez.computador=excluded.computador OR extensao_vez.visto_em<?3 OR ?4=1`)
    .bind(eu.id,agora,agora-VEZ_VALE_S,eu.assumir?1:0).run();
  const vez=await env.DB.prepare('SELECT v.computador,v.visto_em,c.nome FROM extensao_vez v LEFT JOIN extensao_computadores c ON c.id=v.computador WHERE v.id=1').first();
  if(eu.assumir) await env.DB.prepare('DELETE FROM extensao_computadores WHERE visto_em<?').bind(agora-GUARDAR_S).run();
  return json({leitor:vez?.computador===eu.id,nome:vez?.nome||'',visto_em:Number(vez?.visto_em)||null});
}
