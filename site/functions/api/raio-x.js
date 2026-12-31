import {authorized,json,readJsonLimited} from '../_lib.js';

// Números do Raio-X dos descontos de cada domingo, guardados para a página com
// a evolução das semanas.
//  POST (token do bot): {dia:"2027-01-03",numeros:{total,caiu,igual,caro,anunciado,medido,
//    faixas:{"20":[ofertas, mais baratas],"40":[...],"60":[...]}}}
const CONTAGENS=['total','caiu','igual','caro'];
export const FAIXAS=['20','40','60'];

// As faixas têm de somar o total e as mais baratas da semana.
function limparFaixas(raw,n){
  const faixas=Object.fromEntries(FAIXAS.map(f=>[f,[0,1].map(i=>Number(raw?.[f]?.[i]))]));
  const pares=Object.values(faixas),soma=i=>pares.reduce((s,p)=>s+p[i],0);
  if(!pares.every(([ofertas,caiu])=>Number.isInteger(ofertas)&&Number.isInteger(caiu)&&caiu>=0&&caiu<=ofertas)) return null;
  return soma(0)===n.total&&soma(1)===n.caiu?faixas:null;
}

export function limparNumeros(raw){
  const n=Object.fromEntries([...CONTAGENS,'anunciado','medido'].map(c=>[c,Number(raw?.[c])]));
  if(!Object.values(n).every(Number.isInteger)||CONTAGENS.some(c=>n[c]<0||n[c]>1_000_000)) return null;
  if(!n.total||n.caiu+n.igual+n.caro!==n.total) return null;
  if(!(n.anunciado>=0&&n.anunciado<=100&&n.medido>=-100&&n.medido<=100)) return null;
  if(raw.faixas===undefined) return n;
  const faixas=limparFaixas(raw.faixas,n);
  return faixas&&{...n,faixas};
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
