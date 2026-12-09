import {claimPublicAction} from '../_abuse.js';
import {authorized,json,readJsonLimited} from '../_lib.js';
import {VERSOES,diaEmSaoPaulo,garantirTabelas} from '../_landing.js';

// Visitas e cliques no botão da landing page (/entrar), por dia e versão.
// Só contagem: a mesma pessoa conta uma vez por hora (HMAC temporário, sem IP).
const TIPOS={visita:'visitas',clique:'cliques'};

export async function onRequestPost({request,env}) {
  if(!String(request.headers.get('Content-Type')||'').toLowerCase().startsWith('application/json')) return json({erro:'tipo'},415);
  let dados;
  try{ dados=await readJsonLimited(request,256); }catch{ return json({erro:'json'},400); }
  const versao=String(dados?.versao||''),coluna=TIPOS[String(dados?.tipo||'')];
  if(!VERSOES.includes(versao)||!coluna) return json({erro:'dados'},400);
  const claim=await claimPublicAction({env,request,purpose:`lp-${dados.tipo}`,resource:versao,windowSeconds:3600,limiter:env.METRICS_RATE_LIMITER});
  if(claim.reason==='rate_limited') return json({erro:'limite'},429);
  if(!claim.accepted) return json({ok:true,contado:false},202);
  await garantirTabelas(env.DB);
  await env.DB.prepare(`INSERT INTO lp_metricas(dia,versao,${coluna}) VALUES(?,?,1)
    ON CONFLICT(dia,versao) DO UPDATE SET ${coluna}=${coluna}+1`).bind(diaEmSaoPaulo(),versao).run();
  return json({ok:true},202);
}

// Resumo de um dia (YYYY-MM-DD) para o relatório do bot: funil por versão e
// entradas/saídas do canal (contadas pelo Worker do bot).
export async function onRequestGet({request,env}) {
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({erro:'unauthorized'},401);
  const dia=String(new URL(request.url).searchParams.get('dia')||'');
  if(!/^\d{4}-\d{2}-\d{2}$/.test(dia)) return json({erro:'dia'},400);
  await garantirTabelas(env.DB);
  const [metricas,entradas]=await Promise.all([
    env.DB.prepare('SELECT versao,visitas,cliques FROM lp_metricas WHERE dia=?').bind(dia).all(),
    env.DB.prepare('SELECT origem,entradas,saidas FROM canal_entradas WHERE dia=?').bind(dia).all(),
  ]);
  const versoes={};
  for(const v of VERSOES) versoes[v]={visitas:0,cliques:0,entradas:0};
  for(const r of metricas.results||[]) if(versoes[r.versao]) Object.assign(versoes[r.versao],{visitas:Number(r.visitas)||0,cliques:Number(r.cliques)||0});
  let total=0,saidas=0;
  for(const r of entradas.results||[]){
    total+=Number(r.entradas)||0;saidas+=Number(r.saidas)||0;
    const v=String(r.origem).replace(/^lp-/,'');
    if(String(r.origem).startsWith('lp-')&&versoes[v]) versoes[v].entradas=Number(r.entradas)||0;
  }
  return json({dia,versoes,entradas_canal:total,saidas_canal:saidas});
}
