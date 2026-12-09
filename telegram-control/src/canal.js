// Landing page do canal (canaltabarato.com.br/entrar?v=a..d): o bot cria um
// link de convite por versão e conta quem entra (e sai) do canal por dia e
// por origem, sem guardar quem foi. As tabelas são as mesmas que o site lê.
const BRT_S = 3 * 3600;
export const VERSOES = ["a", "b", "c", "d"];
const CANAL_PADRAO = "@CanalTaBarato";
const DENTRO = new Set(["member", "administrator", "creator"]);
const FORA = new Set(["left", "kicked"]);

const diaBrt = (agora) => new Date((agora - BRT_S) * 1000).toISOString().slice(0, 10);
const canal = (env) => env.TELEGRAM_CANAL_PRINCIPAL || CANAL_PADRAO;

async function telegram(env, metodo, corpo, fetchImpl) {
  const resposta = await fetchImpl(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${metodo}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo || {}),
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!dados.ok) throw new Error(`telegram_${metodo}_${dados.error_code || resposta.status}`);
  return dados.result;
}

export async function garantirTabelas(db) {
  await db.prepare("CREATE TABLE IF NOT EXISTS lp_metricas(dia TEXT NOT NULL,versao TEXT NOT NULL,visitas INTEGER NOT NULL DEFAULT 0,cliques INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(dia,versao))").run();
  await db.prepare("CREATE TABLE IF NOT EXISTS lp_convites(versao TEXT PRIMARY KEY,link TEXT NOT NULL,criado_em INTEGER NOT NULL)").run();
  await db.prepare("CREATE TABLE IF NOT EXISTS canal_entradas(dia TEXT NOT NULL,origem TEXT NOT NULL,entradas INTEGER NOT NULL DEFAULT 0,saidas INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(dia,origem))").run();
  await db.prepare("CREATE TABLE IF NOT EXISTS lp_info(chave TEXT PRIMARY KEY,valor TEXT,atualizado_em INTEGER)").run();
}

function ehOCanal(chat, env) {
  const alvo = String(canal(env)).toLowerCase();
  if (/^-?\d+$/.test(alvo)) return String(chat?.id) === alvo;
  return `@${String(chat?.username || "").toLowerCase()}` === alvo;
}

// Atualização chat_member do canal: soma 1 em entradas ou saídas da origem.
export async function registrarMembro(evento, env, agora = Math.floor(Date.now() / 1000)) {
  const db = env.MONITOR_DB;
  if (!db || !evento || !ehOCanal(evento.chat, env)) return null;
  const antes = evento.old_chat_member?.status, depois = evento.new_chat_member?.status;
  const entrou = FORA.has(antes) && DENTRO.has(depois);
  const saiu = DENTRO.has(antes) && FORA.has(depois);
  if (!entrou && !saiu) return null;
  const nome = String(evento.invite_link?.name || "");
  const origem = entrou && /^lp-[a-d]$/.test(nome) ? nome : "outros";
  await garantirTabelas(db);
  const coluna = entrou ? "entradas" : "saidas";
  await db.prepare(`INSERT INTO canal_entradas(dia,origem,${coluna}) VALUES(?,?,1) ON CONFLICT(dia,origem) DO UPDATE SET ${coluna}=${coluna}+1`)
    .bind(diaBrt(Number(evento.date) || agora), origem).run();
  return { origem, tipo: coluna };
}

// O webhook precisa pedir "chat_member" (o Telegram não manda por padrão).
export async function garantirAtualizacoes(env, fetchImpl) {
  const info = await telegram(env, "getWebhookInfo", {}, fetchImpl);
  const atuais = Array.isArray(info?.allowed_updates) && info.allowed_updates.length
    ? info.allowed_updates : ["message", "callback_query"];
  if (atuais.includes("chat_member")) return false;
  if (!info?.url || !env.TELEGRAM_WEBHOOK_SECRET) throw new Error("webhook_sem_url");
  await telegram(env, "setWebhook", { url: info.url, secret_token: env.TELEGRAM_WEBHOOK_SECRET,
    allowed_updates: [...atuais, "chat_member"], drop_pending_updates: false }, fetchImpl);
  return true;
}

