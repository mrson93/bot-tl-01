// Cupons com hora marcada da campanha do Mercado Livre (página /natal), que a
// extensão do Chrome lê e guarda em ml_campanha. A cada minuto, junto com o
// radar: agenda do dia às 8h, lembrete 5 min antes do resgate, "LIBEROU
// AGORA" na hora e "esgotou às HH:MM" no lembrete quando acaba. Tudo com os
// dados da página (valor, onde vale, mínimo, limite e horários).

import { estadoDaExtensao } from "./extensao.js";

const SITE = "https://canaltabarato.com.br";
const CANAL_CUPONS_PADRAO = "@CanalTaBaratoCupons";
const CANAL_PRINCIPAL_PADRAO = "@CanalTaBarato";
const BRT_S = 3 * 3600;
const LEMBRETE_ANTES_S = 5 * 60;
const ATRASO_MAX_S = 30 * 60;
const AGORA_MAX_S = 5 * 60; // depois disso o LIBEROU diz a hora ("LIBEROU ÀS 12H")
const AGENDA_HORA = 8;
const LEITURA_PARADA_S = 2 * 3600;
const ESGOTADO = new Set(["NO_BUDGET", "SOLD_OUT", "OUT_OF_STOCK"]);
const ENCERRADO = new Set([...ESGOTADO, "FINISHED", "EXPIRED"]);
export const CAMPANHA_ATE = Date.parse("2026-12-31T03:00:00Z") / 1000;

const escaparHtml = (texto) => String(texto).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function hora(momento) {
  const d = new Date((momento - BRT_S) * 1000);
  const h = d.getUTCHours(), m = d.getUTCMinutes();
  return m ? `${String(h).padStart(2, "0")}h${String(m).padStart(2, "0")}` : `${String(h).padStart(2, "0")}h`;
}

