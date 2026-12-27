import {requireAdmin} from '../../_admin.js';
import {json,readJsonLimited} from '../../_lib.js';

// Ajustes do bot pelo painel. Aqui só se lê o retrato dos ajustes e se grava o
// pedido; quem confere os valores e aplica é o Worker telegram-control.
//  GET          → {agora, estado, atualizado_em, pedido, login}
//  POST {itens:{CHAVE:"valor"}, antes:{CHAVE:"valor visto"}} → {id}
const LOGIN_MAX_S=3600,MAX_ITENS=30,MAX_BYTES=8000,GUARDAR_S=90*86400;

const login=(identity,agora)=>({vale_ate:identity.desde+LOGIN_MAX_S,recente:agora-identity.desde<LOGIN_MAX_S});

async function lerEstado(db) {
  const linha=await db.prepare('SELECT dados,atualizado_em FROM controle_estado WHERE id=1').first();
  return linha?{estado:JSON.parse(linha.dados),atualizado_em:Number(linha.atualizado_em)}:{estado:null,atualizado_em:null};
}

export async function onRequestGet({request,env}) {
  const auth=await requireAdmin(request,env);if(auth.response) return auth.response;
  const agora=Math.floor(Date.now()/1000);
  try {
    const [retrato,pedido]=await Promise.all([lerEstado(env.DB),
      env.DB.prepare('SELECT id,estado,erro,criado_em,respondido_em FROM controle_pedidos ORDER BY id DESC LIMIT 1').first()]);
    return json({agora,...retrato,pedido:pedido||null,login:login(auth.identity,agora)});
  } catch {return json({error:'controles_indisponiveis'},503);}
}

function pares(objeto,permitidas) {
  if(!objeto||typeof objeto!=='object'||Array.isArray(objeto)) return null;
  const lista=Object.entries(objeto);
  if(!lista.length||lista.length>MAX_ITENS) return null;
  return lista.every(([chave,valor])=>permitidas.has(chave)&&typeof valor==='string'&&valor.length<=120)?Object.fromEntries(lista):null;
}

export async function onRequestPost({request,env}) {
  const auth=await requireAdmin(request,env);if(auth.response) return auth.response;
  // Outra página aberta no mesmo navegador não pode mandar pedido no seu nome.
  if(request.headers.get('Origin')!==new URL(request.url).origin) return json({error:'origem_invalida'},403);
  if(!String(request.headers.get('Content-Type')||'').toLowerCase().startsWith('application/json')) return json({error:'invalid_json'},415);
  const agora=Math.floor(Date.now()/1000);
  if(!login(auth.identity,agora).recente) return json({error:'login_antigo'},403);
  let body;try{body=await readJsonLimited(request,MAX_BYTES);}catch(error){
    const grande=error?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  try {
    const {estado}=await lerEstado(env.DB);if(!estado) return json({error:'controles_indisponiveis'},503);
    const permitidas=new Set(['BOT_MODE',...estado.ajustes.map(a=>a.chave)]),itens=pares(body?.itens,permitidas),antes=pares(body?.antes,permitidas);
    if(!itens||!antes||Object.keys(itens).some(chave=>!(chave in antes))) return json({error:'invalid_data'},400);
    // Um pedido por vez: o seguinte espera a resposta do Worker.
    const novo=await env.DB.prepare(`INSERT INTO controle_pedidos(itens,antes,criado_em) SELECT ?,?,?
      WHERE NOT EXISTS(SELECT 1 FROM controle_pedidos WHERE estado IN ('pendente','aplicando')) RETURNING id`)
      .bind(JSON.stringify(itens),JSON.stringify(antes),agora).first();
    if(!novo) return json({error:'pedido_em_andamento'},409);
    await env.DB.prepare('DELETE FROM controle_pedidos WHERE criado_em<?').bind(agora-GUARDAR_S).run();
    return json({id:Number(novo.id)});
  } catch {return json({error:'controles_indisponiveis'},503);}
}
