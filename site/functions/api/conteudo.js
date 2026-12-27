import {authorized,extensaoAutorizada,json,readJsonLimited} from '../_lib.js';
import {BUSCAR_VALE_S,ID_OFERTA,LER_VALE_S,PUBLICAR_VALE_S,lerJson} from '../_conteudo.js';
import {limpar} from './relatorio.js';

// Lado das máquinas da página de Conteúdo do painel.
//  GET  (extensão): produtos da Amazon e do Mercado Livre para abrir.
//  POST (extensão): {leituras:[{id,preco,disponivel,nome,imagem,original,pix}], falhas:[id]}
//  GET  (bot):      pedidos de prévia e de publicação.
//  POST (bot):      {acao:'previa'|'reservar'|'resultado'|'erro', id, ...} ou {acao:'threads', threads:[...]}
const MAX_BYTES=60_000,MAX_PREVIA=20_000,MAX_THREADS=12;
const IMAGEM=/^https:\/\/[a-z0-9.-]*(mlstatic\.com|media-amazon\.com)\//i;
const texto=(valor,limite)=>String(valor??'').replace(/\s+/g,' ').trim().slice(0,limite);
const preco=valor=>{const n=Number(valor);return Number.isFinite(n)&&n>0&&n<1_000_000?Math.round(n*100)/100:null;};

export function limparLeituraDoPainel(raw) {
  const id=String(raw?.id||'');
  if(!ID_OFERTA.test(id)||typeof raw?.disponivel!=='boolean') return null;
  if(!raw.disponivel) return {id,erro:'O produto está sem estoque ou saiu da loja.'};
  const valor=preco(raw.preco),nome=texto(raw.nome,300),imagem=String(raw.imagem||'');
  if(!valor||nome.length<3||!IMAGEM.test(imagem)||imagem.length>500) return {id,erro:'A página da loja não mostrou nome, foto e preço com clareza.'};
  const original=preco(raw.original);
  return {id,leitura:{nome,imagem,preco:valor,original:original>valor?original:null,pix:raw.pix===true}};
}

async function receberDaExtensao(db,body,agora) {
  const responder=(estado,campo,valor,id)=>db.prepare(`UPDATE conteudo_pedidos SET estado=?,${campo}=?,mudou_em=? WHERE oferta_id=? AND estado='ler'`).bind(estado,valor,agora,id).run();
  for(const raw of (Array.isArray(body?.leituras)?body.leituras:[]).slice(0,5)) {
    const lida=limparLeituraDoPainel(raw);if(!lida) continue;
    if(lida.erro) await responder('erro','erro',lida.erro,lida.id);
    else await responder('buscar','leitura',JSON.stringify({...lida.leitura,lido_em:agora}),lida.id);
  }
  for(const id of (Array.isArray(body?.falhas)?body.falhas:[]).slice(0,5).map(String).filter(id=>ID_OFERTA.test(id)))
    await responder('erro','erro','A extensão não conseguiu ler a página do produto (preço sem clareza ou a loja pediu verificação).',id);
  return json({ok:true},201);
}

export function limparThread(raw) {
  const id=texto(raw?.id,40),data=String(raw?.data||''),versao=String(raw?.versao||'');
  if(!/^[a-z0-9_]{2,40}$/.test(id)||!/^\d{4}-\d{2}-\d{2}$/.test(data)||!/^[a-f0-9]{16}$/.test(versao)) return null;
  const longo=(valor,limite)=>String(valor??'').trim().slice(0,limite);
  return {id,data,versao,dados:JSON.stringify({titulo:texto(raw.titulo,120),subtitulo:texto(raw.subtitulo,160),posts:(Array.isArray(raw.posts)?raw.posts:[]).slice(0,15).map(p=>longo(p,600)),
    facebook:longo(raw.facebook,3000),aprovada:raw.aprovada===true,saiu:(Array.isArray(raw.saiu)?raw.saiu:[]).slice(0,5).map(r=>texto(r,30))})};
}

