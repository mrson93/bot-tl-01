// Lê os mais vendidos do Mercado Livre neste navegador (logado, sem a
// verificação anti-robô que o Mercado Livre mostra ao servidor do bot) e
// guarda uma cópia no site. O bot usa essa cópia quando a API não traz preço.
import { lerPagina, pediuVerificacao } from "./leitura.js";
import { lerCupons } from "./cupons.js";
import { PAGINA_CAMPANHA, horaDeLer, lerCampanha } from "./campanha.js";
import { lerProduto, paginaDoProduto } from "./monitor.js";

const SITE = "https://canaltabarato.com.br/api/ml-list";
const BASE = "https://www.mercadolivre.com.br/mais-vendidos/";
// Página "Ofertas" (desconto de verdade): a 1ª página e mais uma, em rodízio.
const OFERTAS = "https://www.mercadolivre.com.br/ofertas";
const PAGINAS_OFERTAS = 5;
export function paginasDeOfertas(rodizio) {
  return [OFERTAS, `${OFERTAS}?page=${2 + (Number(rodizio) || 0) % (PAGINAS_OFERTAS - 1)}`];
}
// Mesmas categorias que o bot usa (config.MERCADOLIVRE_CATEGORIAS).
export const CATEGORIAS_PADRAO = ["MLB1574", "MLB5726", "MLB1000", "MLB1648", "MLB1051", "MLB1246",
  "MLB1276", "MLB263532", "MLB1144", "MLB1132", "MLB1071", "MLB1430"];
const ALARME = "enviar-mais-vendidos";
const ALARME_CUPONS = "enviar-cupons";
const SITE_CUPONS = "https://canaltabarato.com.br/api/ml-coupons";
const CUPONS_MINUTOS = 30;
// Cupons com hora marcada da campanha de Natal/12.12: o alarme bate a cada
// minuto, mas só lê a página a cada 15 min ou perto de um horário de resgate.
const ALARME_CAMPANHA = "enviar-campanha";
const SITE_CAMPANHA = "https://canaltabarato.com.br/api/ml-campanha";
// Produtos de catálogo do monitor de preços (a API recusa o catálogo): de hora em hora.
const ALARME_MONITOR = "enviar-monitor";
const SITE_MONITOR = "https://canaltabarato.com.br/api/ml-monitor";
const MONITOR_MINUTOS = 60;
// Resultado de cada leitura (ok ou o erro): o bot avisa o dono quando ela para.
const SITE_STATUS = "https://canaltabarato.com.br/api/ml-status";
export const CAMPANHA_ATE = Date.parse("2026-12-31T03:00:00Z");
const INTERVALO_MINUTOS = 60;
const POR_RODADA = 4;
const PAUSA_MS = 4000;

const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

// Só o tipo da leitura e uma frase curta do erro. Falhar aqui não atrapalha a leitura.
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

// Lido do service worker, o Mercado Livre não recebe o login (cookie de
// terceiro) e devolve uma página vazia, sem produtos. A leitura roda dentro
// de uma aba do Mercado Livre: a que estiver aberta ou uma aberta em segundo
// plano só para isso (fechada no fim).
function esperarCarregar(abaId) {
  return new Promise((resolver) => {
    const limite = setTimeout(fim, 30000);
    function fim() {
      clearTimeout(limite);
      chrome.tabs.onUpdated.removeListener(ouvir);
      resolver();
    }
    function ouvir(id, mudanca) {
      if (id === abaId && mudanca.status === "complete") fim();
    }
    chrome.tabs.onUpdated.addListener(ouvir);
  });
}

// Só usa uma aba sua do Mercado Livre se ela estiver carregada e acordada (o
// Chrome "adormece" abas paradas e a leitura ficava esperando para sempre);
// senão abre uma em segundo plano, que fecha no fim.
async function abaDoMercadoLivre(evitar = null) {
  const abas = await chrome.tabs.query({ url: "https://www.mercadolivre.com.br/*" });
  const pronta = abas.find((aba) => aba.id !== evitar && aba.status === "complete" && !aba.discarded && !aba.frozen);
  if (pronta?.id) return { id: pronta.id, temporaria: false };
  const nova = await chrome.tabs.create({ url: "https://www.mercadolivre.com.br/", active: false });
  await esperarCarregar(nova.id);
  return { id: nova.id, temporaria: true };
}

// A aba usada pode ser fechada no meio do envio (era uma aba sua do Mercado
// Livre): troca por outra (ou abre uma em segundo plano) e tenta de novo.
const LIMITE_LEITURA_MS = 60000;

function comLimite(promessa, ms) {
  let relogio;
  const limite = new Promise((_, falha) => { relogio = setTimeout(() => falha(new Error("tempo_esgotado")), ms); });
  return Promise.race([promessa, limite]).finally(() => clearTimeout(relogio));
}

