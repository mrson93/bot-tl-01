import {extensaoAutorizada,json,readJsonLimited} from '../_lib.js';
import {statementsDoPreco} from '../_daily_prices.js';
import {limparLeitura} from './conferencia.js';

// Releitura lenta das ofertas antigas que ainda recebem clique (26/12/2026: 108
// da Amazon paradas há dias, porque nenhuma API lê a loja). A extensão pergunta
// a cada 30 min, abre poucas páginas e devolve o que leu. Desde 27/12/2026
// confere também as que ninguém clicou e seguem nas listas (link morto na
// vitrine) e volta em 4 h na que falhou, para ela sair do site no mesmo dia.
//  GET  (token da extensão): {fila:[ids]}: falhas, clicadas e paradas.
//  POST (token da extensão): {tentados:[ids],leituras:[{id,preco,disponivel}]}.
const MAX_REQUEST_BYTES=10_000;
// O Mac fica acordado poucas horas por dia: 6 por loja a cada rodada.
const POR_LOJA=6;
const MAX_IDS=2*POR_LOJA;
const ID=/^(amazon_[A-Z0-9]{10}|mercadolivre_MLB\d{6,15})$/;
const DIA=86400;
const CLIQUES_DE=30*DIA;
// Página que não deixou o preço claro: espera mais, para não ocupar a fila.
const VOLTA_LIDA=DIA,VOLTA_DUVIDOSA=3*DIA,VOLTA_FALHA=4*3600;
const VISIVEL=30*DIA;   // o mesmo prazo das listas do site (sqlPrecoVivo)

async function tentativas(db,agora){
  await db.prepare('CREATE TABLE IF NOT EXISTS fila_precos(id INTEGER PRIMARY KEY CHECK(id=1),voltar_em TEXT NOT NULL)').run();
  const linha=await db.prepare('SELECT voltar_em FROM fila_precos WHERE id=1').first();
  return Object.fromEntries(Object.entries(JSON.parse(linha?.voltar_em||'{}')).filter(([,em])=>em>agora));
}

export async function montarFila(env,agora=Math.floor(Date.now()/1000)){
  const esperar=await tentativas(env.DB,agora);
  // No Mercado Livre, só produto de catálogo tem página pelo código (/p/MLB…).
  const comPagina="(o.source='Amazon' OR instr(o.destination,'/p/'||substr(o.id,14))>0)";
  const clicadas=env.DB.prepare(`WITH c AS (SELECT offer_id,COUNT(*) n FROM clicks WHERE clicked_at>=?1 GROUP BY offer_id)
    SELECT o.id FROM c JOIN offers o ON o.id=c.offer_id
    WHERE o.availability!='unavailable' AND COALESCE(o.last_seen_at,o.published_at)<?2
      AND o.source IN ('Amazon','Mercado Livre') AND ${comPagina}
    ORDER BY c.n DESC,COALESCE(o.last_seen_at,o.published_at) ASC LIMIT 500`).bind(agora-CLIQUES_DE,agora-DIA);
  const falhas=env.DB.prepare(`SELECT o.id FROM offers o WHERE o.source IN ('Amazon','Mercado Livre') AND o.availability='unverified'
      AND ${comPagina} ORDER BY COALESCE(o.last_checked_at,0) LIMIT 200`);
  // Paradas: ainda nas listas e sem leitura há mais de um dia; a mais antiga primeiro.
  const paradas=fonte=>env.DB.prepare(`SELECT o.id FROM offers o WHERE o.source=?1 AND o.availability='active'
      AND COALESCE(o.last_checked_at,0) BETWEEN ?2 AND ?3 AND COALESCE(o.last_seen_at,o.published_at)>=?2
      AND ${comPagina} ORDER BY COALESCE(o.last_checked_at,0) LIMIT 300`).bind(fonte,agora-VISIVEL,agora-DIA);
  const [f,c,pa,pm]=(await Promise.all([falhas,clicadas,paradas('Amazon'),paradas('Mercado Livre')].map(q=>q.all())))
    .map(r=>(r.results||[]).map(o=>o.id).filter(id=>ID.test(id)&&!(id in esperar)));
  return Object.entries({amazon:pa,mercadolivre:pm}).flatMap(([loja,p])=>{
    const da=lista=>lista.filter(id=>id.startsWith(`${loja}_`)),falhou=da(f),clicou=da(c);
    // Uma vaga para cada tipo e duas para as clicadas; o que sobrar vai na ordem.
    const ordem=[...falhou.slice(0,1),...clicou.slice(0,2),...p.slice(0,1),...falhou,...p,...clicou];
    return [...new Set(ordem)].slice(0,POR_LOJA);
  });
}

// Grava as leituras nas ofertas. Preço que caiu à metade ou dobrou é duvidoso
// (outra variação, outro vendedor): não entra. O preço "de" e o rótulo do Pix
// ficam como estavam; "de" que não é mais maior que o preço sai.
export async function gravarLeituras(env,leituras,agora){
  if(!leituras.length) return [];
  const {results=[]}=await env.DB.prepare(`SELECT id,price,original_price FROM offers WHERE id IN (${leituras.map(()=>'?').join(',')})`)
    .bind(...leituras.map(l=>l.id)).all();
  const ofertas=new Map(results.map(o=>[o.id,o])),statements=[],gravadas=[];
  for(const l of leituras){
    const o=ofertas.get(l.id);
    if(!o) continue;
    if(l.disponivel&&!(l.preco>=o.price*0.5&&l.preco<=o.price*2)) continue;
    gravadas.push(l.id);
    // Esgotada ou fora do ar: sai do site depois de três leituras seguidas assim.
    statements.push(...statementsDoPreco(env,l.id,l.disponivel?{preco:l.preco,nota:null,vendas:null}:null,agora));
    if(l.disponivel&&l.preco!==o.price){
      const de=o.original_price>l.preco?o.original_price:null;
      statements.push(env.DB.prepare('UPDATE offers SET original_price=?,discount=? WHERE id=?')
        .bind(de,de?Math.round((1-l.preco/de)*1000)/10:0,l.id));
    }
  }
  if(statements.length) await env.DB.batch(statements);
  return gravadas;
}

export async function onRequestGet({request,env}){
  if(!await extensaoAutorizada(request,env)) return json({error:'unauthorized'},401);
  return json({fila:await montarFila(env)});
}

export async function onRequestPost({request,env}){
  if(!await extensaoAutorizada(request,env)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const grande=error instanceof Error&&error.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const lista=campo=>(Array.isArray(body?.[campo])?body[campo]:[]).slice(0,MAX_IDS);
  const tentados=[...new Set(lista('tentados').map(String).filter(id=>ID.test(id)))];
  if(!tentados.length) return json({error:'invalid_tentados'},400);
  const agora=Math.floor(Date.now()/1000);
  const leituras=[...new Map(lista('leituras').map(limparLeitura).filter(l=>l&&tentados.includes(l.id)).map(l=>[l.id,l])).values()];
  const gravadas=await gravarLeituras(env,leituras,agora);
  const voltar=await tentativas(env.DB,agora);
  const falhou=new Set(leituras.filter(l=>!l.disponivel).map(l=>l.id));
  for(const id of tentados) voltar[id]=agora+(!gravadas.includes(id)?VOLTA_DUVIDOSA:falhou.has(id)?VOLTA_FALHA:VOLTA_LIDA);
  await env.DB.prepare('INSERT INTO fila_precos(id,voltar_em) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET voltar_em=excluded.voltar_em')
    .bind(JSON.stringify(voltar)).run();
  return json({ok:true,tentados:tentados.length,gravadas:gravadas.length},201);
}
