// A extensão do Mercado Livre manda ao site o resultado de cada leitura
// (tabela ml_status, gravada por /api/ml-status). Aqui o Worker avisa o dono
// no privado quando ela para de ler, com o motivo provável, e quando volta.
import { hora } from "./campanha.js";

const BRT_S = 3 * 3600;
export const PARADA_S = 45 * 60;
const REPETIR_S = 3 * 3600;
const EM_USO_S = 7 * 86400;          // sem leitura há uma semana: extensão desligada de propósito
const SILENCIO = [0, 7];             // 0h às 7h (Brasília): não acorda o dono

const verificacao = (erro) => /verifica/i.test(String(erro || ""));

async function telegram(env, corpo, fetchImpl) {
  const resposta = await fetchImpl(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: env.TELEGRAM_ADMIN_ID, disable_web_page_preview: true, ...corpo }),
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!dados.ok) throw new Error(`telegram_${dados.error_code || resposta.status}`);
}

// Último ok e último erro de qualquer leitura. null = extensão antiga (sem
// status) ou sem uso na última semana.
export async function estadoDaExtensao(db, agora) {
  const { results = [] } = await db.prepare("SELECT tipo,ultimo_ok,ultimo_erro_em,ultimo_erro FROM ml_status")
    .all().catch(() => ({ results: [] }));
  const ultimoOk = Math.max(0, ...results.map((r) => Number(r.ultimo_ok || 0)));
  if (!ultimoOk || agora - ultimoOk > EM_USO_S) return null;
  const comErro = results.filter((r) => Number(r.ultimo_erro_em || 0) > ultimoOk)
    .sort((a, b) => Number(b.ultimo_erro_em) - Number(a.ultimo_erro_em))[0];
  return { ultimoOk, erroEm: comErro ? Number(comErro.ultimo_erro_em) : 0, erro: comErro?.ultimo_erro || "" };
}

// O que dizer agora (ou null se está tudo bem).
export function diagnostico(estado, agora) {
  if (!estado) return null;
  if (estado.erroEm && verificacao(estado.erro)) {
    return { tipo: "verificacao", texto: `⚠️ Extensão do Mercado Livre: o ML pediu verificação de segurança às ${hora(estado.erroEm)}. `
      + "Abra mercadolivre.com.br no Chrome, faça a verificação e clique em \"Enviar agora\" na extensão." };
  }
  if (agora - estado.ultimoOk < PARADA_S) return null;
  if (estado.erroEm) {
    return { tipo: "erro", texto: `⚠️ Extensão do Mercado Livre sem ler desde ${hora(estado.ultimoOk)}. `
      + `Último erro (${hora(estado.erroEm)}): ${String(estado.erro).slice(0, 160)}` };
  }
  return { tipo: "silencio", texto: `⚠️ Extensão do Mercado Livre sem ler desde ${hora(estado.ultimoOk)} e sem dar notícia: `
    + "o Mac pode ter dormido ou o Chrome está fechado. Deixe o Mac acordado com o Chrome aberto." };
}

async function meta(db, chave) {
  const linha = await db.prepare("SELECT valor FROM ml_status_meta WHERE chave=?").bind(chave).first().catch(() => null);
  return linha?.valor ?? null;
}
const gravarMeta = (db, chave, valor) => db.prepare(
  "INSERT INTO ml_status_meta(chave,valor) VALUES(?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
).bind(chave, String(valor)).run();

export async function avisarExtensao(env, agora, fetchImpl = fetch) {
  const db = env.MONITOR_DB;
  if (!db || !env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_ADMIN_ID) return null;
  if (new Date(agora * 1000).getUTCMinutes() % 5) return null;
  const estado = await estadoDaExtensao(db, agora);
  if (!estado) return null;
  await db.prepare("CREATE TABLE IF NOT EXISTS ml_status_meta(chave TEXT PRIMARY KEY,valor TEXT)").run();
  const atual = diagnostico(estado, agora);
  const avisado = await meta(db, "aviso");
  if (!atual) {
    if (!avisado) return null;
    await gravarMeta(db, "aviso", "");
    await telegram(env, { text: `✅ Extensão do Mercado Livre voltou a ler às ${hora(estado.ultimoOk)}.` }, fetchImpl);
    return "voltou";
  }
  const horaBrt = new Date((agora - BRT_S) * 1000).getUTCHours();
  if (horaBrt >= SILENCIO[0] && horaBrt < SILENCIO[1]) return null;
  const [tipoAvisado, avisadoEm] = String(avisado || "").split(":");
  if (tipoAvisado === atual.tipo && agora - Number(avisadoEm || 0) < REPETIR_S) return null;
  await gravarMeta(db, "aviso", `${atual.tipo}:${agora}`);
  await telegram(env, { text: atual.texto }, fetchImpl);
  return atual.tipo;
}