async function baixarNaAba(aba, endereco) {
  try {
    return await comLimite(lerNaAbaDoMl(aba.id, endereco), LIMITE_LEITURA_MS);
  } catch (erro) {
    if (!/No tab with id|tab was closed|Frame with ID|No frame|tempo_esgotado|discarded/i.test(String(erro?.message || erro))) throw erro;
    // Aba fechada, adormecida ou travada: abre uma própria e tenta de novo.
    if (aba.temporaria) await chrome.tabs.remove(aba.id).catch(() => {});
    const nova = await chrome.tabs.create({ url: "https://www.mercadolivre.com.br/", active: false });
    await esperarCarregar(nova.id);
    Object.assign(aba, { id: nova.id, temporaria: true });
    return comLimite(lerNaAbaDoMl(aba.id, endereco), LIMITE_LEITURA_MS);
  }
}

async function lerNaAbaDoMl(abaId, endereco) {
  const [{ result } = {}] = await chrome.scripting.executeScript({
    target: { tabId: abaId },
    func: async (url) => {
      const r = await fetch(url, { credentials: "include", cache: "no-store" });
      return { html: await r.text(), url: r.url, status: r.status };
    },
    args: [endereco],
  });
  if (!result) throw new Error("Não consegui ler a página na aba do Mercado Livre.");
  return result;
}

async function lerCategoria(aba, categoria, endereco = BASE + categoria) {
  const pagina = await baixarNaAba(aba, endereco);
  if (pediuVerificacao(pagina.html, pagina.url)) {
    throw new Error("O Mercado Livre pediu verificação. Abra mercadolivre.com.br e entre na conta.");
  }
  if (pagina.status >= 400) throw new Error(`O Mercado Livre respondeu ${pagina.status}`);
  const produtos = lerPagina(pagina.html, categoria);
  if (!produtos.length && pagina.html.length < 50000) {
    throw new Error("A página veio sem produtos: confira se está logado no Mercado Livre neste navegador.");
  }
  return produtos;
}

export function categoriasDaRodada(lista, inicio, quantidade = POR_RODADA) {
  if (!lista.length) return [];
  return Array.from({ length: Math.min(quantidade, lista.length) }, (_, i) => lista[(inicio + i) % lista.length]);
}

// O Chrome às vezes perde o alarme de hora em hora (Mac dormindo, extensão
// suspensa): em 25/11/2026 ela ficou 7 h sem enviar, sem erro nenhum. Por
// isso, a cada vez que a extensão acorda, confere o alarme, e uma página do
// Mercado Livre aberta dispara o envio atrasado.
export const ATRASO_MINUTOS = 70;
const TRAVA_MS = 5 * 60 * 1000;

export function deveEnviarAtrasado(ultimoSucessoEm, agora, enviandoDesde) {
  if (enviandoDesde && agora - enviandoDesde < TRAVA_MS) return false;
  return !ultimoSucessoEm || agora - ultimoSucessoEm > ATRASO_MINUTOS * 60 * 1000;
}

async function garantirAgendamento() {
  const alarme = await chrome.alarms.get(ALARME);
  if (!alarme) agendar();
  if (!(await chrome.alarms.get(ALARME_CUPONS))) agendarCupons();
  if (Date.now() < CAMPANHA_ATE && !(await chrome.alarms.get(ALARME_CAMPANHA))) agendarCampanha();
  if (!(await chrome.alarms.get(ALARME_MONITOR))) agendarMonitor();
}

function agendarMonitor() {
  chrome.alarms.create(ALARME_MONITOR, { delayInMinutes: 5, periodInMinutes: MONITOR_MINUTOS });
}

async function enviarMonitor() {
  const { tokenSite } = await chrome.storage.local.get("tokenSite");
  let resultado;
  try {
    if (!tokenSite) throw new Error("Falta salvar o token do site.");
    const cabecalho = { Authorization: `Bearer ${tokenSite}` };
    const lista = await fetch(SITE_MONITOR, { headers: cabecalho });
    if (!lista.ok) throw new Error(`O site respondeu ${lista.status}`);
    const { produtos = [] } = await lista.json();
    if (!produtos.length) {
      resultado = { ok: true, produtos: 0 };
    } else {
      const leituras = [];
      const aba = await abaDoMercadoLivre();
      try {
        for (const [i, id] of produtos.entries()) {
          if (i) await esperar(PAUSA_MS);
          const pagina = await baixarNaAba(aba, paginaDoProduto(id));
          if (pediuVerificacao(pagina.html, pagina.url)) throw new Error("O Mercado Livre pediu verificação.");
          if (pagina.status === 404) { leituras.push({ id_produto: id, preco: null, disponivel: false }); continue; }
          const lido = lerProduto(pagina.html, id);
          if (lido) leituras.push({ id_produto: id, ...lido });
        }
      } finally {
        if (aba.temporaria) await chrome.tabs.remove(aba.id).catch(() => {});
      }
      if (!leituras.length) throw new Error("As páginas dos produtos vieram sem preço.");
      const resposta = await fetch(SITE_MONITOR, {
        method: "POST", headers: { ...cabecalho, "Content-Type": "application/json" }, body: JSON.stringify({ leituras }),
      });
      if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
      resultado = { ok: true, produtos: leituras.length };
    }
  } catch (erro) {
    resultado = { ok: false, erro: String(erro?.message || erro) };
  }
  await chrome.storage.local.set({ ultimoEnvioMonitor: { ...resultado, em: Date.now() } });
  if (resultado.ok && !resultado.produtos) return resultado;   // nada para ler não é leitura
  await reportarStatus("monitor", resultado);
  return resultado;
}

