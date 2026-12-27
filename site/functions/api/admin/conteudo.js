import {login,pedidoDoAdmin,requireAdmin} from '../../_admin.js';
import {json} from '../../_lib.js';
import {resolveProductLink} from '../../_product_link.js';
import {ID_OFERTA,PREVIA_VALE_S,daExtensao,lerJson,vencer} from '../../_conteudo.js';

// Conteúdo pedido pelo dono: prévia e publicação de um produto, e as threads.
//  GET  → {agora, pedido, recentes, threads, login}
//  POST {acao:'buscar', link} | {acao:'descartar', id} | {acao:'publicar', id}
//       {acao:'thread', id, versao, decisao:'aprovada'|'cancelada'}
const GUARDAR_S=90*86400,RESULTADO_NA_TELA_S=3600;
const agoraS=()=>Math.floor(Date.now()/1000);

function paraTela(linha) {
  return linha&&{id:Number(linha.id),oferta_id:linha.oferta_id,estado:linha.estado,erro:linha.erro,criado_em:Number(linha.criado_em),
    mudou_em:Number(linha.mudou_em),previa:lerJson(linha.previa),resultado:lerJson(linha.resultado)};
}

export async function onRequestGet({request,env}) {
  const auth=await requireAdmin(request,env);if(auth.response) return auth.response;
  const agora=agoraS();
  try {
    await vencer(env.DB,agora);
    const [pedido,recentes,threads]=await Promise.all([
      env.DB.prepare("SELECT * FROM conteudo_pedidos WHERE estado<>'descartado' ORDER BY id DESC LIMIT 1").first(),
      env.DB.prepare("SELECT id,previa,resultado,mudou_em FROM conteudo_pedidos WHERE estado='feito' ORDER BY mudou_em DESC LIMIT 8").all(),
      env.DB.prepare('SELECT id,data,dados,versao,decisao,decisao_versao,decidido_em FROM conteudo_threads ORDER BY data DESC LIMIT 12').all()]);
    // O resultado sai do quadro depois de uma hora; continua em "Publicados".
    const naTela=pedido?.estado==='feito'&&Number(pedido.mudou_em)<agora-RESULTADO_NA_TELA_S?null:pedido;
    return json({agora,pedido:paraTela(naTela),login:login(auth.identity,agora),
      recentes:(recentes.results||[]).map(l=>{const p=lerJson(l.previa);return {id:Number(l.id),em:Number(l.mudou_em),nome:p?.nome||'Produto',loja:p?.loja||'',preco:p?.preco??null,resultado:lerJson(l.resultado)};}),
      threads:(threads.results||[]).map(l=>({id:l.id,data:l.data,versao:l.versao,...lerJson(l.dados),decisao:l.decisao_versao===l.versao?l.decisao:null}))});
  } catch {return json({error:'conteudo_indisponivel'},503);}
}

// Aceita o texto inteiro do "compartilhar" ("Olha isso: https://...").
export const primeiroLink=valor=>String(valor||'').slice(0,3000).match(/https:\/\/[^\s<>"']+/i)?.[0]?.replace(/[).,;]+$/,'')||'';

async function buscar(db,body,agora) {
  const link=primeiroLink(body.link);if(!link) return json({error:'link_vazio'},400);
  const produto=await resolveProductLink(link,fetch,{catalogo:true});
  if(produto?.erro) return json({error:'link_de_perfil'},422);
  if(produto?.loja==='mercadolivre'&&produto.tipo!=='catalogo') return json({error:'link_de_anuncio'},422);
  const id=produto&&`${produto.loja}_${produto.id_produto}`;
  if(!id||!ID_OFERTA.test(id)) return json({error:'link_desconhecido'},422);
  // Um pedido por vez: o anterior sai da tela, menos se já está sendo publicado.
  const novo=await db.prepare(`INSERT INTO conteudo_pedidos(oferta_id,estado,criado_em,mudou_em) SELECT ?,?,?,?
    WHERE NOT EXISTS(SELECT 1 FROM conteudo_pedidos WHERE estado IN ('publicar','publicando')) RETURNING id`)
    .bind(id,daExtensao(id)?'ler':'buscar',agora,agora).first();
  if(!novo) return json({error:'publicacao_em_andamento'},409);
  await db.batch([
    db.prepare("UPDATE conteudo_pedidos SET estado='descartado',mudou_em=? WHERE id<>? AND estado IN ('ler','buscar','pronto','erro')").bind(agora,Number(novo.id)),
    db.prepare("DELETE FROM conteudo_pedidos WHERE criado_em<? AND estado NOT IN ('publicar','publicando')").bind(agora-GUARDAR_S)]);
  return json({id:Number(novo.id)});
}

async function publicar(db,body,agora) {
  const linha=await db.prepare("SELECT previa FROM conteudo_pedidos WHERE id=? AND estado='pronto'").bind(Number(body.id)||0).first();
  if(!linha) return json({error:'pedido_mudou'},409);
  if(agora-Number(lerJson(linha.previa)?.lido_em||0)>PREVIA_VALE_S) return json({error:'previa_velha'},409);
  const mudou=await db.prepare(`UPDATE conteudo_pedidos SET estado='publicar',mudou_em=?,disparado_em=NULL,disparos=0 WHERE id=? AND estado='pronto'
    AND NOT EXISTS(SELECT 1 FROM conteudo_pedidos WHERE estado IN ('publicar','publicando')) RETURNING id`).bind(agora,Number(body.id)).first();
  return mudou?json({id:Number(mudou.id)}):json({error:'publicacao_em_andamento'},409);
}

async function decidirThread(db,body,agora) {
  const {decisao}=body;if(!['aprovada','cancelada'].includes(decisao)) return json({error:'invalid_data'},400);
  // Só vale para o texto que estava na tela.
  const mudou=await db.prepare('UPDATE conteudo_threads SET decisao=?,decisao_versao=versao,decidido_em=? WHERE id=? AND versao=? RETURNING id')
    .bind(decisao,agora,String(body.id||''),String(body.versao||'')).first();
  return mudou?json({ok:true}):json({error:'thread_mudou'},409);
}

export async function onRequestPost({request,env}) {
  const auth=await pedidoDoAdmin(request,env);if(auth.response) return auth.response;
  const agora=agoraS(),{body}=auth,acao=body?.acao;
  if(['publicar','thread'].includes(acao)&&!login(auth.identity,agora).recente) return json({error:'login_antigo'},403);
  try {
    if(acao==='buscar') {await vencer(env.DB,agora);return await buscar(env.DB,body,agora);}
    if(acao==='publicar') return await publicar(env.DB,body,agora);
    if(acao==='thread') return await decidirThread(env.DB,body,agora);
    if(acao==='descartar') {
      await env.DB.prepare("UPDATE conteudo_pedidos SET estado='descartado',mudou_em=? WHERE id=? AND estado IN ('ler','buscar','pronto','erro')").bind(agora,Number(body.id)||0).run();
      return json({ok:true});
    }
    return json({error:'invalid_data'},400);
  } catch {return json({error:'conteudo_indisponivel'},503);}
}
