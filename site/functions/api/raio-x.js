import {authorized,json,readJsonLimited} from '../_lib.js';

// Números do Raio-X dos descontos de cada domingo, guardados para a página com
// a evolução das semanas.
//  POST (token do bot): {dia:"2027-01-03",numeros:{total,caiu,igual,caro,anunciado,medido}}
const CONTAGENS=['total','caiu','igual','caro'];

export function limparNumeros(raw){
  const n=Object.fromEntries([...CONTAGENS,'anunciado','medido'].map(c=>[c,Number(raw?.[c])]));
  if(!Object.values(n).every(Number.isInteger)||CONTAGENS.some(c=>n[c]<0||n[c]>1_000_000)) return null;
  if(!n.total||n.caiu+n.igual+n.caro!==n.total) return null;
  return n.anunciado>=0&&n.anunciado<=100&&n.medido>=-100&&n.medido<=100?n:null;
}

export async function onRequestPost({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,2000);}catch(erro){
    const grande=erro?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const dia=String(body?.dia||''),numeros=limparNumeros(body?.numeros);
  if(!/^\d{4}-\d{2}-\d{2}$/.test(dia)||!numeros) return json({error:'invalid_data'},400);
  await env.DB.prepare(`INSERT INTO raio_x(dia,numeros,criado_em) VALUES(?,?,?)
    ON CONFLICT(dia) DO UPDATE SET numeros=excluded.numeros,criado_em=excluded.criado_em`)
    .bind(dia,JSON.stringify(numeros),Math.floor(Date.now()/1000)).run();
  return json({ok:true},201);
}