function agendarCampanha() {
  if (Date.now() < CAMPANHA_ATE) chrome.alarms.create(ALARME_CAMPANHA, { delayInMinutes: 1, periodInMinutes: 1 });
}

let lendoCampanha = false;

async function enviarCampanha(forcar = false) {
  if (Date.now() >= CAMPANHA_ATE) { await chrome.alarms.clear(ALARME_CAMPANHA); return { ok: false, erro: "Campanha encerrada." }; }
  const { tokenSite, campanhaEventos = [], campanhaLidaEm = 0 } = await chrome.storage.local.get(["tokenSite", "campanhaEventos", "campanhaLidaEm"]);
  const agora = Math.floor(Date.now() / 1000);
  if (lendoCampanha || (!forcar && !horaDeLer(campanhaEventos, campanhaLidaEm, agora))) return null;
  lendoCampanha = true;
  let resultado;
  try {
    await chrome.storage.local.set({ campanhaLidaEm: agora });
    if (!tokenSite) throw new Error("Falta salvar o token do site.");
    const aba = await abaDoMercadoLivre();
    let pagina;
    try {
      pagina = await baixarNaAba(aba, PAGINA_CAMPANHA);
    } finally {
      if (aba.temporaria) await chrome.tabs.remove(aba.id).catch(() => {});
    }
    if (pediuVerificacao(pagina.html, pagina.url)) throw new Error("O Mercado Livre pediu verificação.");
    const cupons = lerCampanha(pagina.html);
    if (!cupons.length) throw new Error("A página da campanha veio sem cupons.");
    const resposta = await fetch(SITE_CAMPANHA, {
      method: "POST",
      headers: { Authorization: `Bearer ${tokenSite}`, "Content-Type": "application/json" },
      body: JSON.stringify({ coupons: cupons }),
    });
    if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
    const eventos = cupons.flatMap((c) => [c.rescue_at, c.starts_at]).filter((t) => t > agora - 3600);
    await chrome.storage.local.set({ campanhaEventos: [...new Set(eventos)].slice(0, 60) });
    resultado = { ok: true, cupons: cupons.length };
  } catch (erro) {
    resultado = { ok: false, erro: String(erro?.message || erro) };
  } finally {
    lendoCampanha = false;
  }
  await chrome.storage.local.set({ ultimoEnvioCampanha: { ...resultado, em: Date.now() } });
  await reportarStatus("campanha", resultado);
  return resultado;
}

// Cupons públicos da página de cupons, a cada 30 minutos.
async function enviarCupons() {
  const { tokenSite } = await chrome.storage.local.get("tokenSite");
  let resultado;
  try {
    if (!tokenSite) throw new Error("Falta salvar o token do site.");
    const aba = await abaDoMercadoLivre();
    let pagina;
    try {
      pagina = await baixarNaAba(aba, "https://www.mercadolivre.com.br/cupons");
    } finally {
      if (aba.temporaria) await chrome.tabs.remove(aba.id).catch(() => {});
    }
    if (pediuVerificacao(pagina.html, pagina.url)) throw new Error("O Mercado Livre pediu verificação.");
    const cupons = lerCupons(pagina.html);
    if (!cupons.length) throw new Error("A página de cupons veio sem cupons.");
    const resposta = await fetch(SITE_CUPONS, {
      method: "POST",
      headers: { Authorization: `Bearer ${tokenSite}`, "Content-Type": "application/json" },
      body: JSON.stringify({ coupons: cupons }),
    });
    if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
    resultado = { ok: true, cupons: cupons.length };
  } catch (erro) {
    resultado = { ok: false, erro: String(erro?.message || erro) };
  }
  await chrome.storage.local.set({ ultimoEnvioCupons: { ...resultado, em: Date.now() } });
  await reportarStatus("cupons", resultado);
  return resultado;
}

function agendarCupons() {
  chrome.alarms.create(ALARME_CUPONS, { delayInMinutes: 2, periodInMinutes: CUPONS_MINUTOS });
}

