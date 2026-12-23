// Peças usadas pelas rotinas das duas lojas: token do site, aviso de status
// ao site, esperas, trava contra dois envios ao mesmo tempo e envio atrasado.
export const SITE = "https://canaltabarato.com.br";
const SITE_STATUS = `${SITE}/api/ml-status`;

export const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

export async function tokenDoSite() {
  const { tokenSite } = await chrome.storage.local.get("tokenSite");
  if (!tokenSite) throw new Error("Falta salvar o token do site.");
  return tokenSite;
}

// POST em JSON para o site com o token; devolve a resposta já conferida.
export async function enviarAoSite(caminho, corpo, token, fetchImpl = fetch) {
  const resposta = await fetchImpl(`${SITE}${caminho}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
  if (resposta.status === 401) throw new Error("O site recusou o token. Confira na janela da extensão.");
  if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
  return resposta;
}

// Confere o token direto com o site (sem ler nenhuma loja): a lista do
// monitor de preços só responde a quem tem o token da extensão.
export async function conferirToken(fetchImpl = fetch) {
  try {
    const token = await tokenDoSite();
    const resposta = await fetchImpl(`${SITE}/api/ml-monitor`, { headers: { Authorization: `Bearer ${token}` } });
    if (resposta.status === 401) return { ok: false, erro: "O site recusou o token." };
    if (!resposta.ok) return { ok: false, erro: `O site respondeu ${resposta.status}. Tente de novo em alguns minutos.` };
    return { ok: true };
  } catch (erro) {
    return { ok: false, erro: String(erro?.message || erro) };
  }
}

// Só o tipo da leitura e uma frase curta do erro: o bot avisa o dono quando
// uma leitura para. Falhar aqui não atrapalha a leitura.
export async function reportarStatus(tipo, resultado, fetchImpl = fetch) {
  try {
    const { tokenSite } = await chrome.storage.local.get("tokenSite");
    if (!tokenSite || !resultado) return;
    await fetchImpl(SITE_STATUS, {
      method: "POST",
      headers: { Authorization: `Bearer ${tokenSite}`, "Content-Type": "application/json" },
      body: JSON.stringify({ tipo, ok: Boolean(resultado.ok), erro: resultado.ok ? "" : String(resultado.erro || "").slice(0, 160) }),
    });
  } catch { /* sem rede: o próximo envio conta */ }
}

// Guarda o resultado (com o horário) e avisa o site.
export async function registrar(chave, tipo, resultado, extra = {}) {
  await chrome.storage.local.set({ [chave]: { ...resultado, em: Date.now() }, ...extra });
  await reportarStatus(tipo, resultado);
  return resultado;
}

export function comLimite(promessa, ms) {
  let relogio;
  const limite = new Promise((_, falha) => { relogio = setTimeout(() => falha(new Error("tempo_esgotado")), ms); });
  return Promise.race([promessa, limite]).finally(() => clearTimeout(relogio));
}

// Espera a aba terminar de carregar. Com `falhar`, o tempo esgotado é erro;
// sem, segue em frente (a leitura descobre se a página veio vazia).
export function esperarCarregar(abaId, limite = 30000, falhar = "") {
  return new Promise((pronto, falhou) => {
    const relogio = setTimeout(() => fim(Boolean(falhar)), limite);
    function fim(erro) {
      clearTimeout(relogio);
      chrome.tabs.onUpdated.removeListener(ouvir);
      if (erro) falhou(new Error(falhar)); else pronto();
    }
    function ouvir(id, mudanca) {
      if (id === abaId && mudanca.status === "complete") fim(false);
    }
    chrome.tabs.onUpdated.addListener(ouvir);
  });
}

// --- Guias abertas pela extensão --------------------------------------------
// Cada guia aberta fica anotada até ser fechada. Se a leitura for interrompida
// (Mac dormindo, extensão recarregada ou suspensa), a guia sobra: a próxima
// rotina fecha as anotadas há mais de GUIA_ESQUECIDA_MS. Guia sua nunca entra
// na anotação; e uma que você passou a usar (em primeiro plano) fica aberta.
export const GUIA_ESQUECIDA_MS = 10 * 60 * 1000;
// Guias que uma leitura desta execução ainda usa. Fica só na memória: se o Mac
// dormir no meio, a leitura continua ao acordar e a guia não pode ser fechada;
// se a extensão for reiniciada, a lista some e a guia vira esquecida.
const emUso = new Set();
let filaGuias = Promise.resolve();   // uma alteração da anotação por vez

function anotarGuias(mudar) {
  const vez = filaGuias.then(async () => {
    const { guiasAbertas } = await chrome.storage.local.get("guiasAbertas");
    const guias = { ...guiasAbertas };
    const saida = await mudar(guias);
    await chrome.storage.local.set({ guiasAbertas: guias });
    return saida;
  });
  filaGuias = vez.catch(() => {});
  return vez;
}

export async function abrirGuia(url) {
  const aba = await chrome.tabs.create({ url, active: false });
  emUso.add(aba.id);
  await anotarGuias((guias) => { guias[aba.id] = { origem: new URL(url).origin, em: Date.now() }; }).catch(() => {});
  return aba;
}

export async function fecharGuia(id) {
  await chrome.tabs.remove(id).catch(() => {});
  emUso.delete(id);
  await anotarGuias((guias) => { delete guias[id]; }).catch(() => {});
}

// A guia foi aberta pela extensão? Se sim, renova o prazo (vai ser usada agora).
export function reaproveitarGuia(id) {
  return anotarGuias((guias) => {
    if (!guias[id]) return false;
    emUso.add(id);
    guias[id].em = Date.now();
    return true;
  }).catch(() => false);
}

export function fecharEsquecidas(agora = Date.now()) {
  return anotarGuias(async (guias) => {
    let fechadas = 0;
    for (const [id, { origem, em }] of Object.entries(guias)) {
      if (agora - em < GUIA_ESQUECIDA_MS || emUso.has(Number(id))) continue;
      delete guias[id];
      const aba = await chrome.tabs.get(Number(id)).catch(() => null);
      // Conferir o endereço: depois de reabrir o navegador, o número pode ser de outra guia.
      if (!aba || aba.active || !String(aba.url || aba.pendingUrl || "").startsWith(`${origem}/`)) continue;
      await chrome.tabs.remove(aba.id).catch(() => {});
      fechadas += 1;
    }
    return fechadas;
  }).catch(() => 0);
}

// O Chrome às vezes perde um alarme (Mac dormindo, extensão suspensa): ao
// acordar, a rotina que passou do prazo roda de novo.
export const TRAVA_MS = 5 * 60 * 1000;

export function deveEnviarAtrasado(ultimoSucessoEm, agora, enviandoDesde, minutos) {
  if (enviandoDesde && agora - enviandoDesde < TRAVA_MS) return false;
  return !ultimoSucessoEm || agora - ultimoSucessoEm > minutos * 60 * 1000;
}

// Um envio por vez para cada rotina (alarme, botão e envio atrasado podem
// chegar juntos). A trava fica no storage porque o service worker reinicia.
export async function comTrava(chave, rodar) {
  const { [chave]: desde } = await chrome.storage.local.get(chave);
  if (desde && Date.now() - desde < TRAVA_MS) {
    return { ok: false, erro: "Já tem um envio em andamento. Tente de novo em alguns minutos." };
  }
  await chrome.storage.local.set({ [chave]: Date.now() });
  try {
    return await rodar();
  } finally {
    await chrome.storage.local.set({ [chave]: 0 });
  }
}
