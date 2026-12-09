// Votos "funcionou / não funcionou" nos posts do canal de cupons.
// Guarda só o voto e um resumo irreversível de quem votou (para cada pessoa
// valer um voto por cupom); nada de nome, @ ou ID do Telegram em texto claro.

export const PREFIXO = "cv:";
const ROTULO_SIM = "👍 Funcionou";
const ROTULO_NAO = "👎 Não funcionou";

export function dadosDoVoto(cupomId, voto) {
  const dados = `${PREFIXO}${voto ? 1 : 0}:${String(cupomId || "")}`;
  // O Telegram aceita até 64 bytes em callback_data.
  return new TextEncoder().encode(dados).length <= 64 && cupomId ? dados : null;
}

export function linhaDeVotos(cupomId, sim = 0, nao = 0) {
  const dadosSim = dadosDoVoto(cupomId, true);
  const dadosNao = dadosDoVoto(cupomId, false);
  if (!dadosSim || !dadosNao) return null;
  return [
    { text: sim ? `${ROTULO_SIM} (${sim})` : ROTULO_SIM, callback_data: dadosSim },
    { text: nao ? `${ROTULO_NAO} (${nao})` : ROTULO_NAO, callback_data: dadosNao },
  ];
}

export function lerVoto(dados) {
  const texto = String(dados || "");
  if (!texto.startsWith(PREFIXO)) return null;
  const resto = texto.slice(PREFIXO.length);
  const separador = resto.indexOf(":");
  if (separador !== 1) return null;
  const voto = resto[0];
  const cupomId = resto.slice(2);
  if (!["0", "1"].includes(voto) || !cupomId) return null;
  return { cupomId, voto: Number(voto) };
}

export async function garantirTabelaVotos(db) {
  await db.prepare(`CREATE TABLE IF NOT EXISTS cupom_votos (
    cupom_id TEXT NOT NULL, usuario TEXT NOT NULL, voto INTEGER NOT NULL,
    votado_em INTEGER NOT NULL, PRIMARY KEY (cupom_id, usuario))`).run();
}

async function resumoDoUsuario(userId, segredo) {
  const dados = new TextEncoder().encode(`${segredo}:${userId}`);
  const hash = await crypto.subtle.digest("SHA-256", dados);
  return [...new Uint8Array(hash)].slice(0, 16).map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function contarVotos(db, cupomId) {
  const linha = await db.prepare(
    "SELECT COALESCE(SUM(voto=1),0) AS sim, COALESCE(SUM(voto=0),0) AS nao FROM cupom_votos WHERE cupom_id=?",
  ).bind(cupomId).first();
  return { sim: Number(linha?.sim) || 0, nao: Number(linha?.nao) || 0 };
}

// Troca só a linha dos votos no teclado do post, mantendo os outros botões.
export function tecladoComVotos(teclado, cupomId, sim, nao) {
  const linhas = Array.isArray(teclado?.inline_keyboard) ? teclado.inline_keyboard : [];
  const nova = linhaDeVotos(cupomId, sim, nao);
  const outras = linhas.filter((linha) => !(Array.isArray(linha)
    && linha.some((botao) => String(botao?.callback_data || "").startsWith(PREFIXO))));
  return { inline_keyboard: nova ? [...outras, nova] : outras };
}

export async function registrarVoto(callback, env, telegram) {
  const voto = lerVoto(callback?.data);
  const userId = callback?.from?.id;
  const responder = (text) => telegram("answerCallbackQuery", { callback_query_id: callback?.id, text });
  if (!voto || !userId || !env.MONITOR_DB) {
    await responder("Não consegui registrar o voto").catch(() => {});
    return false;
  }
  const segredo = String(env.TELEGRAM_WEBHOOK_SECRET || "ta-barato");
  const usuario = await resumoDoUsuario(userId, segredo);
  await garantirTabelaVotos(env.MONITOR_DB);
  await env.MONITOR_DB.prepare(
    `INSERT INTO cupom_votos(cupom_id,usuario,voto,votado_em) VALUES(?,?,?,?)
     ON CONFLICT(cupom_id,usuario) DO UPDATE SET voto=excluded.voto,votado_em=excluded.votado_em`,
  ).bind(voto.cupomId, usuario, voto.voto, Math.floor(Date.now() / 1000)).run();
  const { sim, nao } = await contarVotos(env.MONITOR_DB, voto.cupomId);
  await responder(voto.voto
    ? "Valeu! Isso ajuda quem vem depois 🙌"
    : "Valeu por avisar! Cupom com muitas falhas desce na lista do site.").catch(() => {});
  const mensagem = callback?.message;
  if (mensagem?.chat?.id && mensagem?.message_id) {
    await telegram("editMessageReplyMarkup", {
      chat_id: mensagem.chat.id, message_id: mensagem.message_id,
      reply_markup: tecladoComVotos(mensagem.reply_markup, voto.cupomId, sim, nao),
    }).catch(() => {});
  }
  return true;
}