async function enviarSeAtrasado() {
  const { ultimoSucessoEm, enviandoDesde } = await chrome.storage.local.get(["ultimoSucessoEm", "enviandoDesde"]);
  if (deveEnviarAtrasado(ultimoSucessoEm, Date.now(), enviandoDesde)) await enviar();
}

async function enviar() {
  const { enviandoDesde } = await chrome.storage.local.get("enviandoDesde");
  if (enviandoDesde && Date.now() - enviandoDesde < TRAVA_MS) {
    return { ok: false, erro: "Já tem um envio em andamento. Tente de novo em alguns minutos." };
  }
  await chrome.storage.local.set({ enviandoDesde: Date.now() });
  try {
    return await enviarAgora();
  } finally {
    await chrome.storage.local.set({ enviandoDesde: 0 });
    await garantirAgendamento();
  }
}

async function enviarAgora() {
  const { tokenSite, rodizio = 0 } = await chrome.storage.local.get(["tokenSite", "rodizio"]);
  const { categorias } = await chrome.storage.sync.get("categorias");
  const lista = Array.isArray(categorias) && categorias.length ? categorias : CATEGORIAS_PADRAO;
  const escolhidas = categoriasDaRodada(lista, rodizio);
  let resultado;
  try {
    if (!tokenSite) throw new Error("Falta salvar o token do site.");
    const produtos = [];
    const aba = await abaDoMercadoLivre();
    try {
      for (const [i, categoria] of escolhidas.entries()) {
        if (i) await esperar(PAUSA_MS);
        produtos.push(...await lerCategoria(aba, categoria));
      }
      // Ofertas do dia: se falhar, segue com os mais vendidos.
      for (const endereco of paginasDeOfertas(rodizio)) {
        await esperar(PAUSA_MS);
        try {
          produtos.push(...await lerCategoria(aba, "ofertas", endereco));
        } catch { /* página de ofertas fora do ar: não derruba o envio */ }
      }
    } finally {
      if (aba.temporaria) await chrome.tabs.remove(aba.id).catch(() => {});
    }
    if (!produtos.length) throw new Error("As páginas de mais vendidos vieram sem produtos.");
    const resposta = await fetch(SITE, {
      method: "POST",
      headers: { Authorization: `Bearer ${tokenSite}`, "Content-Type": "application/json" },
      body: JSON.stringify({ categories: escolhidas, items: produtos }),
    });
    if (resposta.status === 401) throw new Error("O site recusou o token. Confira nas opções.");
    if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
    await chrome.storage.local.set({ rodizio: (rodizio + escolhidas.length) % lista.length });
    resultado = { ok: true, produtos: produtos.length, categorias: escolhidas };
  } catch (erro) {
    resultado = { ok: false, erro: String(erro?.message || erro) };
  }
  const em = Date.now();
  await chrome.storage.local.set({ ultimoEnvio: { ...resultado, em }, ...(resultado.ok ? { ultimoSucessoEm: em } : {}) });
  await reportarStatus("lista", resultado);
  return resultado;
}

function agendar() {
  chrome.alarms.create(ALARME, { delayInMinutes: 1, periodInMinutes: INTERVALO_MINUTOS });
  agendarCupons();
  agendarCampanha();
  agendarMonitor();
}

if (globalThis.chrome?.runtime?.onInstalled) {
  chrome.runtime.onInstalled.addListener(agendar);
  chrome.runtime.onStartup.addListener(agendar);
  chrome.alarms.onAlarm.addListener((alarme) => {
    if (alarme.name === ALARME) enviar();
    if (alarme.name === ALARME_CUPONS) enviarCupons();
    if (alarme.name === ALARME_CAMPANHA) enviarCampanha();
    if (alarme.name === ALARME_MONITOR) enviarMonitor();
  });
  // Toda vez que a extensão acorda (alarme, mensagem, aba): o alarme existe?
  garantirAgendamento();
  // Página do Mercado Livre carregada com o envio atrasado: envia agora.
  chrome.tabs.onUpdated.addListener((_id, mudanca, aba) => {
    if (mudanca.status === "complete" && String(aba?.url || "").startsWith("https://www.mercadolivre.com.br/")) {
      enviarSeAtrasado();
    }
  });
  // Botão "Enviar agora" das opções.
  chrome.runtime.onMessage.addListener((mensagem, _remetente, responder) => {
    if (mensagem?.tipo === "enviar-monitor") {
      enviarMonitor().then(responder);
      return true;
    }
    if (mensagem?.tipo === "enviar-campanha") {
      enviarCampanha(true).then(responder);
      return true;
    }
    if (mensagem?.tipo === "enviar-cupons") {
      enviarCupons().then(responder);
      return true;
    }
    if (mensagem?.tipo !== "enviar-mais-vendidos") return false;
    enviar().then(responder);
    return true;
  });
}