export function dia(momento) {
  const d = new Date((momento - BRT_S) * 1000);
  return `${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

const diaChave = (momento) => new Date((momento - BRT_S) * 1000).toISOString().slice(0, 10);

// Até 12/12: "do 12.12"; depois, "de Natal".
export function nomeDaCampanha(momento) {
  return diaChave(momento) <= "2026-12-12" ? "do 12.12" : "de Natal";
}
const NOME = (momento) => nomeDaCampanha(momento).toUpperCase();

const ondeVale = (c) => {
  const lugar = String(c.categoria || "").trim();
  return lugar ? `em ${lugar.toLowerCase()}` : "em produtos selecionados";
};

// "Uso das 00h às 09h de 06/12" (cupom resgatado antes) ou "Vale das 09h às 12h".
export function linhaDoUso(c) {
  const fimDia = dia(c.fim) !== dia(c.inicio) ? ` de ${dia(c.fim)}` : "";
  if (c.inicio > c.resgate_em) {
    return `🛍 Uso das ${hora(c.inicio)}${dia(c.inicio) !== dia(c.resgate_em) ? ` de ${dia(c.inicio)}` : ""} às ${hora(c.fim)}${fimDia}`;
  }
  return `🛍 Vale das ${hora(c.inicio)} às ${hora(c.fim)}${fimDia}`;
}

function linhasDoCupom(c) {
  const linhas = [`💸 ${escaparHtml(c.titulo)} ${escaparHtml(ondeVale(c))}`];
  if (c.minimo) linhas.push(`🛒 ${escaparHtml(c.minimo)}`);
  if (c.limite && !/^R\$/.test(c.titulo)) linhas.push(`🔝 ${escaparHtml(c.limite)}`);
  linhas.push(`🔓 Resgate a partir das ${hora(c.resgate_em)}`, linhaDoUso(c));
  return linhas;
}

export function textoDoLembrete(c, esgotadoEm = null) {
  const linhas = [`⏰ <b>CUPOM ${NOME(c.resgate_em)} ÀS ${hora(c.resgate_em).toUpperCase()} · MERCADO LIVRE</b>`, "",
    ...linhasDoCupom(c), ""];
  if (esgotadoEm) linhas.push(`❌ <b>Esgotou às ${hora(esgotadoEm)}.</b> Fique de olho nos próximos horários.`);
  else linhas.push("👉 Na hora, toque no botão, entre na sua conta e toque em Resgatar.", "⏳ Tem quantidade limitada: pode esgotar antes do fim.");
  linhas.push("", "#MercadoLivre #Cupom");
  return linhas.join("\n");
}

// "LIBEROU AGORA" na hora; atrasado (ou editado depois) diz a hora do resgate.
// Com esgotadoEm, vira a versão editada quando o cupom esgota.
export function textoDoLiberou(c, { agora = c.resgate_em, esgotadoEm = null } = {}) {
  const quando = !esgotadoEm && agora - c.resgate_em <= AGORA_MAX_S ? "AGORA" : `ÀS ${hora(c.resgate_em).toUpperCase()}`;
  const linhas = [`🚨 <b>LIBEROU ${quando} · ${escaparHtml(c.titulo)} ${escaparHtml(ondeVale(c).toUpperCase())}</b>`, "",
    ...linhasDoCupom(c).filter((l) => !l.startsWith("🔓")), ""];
  linhas.push(esgotadoEm ? `❌ <b>Esgotou às ${hora(esgotadoEm)}.</b> Fique de olho nos próximos horários.` : "Resgate antes que acabe.");
  return linhas.join("\n");
}

export function textoDaAgenda(cupons, momento) {
  const linhas = [`🗓 <b>CUPONS ${NOME(momento)} HOJE · MERCADO LIVRE</b>`, ""];
  for (const c of cupons) {
    const minimo = c.min_valor ? ` · mín. R$ ${String(c.min_valor).replace(".", ",")}` : "";
    linhas.push(`• <b>${hora(c.resgate_em)}</b>: ${escaparHtml(c.titulo)} ${escaparHtml(ondeVale(c))}${escaparHtml(minimo)}`);
  }
  linhas.push("", "⏰ Avisamos aqui 5 minutos antes de cada um.", "", "#MercadoLivre #Cupom");
  return linhas.join("\n");
}

// Cupom resgatado antes (ex.: resgata às 19h, usa às 00h): na hora de usar.
export function textoDoUso(c, esgotadoEm = null) {
  const fimDia = dia(c.fim) !== dia(c.inicio) ? ` de ${dia(c.fim)}` : "";
  const linhas = [`✅ <b>JÁ PODE USAR · ${escaparHtml(c.titulo)} ${escaparHtml(ondeVale(c).toUpperCase())}</b>`, ""];
  linhas.push(esgotadoEm
    ? `O resgate esgotou às ${hora(esgotadoEm)}, mas quem pegou o cupom já pode usar até as ${hora(c.fim)}${fimDia}.`
    : `Quem resgatou já pode usar até as ${hora(c.fim)}${fimDia}.`);
  if (c.minimo) linhas.push(`🛒 ${escaparHtml(c.minimo)}`);
  if (c.limite && !/^R\$/.test(c.titulo)) linhas.push(`🔝 ${escaparHtml(c.limite)}`);
  linhas.push("", "👉 O desconto aparece no carrinho, na hora de pagar.", "", "#MercadoLivre #Cupom");
  return linhas.join("\n");
}

// Cupons só no canal de cupons (14/12/2026): CAMPANHA_NO_PRINCIPAL=1 religa a
// cópia dos cupons de todo o site no canal principal.
const vaiNoPrincipal = (c, env) => env.CAMPANHA_NO_PRINCIPAL === "1" && /todo o site/i.test(String(c.categoria || ""));

async function telegram(env, metodo, corpo, fetchImpl) {
  const resposta = await fetchImpl(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${metodo}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo),
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!dados.ok) throw new Error(`telegram_${metodo}_${dados.error_code || resposta.status}`);
  return dados.result;
}

function registrarFalhaDeEnvio(error) {
  console.error(JSON.stringify({ event: "campanha_envio_failed", reason: String(error?.message || error).slice(0, 80) }));
  return null;
}

// Botão: página da campanha com o nosso código de afiliado (cupons-natal);
// sem ela, a página de cupons do Mercado Livre.
async function linkDaCampanha(db) {
  const linha = await db.prepare("SELECT slug FROM store_links WHERE slug='cupons-natal'").first().catch(() => null);
  return `${SITE}/loja/${linha?.slug || "cupons-mercadolivre"}?c=telegram`;
}

async function meta(db, chave) {
  const linha = await db.prepare("SELECT valor FROM ml_campanha_meta WHERE chave=?").bind(chave).first().catch(() => null);
  return linha?.valor ?? null;
}
const gravarMeta = (db, chave, valor) => db.prepare("INSERT INTO ml_campanha_meta(chave,valor) VALUES(?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor")
  .bind(chave, String(valor)).run();

let tabelasProntas = false;
export function _zerarCampanha() { tabelasProntas = false; }

async function garantirTabelas(db) {
  if (tabelasProntas) return;
  await db.prepare(`CREATE TABLE IF NOT EXISTS ml_campanha(id TEXT PRIMARY KEY,titulo TEXT NOT NULL,categoria TEXT,
    minimo TEXT,limite TEXT,min_valor REAL,status TEXT NOT NULL,resgate_em INTEGER NOT NULL,inicio INTEGER NOT NULL,
    fim INTEGER NOT NULL,visto_em INTEGER NOT NULL,esgotado_em INTEGER,lembrete_msg INTEGER,principal_msg INTEGER,
    liberado INTEGER NOT NULL DEFAULT 0,esgotado_postado INTEGER NOT NULL DEFAULT 0)`).run();
  // Aviso "JÁ PODE USAR" (06/12/2026): mensagem do LIBEROU e se já avisou o uso.
  await db.prepare("ALTER TABLE ml_campanha ADD COLUMN liberou_msg INTEGER").run().catch(() => {});
  await db.prepare("ALTER TABLE ml_campanha ADD COLUMN uso_postado INTEGER NOT NULL DEFAULT 0").run().catch(() => {});
  // Cupom de todo o site sem lembrete no canal principal (08/12/2026): o LIBEROU vai para lá.
  await db.prepare("ALTER TABLE ml_campanha ADD COLUMN principal_liberou INTEGER").run().catch(() => {});
  await db.prepare("CREATE TABLE IF NOT EXISTS ml_campanha_meta(chave TEXT PRIMARY KEY,valor TEXT)").run();
  tabelasProntas = true;
}

// Há cupom lido pela extensão para esse horário? O radar do canal de origem
// não repete o aviso (o da extensão tem os dados certos).
export async function campanhaCobreHorario(db, alvo) {
  const linha = await db.prepare("SELECT 1 AS ok FROM ml_campanha WHERE resgate_em BETWEEN ? AND ? LIMIT 1")
    .bind(alvo - 600, alvo + 600).first().catch(() => null);
  return Boolean(linha?.ok);
}

export async function runCampanha(env, agora, fetchImpl = fetch) {
  const db = env.MONITOR_DB;
  if (!db || !env.TELEGRAM_BOT_TOKEN || agora >= CAMPANHA_ATE) return null;
  await garantirTabelas(db);
  const { results: cupons = [] } = await db.prepare(
    "SELECT * FROM ml_campanha WHERE fim>? AND resgate_em<? ORDER BY resgate_em,id").bind(agora - 86400, agora + 86400).all();
  const canal = env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO;
  const principal = env.TELEGRAM_CANAL_PRINCIPAL || CANAL_PRINCIPAL_PADRAO;
  const feito = { agenda: 0, lembretes: 0, liberados: 0, esgotados: 0, usos: 0 };
  if (!cupons.length) { await avisarLeituraParada(env, db, agora, fetchImpl); return feito; }
  const link = await linkDaCampanha(db);
  const botao = (texto) => ({ inline_keyboard: [[{ text: texto, url: link }]] });

  // Agenda do dia, às 8h (uma vez por dia), com os cupons que liberam até 23h59.
  const agoraBrt = new Date((agora - BRT_S) * 1000);
  const hoje = diaChave(agora);
  if (agoraBrt.getUTCHours() === AGENDA_HORA && await meta(db, "agenda") !== hoje) {
    const fimDoDia = Math.floor(Date.parse(`${hoje}T00:00:00Z`) / 1000) + BRT_S + 86400;
    const doDia = cupons.filter((c) => c.resgate_em > agora && c.resgate_em < fimDoDia && !ENCERRADO.has(c.status));
    await gravarMeta(db, "agenda", hoje);
    if (doDia.length) {
      await telegram(env, "sendMessage", { chat_id: canal, text: textoDaAgenda(doDia, agora), parse_mode: "HTML",
        disable_web_page_preview: true, reply_markup: botao(`🎟 Ver cupons ${nomeDaCampanha(agora)}`) }, fetchImpl).catch(registrarFalhaDeEnvio);
      feito.agenda = 1;
    }
  }

  for (const c of cupons) {
    // Lembrete 5 min antes do resgate.
    if (c.lembrete_msg == null && c.resgate_em > agora && c.resgate_em <= agora + LEMBRETE_ANTES_S && !ENCERRADO.has(c.status)) {
      const corpo = { text: textoDoLembrete(c), parse_mode: "HTML", disable_web_page_preview: true,
        reply_markup: botao("🎟 Abrir página de cupons") };
      const post = await telegram(env, "sendMessage", { chat_id: canal, ...corpo }, fetchImpl).catch(registrarFalhaDeEnvio);
      const noPrincipal = vaiNoPrincipal(c, env)
        ? await telegram(env, "sendMessage", { chat_id: principal, ...corpo }, fetchImpl).catch(registrarFalhaDeEnvio) : null;
      await db.prepare("UPDATE ml_campanha SET lembrete_msg=?,principal_msg=? WHERE id=?")
        .bind(post?.message_id || -1, noPrincipal?.message_id || null, c.id).run();
      c.lembrete_msg = post?.message_id || -1;
      feito.lembretes += 1;
    }
    // Na hora: "LIBEROU AGORA" respondendo ao lembrete.
    if (!c.liberado && c.resgate_em <= agora) {
      await db.prepare("UPDATE ml_campanha SET liberado=1 WHERE id=?").bind(c.id).run();
      if (agora - c.resgate_em <= ATRASO_MAX_S && !ENCERRADO.has(c.status)) {
        const corpo = { text: textoDoLiberou(c, { agora }), parse_mode: "HTML", disable_web_page_preview: true,
          reply_markup: botao("🛒 Resgatar agora") };
        const post = await telegram(env, "sendMessage", { chat_id: canal, ...corpo,
          ...(c.lembrete_msg > 0 ? { reply_to_message_id: c.lembrete_msg } : {}) }, fetchImpl).catch(registrarFalhaDeEnvio);
        if (post?.message_id) {
          await db.prepare("UPDATE ml_campanha SET liberou_msg=? WHERE id=?").bind(post.message_id, c.id).run();
          c.liberou_msg = post.message_id;
        }
        // Cupom de todo o site que não teve lembrete no canal principal (apareceu
        // na página em cima da hora): o LIBEROU vai para lá também.
        if (vaiNoPrincipal(c, env) && !(c.principal_msg > 0)) {
          const noPrincipal = await telegram(env, "sendMessage", { chat_id: principal, ...corpo }, fetchImpl).catch(registrarFalhaDeEnvio);
          if (noPrincipal?.message_id) {
            await db.prepare("UPDATE ml_campanha SET principal_liberou=? WHERE id=?").bind(noPrincipal.message_id, c.id).run();
            c.principal_liberou = noPrincipal.message_id;
          }
        }
        feito.liberados += 1;
      }
    }
    // Esgotou: o lembrete ganha "Esgotou às HH:MM" (no canal de cupons e no
    // principal); sem lembrete, o próprio LIBEROU ganha a marca.
    if (c.esgotado_em && !c.esgotado_postado && ESGOTADO.has(c.status)) {
      await db.prepare("UPDATE ml_campanha SET esgotado_postado=1 WHERE id=?").bind(c.id).run();
      const lembrete = textoDoLembrete(c, c.esgotado_em);
      const liberou = textoDoLiberou(c, { esgotadoEm: c.esgotado_em });
      const edicoes = [
        c.lembrete_msg > 0 ? [canal, c.lembrete_msg, lembrete] : [canal, c.liberou_msg, liberou],
        c.principal_msg > 0 ? [principal, c.principal_msg, lembrete] : [principal, c.principal_liberou, liberou],
      ];
      for (const [chat, msg, texto] of edicoes) {
        if (!(msg > 0)) continue;
        await telegram(env, "editMessageText", { chat_id: chat, message_id: msg, text: texto, parse_mode: "HTML",
          disable_web_page_preview: true, reply_markup: botao(`🎟 Ver cupons ${nomeDaCampanha(c.resgate_em)}`) }, fetchImpl).catch(registrarFalhaDeEnvio);
      }
      feito.esgotados += 1;
    }
    // Resgatado antes e usado depois: "JÁ PODE USAR" quando o uso começa,
    // só nos cupons que avisamos e até 30 min depois (mesmo com o resgate esgotado).
    const avisado = c.lembrete_msg > 0 || c.liberou_msg > 0;
    if (!c.uso_postado && c.inicio > c.resgate_em && c.inicio <= agora && avisado) {
      await db.prepare("UPDATE ml_campanha SET uso_postado=1 WHERE id=?").bind(c.id).run();
      if (agora - c.inicio <= ATRASO_MAX_S && c.status !== "FINISHED" && c.status !== "EXPIRED") {
        const texto = textoDoUso(c, ESGOTADO.has(c.status) ? c.esgotado_em : null);
        const destinos = [[canal, c.lembrete_msg > 0 ? c.lembrete_msg : c.liberou_msg]];
        if (vaiNoPrincipal(c, env)) destinos.push([principal, c.principal_msg > 0 ? c.principal_msg : c.principal_liberou]);
        for (const [chat, responder] of destinos) {
          await telegram(env, "sendMessage", { chat_id: chat, text: texto, parse_mode: "HTML", disable_web_page_preview: true,
            ...(responder > 0 ? { reply_to_message_id: responder } : {}),
            reply_markup: botao(`🛒 Comprar com o cupom`) }, fetchImpl).catch(registrarFalhaDeEnvio);
        }
        feito.usos += 1;
      }
    }
  }
  await avisarLeituraParada(env, db, agora, fetchImpl);
  return feito;
}

// A extensão parou de ler a página (notebook desligado, saiu da conta):
// avisa o admin, no máximo a cada 6 h.
async function avisarLeituraParada(env, db, agora, fetchImpl) {
  if (!env.TELEGRAM_ADMIN_ID || new Date(agora * 1000).getUTCMinutes() % 10) return;
  // Extensão 1.12+ manda o status de cada leitura: o aviso geral (extensao.js) cuida disso.
  if (await estadoDaExtensao(db, agora)) return;
  const linha = await db.prepare("SELECT MAX(visto_em) AS ultima,MAX(fim) AS fim FROM ml_campanha").first().catch(() => null);
  const ultima = Number(linha?.ultima || 0);
  // Sem cupom conhecido do último dia: a campanha acabou na página, não avisa.
  if (!ultima || agora - ultima < LEITURA_PARADA_S || Number(linha?.fim || 0) < agora - 86400) return;
  const avisado = Number(await meta(db, "aviso_leitura") || 0);
  if (agora - avisado < 6 * 3600) return;
  await gravarMeta(db, "aviso_leitura", agora);
  const horas = Math.floor((agora - ultima) / 3600);
  await telegram(env, "sendMessage", { chat_id: env.TELEGRAM_ADMIN_ID, disable_web_page_preview: true,
    text: `🎄 Cupons ${nomeDaCampanha(agora)}: a extensão do Mercado Livre não lê a página há ${horas} h. `
      + "Abra o Chrome logado no Mercado Livre (ou clique em \"Enviar cupons do 12.12 agora\" na extensão). "
      + "Enquanto isso, o radar segue avisando pelos canais de origem." }, fetchImpl).catch(registrarFalhaDeEnvio);
}