export async function atualizarMembros(env, agora, fetchImpl) {
  const db = env.MONITOR_DB;
  if (!db || !env.TELEGRAM_BOT_TOKEN) return null;
  const total = await telegram(env, "getChatMemberCount", { chat_id: canal(env) }, fetchImpl);
  await garantirTabelas(db);
  await db.prepare("INSERT INTO lp_info(chave,valor,atualizado_em) VALUES('membros',?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor,atualizado_em=excluded.atualizado_em")
    .bind(String(Number(total) || 0), agora).run();
  return Number(total) || 0;
}

// Um link por versão, criado uma vez só.
export async function garantirConvites(env, agora, fetchImpl) {
  const db = env.MONITOR_DB;
  await garantirTabelas(db);
  const { results = [] } = await db.prepare("SELECT versao,link FROM lp_convites").all();
  const links = Object.fromEntries(results.map((r) => [r.versao, r.link]));
  for (const v of VERSOES) {
    if (links[v]) continue;
    const criado = await telegram(env, "createChatInviteLink", { chat_id: canal(env), name: `lp-${v}` }, fetchImpl);
    links[v] = criado.invite_link;
    await db.prepare("INSERT INTO lp_convites(versao,link,criado_em) VALUES(?,?,?)").bind(v, links[v], agora).run();
  }
  return links;
}

const taxa = (parte, todo) => (todo ? `${Math.round((100 * parte) / todo)}%` : "–");

// Funil dos últimos 7 dias por versão: visitas → cliques → entradas.
export async function textoDoFunil(db, agora) {
  const inicio = diaBrt(agora - 6 * 86400);
  const { results: m = [] } = await db.prepare("SELECT versao,SUM(visitas) v,SUM(cliques) c FROM lp_metricas WHERE dia>=? GROUP BY versao").bind(inicio).all();
  const { results: e = [] } = await db.prepare("SELECT origem,SUM(entradas) e,SUM(saidas) s FROM canal_entradas WHERE dia>=? GROUP BY origem").bind(inicio).all();
  const visitas = Object.fromEntries(m.map((r) => [r.versao, r]));
  const entradas = Object.fromEntries(e.map((r) => [r.origem, Number(r.e) || 0]));
  const linhas = ["📈 Landing page · últimos 7 dias", "visitas → cliques → entradas no canal", ""];
  for (const v of VERSOES) {
    const vis = Number(visitas[v]?.v) || 0, cli = Number(visitas[v]?.c) || 0, ent = entradas[`lp-${v}`] || 0;
    linhas.push(`${v.toUpperCase()}: ${vis} → ${cli} (${taxa(cli, vis)}) → ${ent} (${taxa(ent, cli)} dos cliques)`);
  }
  const totalEnt = e.reduce((s, r) => s + (Number(r.e) || 0), 0), totalSai = e.reduce((s, r) => s + (Number(r.s) || 0), 0);
  linhas.push("", `Canal inteiro: +${totalEnt} entradas · −${totalSai} saídas`);
  return linhas.join("\n");
}

export async function comandoConvites(env, agora, fetchImpl) {
  if (!env.MONITOR_DB) return "⚠️ Banco do monitor não configurado.";
  const avisos = [];
  try {
    if (await garantirAtualizacoes(env, fetchImpl)) avisos.push("✅ Passei a receber as entradas no canal.");
  } catch (erro) {
    avisos.push(`⚠️ Não consegui ativar a contagem de entradas (${String(erro?.message || erro).slice(0, 60)}).`);
  }
  let links = {};
  try {
    links = await garantirConvites(env, agora, fetchImpl);
  } catch (erro) {
    avisos.push(`⚠️ Não consegui criar os links de convite (${String(erro?.message || erro).slice(0, 60)}). `
      + "Confira se o bot é admin do canal com a permissão \"convidar usuários\".");
  }
  await atualizarMembros(env, agora, fetchImpl).catch(() => null);
  const paginas = VERSOES.map((v) => `${v.toUpperCase()}: https://canaltabarato.com.br/entrar?v=${v}${links[v] ? "" : " (sem link próprio)"}`);
  return [...avisos, ...(avisos.length ? [""] : []), "🔗 Páginas para os anúncios:", ...paginas, "",
    await textoDoFunil(env.MONITOR_DB, agora)].join("\n");
}
