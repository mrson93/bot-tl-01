import { escolherOfertas, paginaDaVez } from "./escolha.js";

// Lê a lista de ideias da Amazon a partir deste navegador (IP de casa, que a
// Amazon não recusa como faz com o GitHub) e guarda a cópia no site. O bot do
// canal usa essa cópia em vez de baixar a lista ele mesmo.
const SITE = "https://canaltabarato.com.br/api/amazon-list";
// A vitrine (nome da loja de afiliado na Amazon) vem só das opções da extensão.
const PADRAO = { listaId: "2ZUSMM2BR8LVZ", vitrine: "" };
const ALARME = "enviar-lista";
const INTERVALO_MINUTOS = 30;
// A lista aceita até 400 produtos: lê ela inteira (cerca de 13 por página).
const MAX_PAGINAS = 30;
const ESTADO_ROLAGEM = /data-a-state="\{&quot;key&quot;:&quot;listScrollState&quot;\}">(\{.*?\})<\/script>/s;
const TOKEN_PAGINA = /name="pageToken" value="([^"]+)"/;
const MAIS_PAGINAS = /name="shouldListLoadMoreFlag" value="(\w+)"/;

function desescapar(texto) {
  return texto.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">").replace(/&amp;/g, "&");
}

// Scripts e estilos são a maior parte da página e o bot não usa nada deles.
function enxugar(html) {
  return html.replace(/<script(?![^>]*listScrollState)[^>]*>[\s\S]*?<\/script>/gi, "")
    .replace(/<style[^>]*>[\s\S]*?<\/style>/gi, "")
    .replace(/<svg[\s\S]*?<\/svg>/gi, "")
    .replace(/<!--[\s\S]*?-->/g, "");
}

async function baixar(url) {
  // Sem cookies: a cópia deve ser a vitrine pública, igual à que o bot leria.
  const resposta = await fetch(url, { credentials: "omit", cache: "no-store" });
  if (!resposta.ok) throw new Error(`A Amazon respondeu ${resposta.status}`);
  return resposta.text();
}

async function lerLista(listaId, vitrine) {
  const primeira = await baixar(`https://www.amazon.com.br/shop/${vitrine}/list/${listaId}`);
  const paginas = [primeira];
  const achado = primeira.match(ESTADO_ROLAGEM);
  let estado = {};
  try { estado = achado ? JSON.parse(achado[1]) : {}; } catch { estado = {}; }
  let token = estado.pageToken, continuar = estado.shouldListLoadMoreFlag;
  while (token && continuar && paginas.length < MAX_PAGINAS) {
    await new Promise((r) => setTimeout(r, 1500));
    let pagina;
    const endereco = `https://www.amazon.com.br/shop/${vitrine}/api/listItems?`
      + new URLSearchParams({ listId: listaId, pageToken: token });
    // A Amazon às vezes responde 503 no meio da lista: espera e tenta de novo
    // (5 s, depois 12 s) antes de desistir e ficar com as páginas que vieram.
    for (const espera of [0, 5000, 12000]) {
      if (espera) await new Promise((r) => setTimeout(r, espera));
      try {
        pagina = await baixar(endereco);
        break;
      } catch { /* tenta de novo */ }
    }
    if (!pagina) break; // fica com as páginas que já vieram
    paginas.push(pagina);
    const proximo = pagina.match(TOKEN_PAGINA);
    token = proximo ? desescapar(proximo[1]) : null;
    const mais = pagina.match(MAIS_PAGINAS);
    continuar = Boolean(mais && mais[1].toLowerCase() === "true");
  }
  return paginas.map(enxugar);
}

async function enviarLista() {
  const { tokenSite } = await chrome.storage.local.get("tokenSite");
  const opcoes = { ...PADRAO, ...(await chrome.storage.sync.get(["listaId", "vitrine"])) };
  let resultado;
  try {
    if (!tokenSite) throw new Error("Falta salvar o token do site.");
    if (!opcoes.vitrine) throw new Error("Falta preencher a Vitrine nas opções e clicar em Salvar.");
    const paginas = await lerLista(opcoes.listaId, opcoes.vitrine);
    const produtos = paginas.reduce((n, p) => n + (p.match(/single-product-item-link/g) || []).length, 0);
    if (!produtos) throw new Error("A página da lista veio sem produtos.");
    const resposta = await fetch(SITE, {
      method: "POST",
      headers: { Authorization: `Bearer ${tokenSite}`, "Content-Type": "application/json" },
      body: JSON.stringify({ list_id: opcoes.listaId, pages: paginas }),
    });
    if (resposta.status === 401) throw new Error("O site recusou o token. Confira nas opções.");
    if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
    resultado = { ok: true, produtos, paginas: paginas.length };
  } catch (erro) {
    resultado = { ok: false, erro: String(erro?.message || erro) };
  }
  await chrome.storage.local.set({ ultimoEnvio: { ...resultado, em: Date.now() } });
  return resultado;
}