async function receberThreads(db,lista) {
  for(const raw of (Array.isArray(lista)?lista:[]).slice(0,MAX_THREADS)) {
    const t=limparThread(raw);if(!t) return json({error:'invalid_thread'},400);
    await db.prepare(`INSERT INTO conteudo_threads(id,data,dados,versao) VALUES(?,?,?,?)
      ON CONFLICT(id) DO UPDATE SET data=excluded.data,dados=excluded.dados,versao=excluded.versao
      WHERE dados<>excluded.dados OR versao<>excluded.versao OR data<>excluded.data`).bind(t.id,t.data,t.dados,t.versao).run();
  }
  // A decisão vale só para o texto que o dono leu: texto novo pede decisão nova.
  const {results=[]}=await db.prepare('SELECT id,decisao,versao FROM conteudo_threads WHERE decisao IS NOT NULL AND decisao_versao=versao').all();
  return json({decisoes:Object.fromEntries(results.map(l=>[l.id,{decisao:l.decisao,versao:l.versao}]))});
}

async function receberDoBot(db,body,agora) {
  const {acao}=body||{};
  if(acao==='threads') return receberThreads(db,body.threads);
  const id=Number(body?.id);if(!Number.isInteger(id)||id<1) return json({error:'invalid_id'},400);
  const mudou=async consulta=>json({ok:Boolean(await consulta.first())});
  if(acao==='reservar') return mudou(db.prepare("UPDATE conteudo_pedidos SET estado='publicando',mudou_em=? WHERE id=? AND estado='publicar' AND mudou_em>=? RETURNING id").bind(agora,id,agora-PUBLICAR_VALE_S));
  if(acao==='erro') return mudou(db.prepare("UPDATE conteudo_pedidos SET estado='erro',erro=?,mudou_em=? WHERE id=? AND estado IN ('buscar','publicar','publicando') RETURNING id").bind(texto(body.erro,300)||'O bot não explicou o motivo.',agora,id));
  const dados=acao==='previa'?body.previa:acao==='resultado'?body.resultado:null;
  if(!dados||typeof dados!=='object'||Array.isArray(dados)) return json({error:'invalid_data'},400);
  const guardar=JSON.stringify(limpar(dados,0,3000));if(guardar.length>MAX_PREVIA) return json({error:'data_too_large'},413);
  return acao==='previa'
    ?mudou(db.prepare("UPDATE conteudo_pedidos SET estado='pronto',previa=?,mudou_em=? WHERE id=? AND estado='buscar' RETURNING id").bind(guardar,agora,id))
    :mudou(db.prepare("UPDATE conteudo_pedidos SET estado='feito',resultado=?,mudou_em=? WHERE id=? AND estado='publicando' RETURNING id").bind(guardar,agora,id));
}

export async function onRequestGet({request,env}) {
  const agora=Math.floor(Date.now()/1000);
  if(await extensaoAutorizada(request,env)) {
    const {results=[]}=await env.DB.prepare("SELECT oferta_id FROM conteudo_pedidos WHERE estado='ler' AND mudou_em>=? ORDER BY id LIMIT 3").bind(agora-LER_VALE_S).all();
    return json({produtos:results.map(l=>l.oferta_id)});
  }
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  const {results=[]}=await env.DB.prepare("SELECT id,oferta_id,estado,leitura,previa FROM conteudo_pedidos WHERE estado IN ('buscar','publicar') AND mudou_em>=? ORDER BY id LIMIT 5")
    .bind(agora-Math.min(BUSCAR_VALE_S,PUBLICAR_VALE_S)).all();
  return json({pedidos:results.map(l=>({...l,leitura:lerJson(l.leitura),previa:lerJson(l.previa)}))});
}

export async function onRequestPost({request,env}) {
  const extensao=await extensaoAutorizada(request,env);
  if(!extensao&&!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_BYTES);}catch(error){
    const grande=error?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const agora=Math.floor(Date.now()/1000);
  return extensao?receberDaExtensao(env.DB,body,agora):receberDoBot(env.DB,body,agora);
}
