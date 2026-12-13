import {authorized,extensaoAutorizada,json,readJsonLimited} from '../_lib.js';

// Cupons com hora marcada da campanha do Mercado Livre (página /natal), lidos
// pela extensão "Tá Barato · Mercado Livre". O radar do Worker lê a tabela a
// cada minuto e posta o lembrete 5 min antes do resgate, o "LIBEROU AGORA" e
// o "esgotou" — só com o que a página do Mercado Livre informa.
const MAX_REQUEST_BYTES=100_000;
const MAX_COUPONS=80;
const CAMPANHA=/^\d{4,15}$/;
const STATUS=/^[A-Z_]{2,20}$/;
// Situações em que o cupom acabou antes da hora (sem orçamento = esgotou).
export const ESGOTADO=new Set(['NO_BUDGET','SOLD_OUT','OUT_OF_STOCK']);

const texto=(valor,limite)=>String(valor||'').replace(/\s+/g,' ').trim().slice(0,limite);
function reais(valor){
  const n=Number(valor);
  return Number.isFinite(n)&&n>=0&&n<1_000_000?Math.round(n*100)/100:null;
}
function momento(valor){
  const n=Number(valor);
  return Number.isInteger(n)&&n>1_600_000_000&&n<2_200_000_000?n:null;
}

export function cleanCampaignCoupon(raw){
  const c={
    id:String(raw?.id||''),
    titulo:texto(raw?.title,40),
    categoria:texto(raw?.category,60),
    minimo:texto(raw?.min_text,60),
    limite:texto(raw?.cap_text,60),
    min_valor:reais(raw?.min_value),
    status:String(raw?.status||'').toUpperCase(),
    resgate_em:momento(raw?.rescue_at),
    inicio:momento(raw?.starts_at),
    fim:momento(raw?.expires_at),
  };
  if(!CAMPANHA.test(c.id)||!/OFF/i.test(c.titulo)||!STATUS.test(c.status)) return null;
  if(!c.inicio||!c.fim||c.fim<=c.inicio) return null;
  if(!c.resgate_em||c.resgate_em>c.inicio) c.resgate_em=c.inicio;
  return c;
}

export async function ensureCampaignTable(db){
  await db.prepare(`CREATE TABLE IF NOT EXISTS ml_campanha(id TEXT PRIMARY KEY,titulo TEXT NOT NULL,categoria TEXT,
    minimo TEXT,limite TEXT,min_valor REAL,status TEXT NOT NULL,resgate_em INTEGER NOT NULL,inicio INTEGER NOT NULL,
    fim INTEGER NOT NULL,visto_em INTEGER NOT NULL,esgotado_em INTEGER,lembrete_msg INTEGER,principal_msg INTEGER,
    liberado INTEGER NOT NULL DEFAULT 0,esgotado_postado INTEGER NOT NULL DEFAULT 0)`).run();
}

export async function onRequestPost({request,env}){
  if(!await extensaoAutorizada(request,env)) return json({error:'unauthorized'},401);
  if(Number(request.headers.get('Content-Length')||0)>MAX_REQUEST_BYTES) return json({error:'too_large'},413);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const tooLarge=error instanceof Error&&error.message==='too_large';
    return json({error:tooLarge?'too_large':'invalid_json'},tooLarge?413:400);
  }
  const raw=Array.isArray(body?.coupons)?body.coupons:[];
  if(!raw.length||raw.length>MAX_COUPONS) return json({error:'invalid_coupons'},400);
  const seen=new Set();
  const coupons=raw.map(cleanCampaignCoupon).filter(c=>c&&!seen.has(c.id)&&seen.add(c.id));
  if(!coupons.length) return json({error:'no_coupons'},422);
  const now=Math.floor(Date.now()/1000);
  await ensureCampaignTable(env.DB);
  for(const c of coupons){
    // "Esgotou às HH:MM": a primeira leitura sem orçamento depois de liberar.
    const esgotou=ESGOTADO.has(c.status)&&now>=c.resgate_em&&now<c.fim?now:null;
    await env.DB.prepare(`INSERT INTO ml_campanha(id,titulo,categoria,minimo,limite,min_valor,status,resgate_em,inicio,fim,visto_em,esgotado_em)
      VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET titulo=excluded.titulo,categoria=excluded.categoria,
      minimo=excluded.minimo,limite=excluded.limite,min_valor=excluded.min_valor,status=excluded.status,
      resgate_em=excluded.resgate_em,inicio=excluded.inicio,fim=excluded.fim,visto_em=excluded.visto_em,
      esgotado_em=COALESCE(ml_campanha.esgotado_em,excluded.esgotado_em)`)
      .bind(c.id,c.titulo,c.categoria,c.minimo,c.limite,c.min_valor,c.status,c.resgate_em,c.inicio,c.fim,now,esgotou).run();
  }
  return json({ok:true,coupons:coupons.length,captured_at:now},201);
}
