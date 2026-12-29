import {reservarRecalculo} from './_offer_stats.js';

// Caderno de preços (28/12/2026): as listas que a extensão já lê trazem centenas
// de produtos com preço, e só os publicados tinham histórico. Sem 7 dias de
// registro o bot não pode dizer "menor preço que vimos" nem medir o desconto.
// Uma linha por produto, com o menor preço de cada dia: gravar só no primeiro
// envio do dia ou quando o preço baixa cabe no limite diário do D1.
export const DIAS_GUARDADOS=90;
const DIA=86400,FUSO=3*3600;
const ID=/^(amazon_[A-Z0-9]{10}|mercadolivre_MLB\d{6,15})$/;

export const diaBrasilia=now=>new Date((now-FUSO)*1000).toISOString().slice(0,10);

// "2026-12-28=29.99;2026-12-29=31" com o preço de hoje; null se nada muda.
export function anotar(texto,dia,preco,desde){
  const partes=String(texto||'').split(';').filter(p=>p.slice(0,10)>=desde&&p[10]==='=');
  const ultima=partes.at(-1);
  if(ultima?.slice(0,10)===dia){
    if(Number(ultima.slice(11))<=preco) return null;
    partes.pop();
  }
  partes.push(`${dia}=${preco}`);
  return partes.join(';');
}

// Produtos lidos agora: [{id,price,original_price}]. Devolve quantos gravou.
export async function anotarNoCaderno(env,produtos,now){
  const unicos=new Map();
  for(const p of produtos) if(ID.test(p.id)&&p.price>0&&!unicos.has(p.id)) unicos.set(p.id,p);
  if(!unicos.size) return 0;
  const {results=[]}=await env.DB.prepare(
    'SELECT id,precos FROM caderno_precos WHERE id IN (SELECT value FROM json_each(?1))').bind(JSON.stringify([...unicos.keys()])).all();
  const guardados=new Map(results.map(r=>[r.id,r.precos]));
  const dia=diaBrasilia(now),desde=diaBrasilia(now-DIAS_GUARDADOS*DIA),linhas=[];
  for(const [id,p] of unicos){
    const precos=anotar(guardados.get(id),dia,p.price,desde);
    if(precos) linhas.push([id,precos,p.original_price>p.price?Math.round((1-p.price/p.original_price)*1000)/10:0]);
  }
  if(linhas.length) await env.DB.prepare(`INSERT INTO caderno_precos(id,precos,anunciado,visto_em)
    SELECT json_extract(value,'$[0]'),json_extract(value,'$[1]'),json_extract(value,'$[2]'),?2 FROM json_each(?1) WHERE true
    ON CONFLICT(id) DO UPDATE SET precos=excluded.precos,anunciado=excluded.anunciado,visto_em=excluded.visto_em`)
    .bind(JSON.stringify(linhas),now).run();
  // Uma vez por dia sai quem não aparece há 90 dias.
  if(linhas.length&&await reservarRecalculo(env.DB,'caderno_precos_meta',now,DIA))
    await env.DB.prepare('DELETE FROM caderno_precos WHERE visto_em<?').bind(now-DIAS_GUARDADOS*DIA).run();
  return linhas.length;
}

// Para os envios da extensão: o caderno nunca derruba a cópia, que já foi salva.
export async function anotarSemFalhar(env,produtos,now){
  try{return await anotarNoCaderno(env,produtos,now);}
  catch(erro){console.error(JSON.stringify({event:'caderno_precos',result:'failed',reason:String(erro?.message||erro).slice(0,80)}));return null;}
}

// Dias de um produto no caderno: [['2026-12-28',29.99,epoch]]. Sem a tabela ou
// sem o produto, lista vazia: o histórico do caderno é sempre um complemento.
export const lerDias=texto=>String(texto||'').split(';').map(p=>[p.slice(0,10),Number(p.slice(11))])
  .filter(([dia,preco])=>/^\d{4}-\d{2}-\d{2}$/.test(dia)&&preco>0).map(([dia,preco])=>[dia,preco,Math.floor(Date.parse(`${dia}T15:00:00Z`)/1000)]);
export async function diasDoCaderno(env,id){
  if(!ID.test(id)) return [];
  try{return lerDias((await env.DB.prepare('SELECT precos FROM caderno_precos WHERE id=?').bind(id).first())?.precos);}
  catch{return [];}
}

// Oferta que estreia no site leva os dias que o caderno já tem: o gráfico e o
// selo de preço da página não começam do zero.
export async function levarAoSite(env,id){
  if(!ID.test(id)) return 0;
  const dias=lerDias((await env.DB.prepare('SELECT precos FROM caderno_precos WHERE id=?').bind(id).first())?.precos);
  if(!dias.length) return 0;
  const r=await env.DB.prepare(`INSERT INTO offer_prices(offer_id,observed_on,price,observed_at)
    SELECT ?1,json_extract(value,'$[0]'),json_extract(value,'$[1]'),json_extract(value,'$[2]') FROM json_each(?2) WHERE true
    ON CONFLICT(offer_id,observed_on) DO NOTHING`).bind(id,JSON.stringify(dias)).run();
  return Number(r?.meta?.changes)||0;
}
