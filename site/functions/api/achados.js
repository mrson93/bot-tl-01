import {authorized,json,readJsonLimited} from '../_lib.js';
import {GUARDAR,garantirTabela,limparLista} from '../_achados.js';

// O bot grava aqui a lista de cada carrossel antes de postar no Instagram.
export async function onRequestPost({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let corpo;try{corpo=await readJsonLimited(request,50_000);}catch{return json({error:'invalid_json'},400);}
  const lista=limparLista(corpo);
  if(!lista) return json({error:'invalid_list'},400);
  await garantirTabela(env.DB);
  await env.DB.batch([
    env.DB.prepare('INSERT INTO achados(id,tema,criado_em,itens) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET tema=excluded.tema,criado_em=excluded.criado_em,itens=excluded.itens')
      .bind(lista.id,lista.tema,lista.criado_em,JSON.stringify(lista.itens)),
    // Carrosséis e Top 5 têm cota própria: um não apaga o histórico do outro.
    env.DB.prepare("DELETE FROM achados WHERE id NOT LIKE '%-top5' AND id NOT IN (SELECT id FROM achados WHERE id NOT LIKE '%-top5' ORDER BY criado_em DESC LIMIT ?)").bind(GUARDAR),
    env.DB.prepare("DELETE FROM achados WHERE id LIKE '%-top5' AND id NOT IN (SELECT id FROM achados WHERE id LIKE '%-top5' ORDER BY criado_em DESC LIMIT ?)").bind(GUARDAR),
  ]);
  return json({ok:true,id:lista.id},201);
}