// Busca automática: a cada 60 min (se ligada no ícone) abre a página Ofertas
// do Dia numa aba em segundo plano, lê os produtos, fecha a aba e envia ao
// site os que passam nos filtros. A lista de curadoria continua à parte.
const SITE_OFERTAS = "https://canaltabarato.com.br/api/amazon-deals";
const ALARME_BUSCA = "buscar-ofertas";
const BUSCA_MINUTOS = 60;
const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

function esperarCarregar(abaId, limite = 45000) {
  return new Promise((pronto, falhou) => {
    const fim = setTimeout(() => {
      chrome.tabs.onUpdated.removeListener(ouvir);
      falhou(new Error("A página de ofertas não carregou."));
    }, limite);
    function ouvir(id, info) {
      if (id !== abaId || info.status !== "complete") return;
      clearTimeout(fim);
      chrome.tabs.onUpdated.removeListener(ouvir);
      pronto();
    }
    chrome.tabs.onUpdated.addListener(ouvir);
  });
}

async function lerNaAba(abaId) {
  for (let tentativa = 0; tentativa < 4; tentativa++) {
    try {
      const itens = await chrome.tabs.sendMessage(abaId, { tipo: "ler-ofertas" });
      if (Array.isArray(itens)) return itens;
    } catch { /* a página ainda não terminou de montar */ }
    await pausa(2500);
  }
  throw new Error("Não consegui ler a página de ofertas.");
}

async function buscarOfertas(forcar = false) {
  const opcoes = { buscaAuto: false, descontoAuto: 30, maxAuto: 20,
    ...(await chrome.storage.sync.get(["buscaAuto", "descontoAuto", "maxAuto"])) };
  if (!opcoes.buscaAuto && !forcar) return null;
  const { tokenSite } = await chrome.storage.local.get("tokenSite");
  let resultado;
  let aba;
  try {
    if (!tokenSite) throw new Error("Falta salvar o token do site.");
    const { rodizioOfertas = 0 } = await chrome.storage.local.get("rodizioOfertas");
    await chrome.storage.local.set({ rodizioOfertas: rodizioOfertas + 1 });
    aba = await chrome.tabs.create({ url: paginaDaVez(rodizioOfertas), active: false });
    await esperarCarregar(aba.id);
    await pausa(4000);
    const lidas = await lerNaAba(aba.id);
    if (!lidas.length) throw new Error("A página de ofertas veio sem produtos.");
    const ofertas = escolherOfertas(lidas, {
      descontoMin: Number(opcoes.descontoAuto) || 30,
      // Os cartões da Ofertas do Dia não mostram "compras no mês": esse filtro
      // descartaria tudo, então a busca usa só o desconto.
      vendasMin: 0,
      max: Number(opcoes.maxAuto) || 20,
    });
    const resposta = await fetch(SITE_OFERTAS, {
      method: "POST",
      headers: { Authorization: `Bearer ${tokenSite}`, "Content-Type": "application/json" },
      body: JSON.stringify({ deals: ofertas }),
    });
    if (resposta.status === 401) throw new Error("O site recusou o token. Confira nas opções.");
    if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
    resultado = { ok: true, lidas: lidas.length, enviadas: ofertas.length };
  } catch (erro) {
    resultado = { ok: false, erro: String(erro?.message || erro) };
  } finally {
    if (aba?.id) chrome.tabs.remove(aba.id).catch(() => {});
  }
  await chrome.storage.local.set({ ultimaBusca: { ...resultado, em: Date.now() } });
  return resultado;
}

// Ícone com "OFF" enquanto a busca automática estiver desligada.
async function mostrarEstadoDaBusca() {
  const { buscaAuto } = await chrome.storage.sync.get("buscaAuto");
  await chrome.action.setBadgeText({ text: buscaAuto ? "" : "OFF" });
  await chrome.action.setBadgeBackgroundColor({ color: "#c62828" });
}
chrome.storage.onChanged.addListener((mudancas, area) => {
  if (area === "sync" && "buscaAuto" in mudancas) mostrarEstadoDaBusca();
});

function agendar() {
  mostrarEstadoDaBusca();
  chrome.alarms.create(ALARME, { delayInMinutes: 1, periodInMinutes: INTERVALO_MINUTOS });
  chrome.alarms.create(ALARME_BUSCA, { delayInMinutes: 3, periodInMinutes: BUSCA_MINUTOS });
}

chrome.runtime.onInstalled.addListener(agendar);
chrome.runtime.onStartup.addListener(agendar);
chrome.alarms.onAlarm.addListener((alarme) => {
  if (alarme.name === ALARME) enviarLista();
  if (alarme.name === ALARME_BUSCA) buscarOfertas();
});
// Botões "Enviar agora" e "Buscar agora" das opções.
chrome.runtime.onMessage.addListener((mensagem, _remetente, responder) => {
  if (mensagem?.tipo === "enviar-lista") {
    enviarLista().then(responder);
    return true;
  }
  if (mensagem?.tipo === "buscar-ofertas") {
    buscarOfertas(true).then(responder);
    return true;
  }
  return false;
});
