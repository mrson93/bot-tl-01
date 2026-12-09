// Landing page do canal para anúncios (/entrar). Dados compartilhados entre a
// página, a contagem (/api/lp-metric) e o Worker do bot, que cria os links de
// convite (lp_convites) e conta quem entra por eles (canal_entradas).
export const VERSOES=['a','b','c','d'];
export const CANAL_PADRAO='https://t.me/CanalTaBarato';

export function versaoValida(valor) {
  const v=String(valor||'').toLowerCase();
  return VERSOES.includes(v)?v:'a';
}

export function diaEmSaoPaulo(momento=Date.now()) {
  return new Intl.DateTimeFormat('en-CA',{timeZone:'America/Sao_Paulo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(momento));
}

export async function garantirTabelas(db) {
  await db.prepare('CREATE TABLE IF NOT EXISTS lp_metricas(dia TEXT NOT NULL,versao TEXT NOT NULL,visitas INTEGER NOT NULL DEFAULT 0,cliques INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(dia,versao))').run();
  await db.prepare('CREATE TABLE IF NOT EXISTS lp_convites(versao TEXT PRIMARY KEY,link TEXT NOT NULL,criado_em INTEGER NOT NULL)').run();
  await db.prepare('CREATE TABLE IF NOT EXISTS canal_entradas(dia TEXT NOT NULL,origem TEXT NOT NULL,entradas INTEGER NOT NULL DEFAULT 0,saidas INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(dia,origem))').run();
  await db.prepare('CREATE TABLE IF NOT EXISTS lp_info(chave TEXT PRIMARY KEY,valor TEXT,atualizado_em INTEGER)').run();
}

// Link de convite próprio da versão (criado pelo bot com /convites) ou o canal.
export function linkValido(link) {
  return /^https:\/\/t\.me\/\+[A-Za-z0-9_-]{8,64}$/.test(String(link||''));
}
