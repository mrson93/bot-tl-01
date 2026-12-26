// Amazon: a lista de ideias (curadoria) e a busca automática das Ofertas do
// Dia, lidas deste navegador (IP de casa, que a Amazon não recusa como faz
// com o GitHub). O checkbox "Adicionar às Ofertas" e a limpeza da lista
// rodam nas próprias páginas da Amazon (listagem.js e limpeza.js).
import {
  PADRAO_BUSCA, PAGINAS_OFERTAS, VENDAS_MIN_BUSCA, contarNovas, ehBusca, escolherOfertas, migrarOpcoesBusca,
  nomeDaPagina, paginaDaVez, paginasCom, palavrasDoDia,
} from "./escolha.js";
import {
  abrirGuia, comLimite, comTrava, deveEnviarAtrasado, enviarAoSite, esperar, esperarCarregar,
  fecharGuia, registrar, tokenDoSite,
} from "../comum.js";

// A vitrine (nome da loja de afiliado na Amazon) vem só da janela da extensão.
export const PADRAO = { listaId: "2ZUSMM2BR8LVZ", vitrine: "" };
const AMAZON = "https://www.amazon.com.br/";
// A lista aceita até 400 produtos: lê ela inteira (cerca de 13 por página).
const MAX_PAGINAS = 30;
const ESTADO_ROLAGEM = /data-a-state="\{&quot;key&quot;:&quot;listScrollState&quot;\}">(\{.*?\})<\/script>/s;
const TOKEN_PAGINA = /name="pageToken" value="([^"]+)"/;
const MAIS_PAGINAS = /name="shouldListLoadMoreFlag" value="(\w+)"/;

export const ALARMES = {
  "enviar-lista": { periodo: 30, atraso: 1 },
  "buscar-ofertas": { periodo: 20, atraso: 3 },
};
// O bot aceita a cópia da lista até 90 min: passou de 40 sem envio, manda já.
export const LISTA_ATRASO_MINUTOS = 40;

function desescapar(texto) {
  return texto.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">").replace(/&amp;/g, "&");
}

// Scripts e estilos são a maior parte da página e o bot não usa nada deles.
export function enxugar(html) {
  return html.replace(/<script(?![^>]*listScrollState)[^>]*>[\s\S]*?<\/script>/gi, "")
    .replace(/<style[^>]*>[\s\S]*?<\/style>/gi, "")
    .replace(/<svg[\s\S]*?<\/svg>/gi, "")
    .replace(/<!--[\s\S]*?-->/g, "");
}

// Sem tempo-limite, uma página que nunca respondia deixava a rotina parada até
// o navegador encerrá-la, sem erro registrado (14/12/2026: 2 h sem lista).
export const LIMITE_PAGINA_MS = 25000;
export const LIMITE_LISTA_MS = 4 * 60 * 1000;

export async function baixar(url, fetchImpl = fetch, limite = LIMITE_PAGINA_MS) {
  const controle = new AbortController();
  const relogio = setTimeout(() => controle.abort(), limite);
  try {
    // Sem cookies: a cópia deve ser a vitrine pública, igual à que o bot leria.
    const resposta = await fetchImpl(url, { credentials: "omit", cache: "no-store", signal: controle.signal });
    if (!resposta.ok) throw new Error(`A Amazon respondeu ${resposta.status}`);
    return await resposta.text();
  } catch (erro) {
    if (controle.signal.aborted) throw new Error(`A Amazon não respondeu em ${Math.round(limite / 1000)} s.`);
    throw erro;
  } finally {
    clearTimeout(relogio);
  }
}

async function lerLista(listaId, vitrine) {
  const primeira = await baixar(`${AMAZON}shop/${vitrine}/list/${listaId}`);
  const paginas = [primeira];
  const achado = primeira.match(ESTADO_ROLAGEM);
  let estado = {};
  try { estado = achado ? JSON.parse(achado[1]) : {}; } catch { estado = {}; }
  let token = estado.pageToken, continuar = estado.shouldListLoadMoreFlag;
  while (token && continuar && paginas.length < MAX_PAGINAS) {
    await esperar(1500);
    let pagina;
    const endereco = `${AMAZON}shop/${vitrine}/api/listItems?` + new URLSearchParams({ listId: listaId, pageToken: token });
    // A Amazon às vezes responde 503 no meio da lista: espera e tenta de novo
    // (5 s, depois 12 s) antes de ficar com as páginas que vieram.
    for (const espera of [0, 5000, 12000]) {
      if (espera) await esperar(espera);
      try { pagina = await baixar(endereco); break; } catch { /* tenta de novo */ }
    }
    if (!pagina) break;
    paginas.push(pagina);
    const proximo = pagina.match(TOKEN_PAGINA);
    token = proximo ? desescapar(proximo[1]) : null;
    const mais = pagina.match(MAIS_PAGINAS);
    continuar = Boolean(mais && mais[1].toLowerCase() === "true");
  }
  return paginas.map(enxugar);
}

// --- Lista de curadoria, a cada 30 min -------------------------------------
export function enviarLista() {
  return comTrava("listaAmazonDesde", async () => {
    const opcoes = { ...PADRAO, ...(await chrome.storage.sync.get(["listaId", "vitrine"])) };
    let resultado;
    try {
      const token = await tokenDoSite();
      if (!opcoes.vitrine) throw new Error("Falta preencher a Vitrine da Amazon e clicar em Salvar.");
      const paginas = await comLimite(lerLista(opcoes.listaId, opcoes.vitrine), LIMITE_LISTA_MS)
        .catch((erro) => { throw erro?.message === "tempo_esgotado" ? new Error("A lista da Amazon demorou mais de 4 min.") : erro; });
      const produtos = paginas.reduce((n, p) => n + (p.match(/single-product-item-link/g) || []).length, 0);
      if (!produtos) throw new Error("A página da lista veio sem produtos.");
      await enviarAoSite("/api/amazon-list", { list_id: opcoes.listaId, pages: paginas }, token);
      resultado = { ok: true, produtos, paginas: paginas.length };
    } catch (erro) {
      resultado = { ok: false, erro: String(erro?.message || erro) };
    }
    return registrar("ultimoEnvioAmazon", "amazon-lista", resultado,
      resultado.ok ? { listaAmazonOkEm: Date.now() } : {});
  });
}

export async function enviarListaSeAtrasada() {
  const { listaAmazonOkEm, listaAmazonDesde } = await chrome.storage.local.get(["listaAmazonOkEm", "listaAmazonDesde"]);
  const { vitrine } = await chrome.storage.sync.get("vitrine");
  if (vitrine && deveEnviarAtrasado(listaAmazonOkEm, Date.now(), listaAmazonDesde, LISTA_ATRASO_MINUTOS)) await enviarLista();
}

// --- Busca automática nas Ofertas do Dia, a cada 20 min (se ligada) --------
async function lerNaAba(abaId) {
  for (let tentativa = 0; tentativa < 4; tentativa++) {
    try {
      const itens = await chrome.tabs.sendMessage(abaId, { tipo: "ler-ofertas" });
      if (Array.isArray(itens)) return itens;
    } catch { /* a página ainda não terminou de montar */ }
    await esperar(2500);
  }
  throw new Error("Não consegui ler a página de ofertas.");
}

async function opcoesDaBusca() {
  const salvas = await chrome.storage.sync.get(["buscaAuto", "descontoAuto", "maxAuto"]);
  const migradas = migrarOpcoesBusca(salvas);
  if (Object.keys(migradas).length) await chrome.storage.sync.set(migradas);
  return { buscaAuto: false, ...PADRAO_BUSCA, ...salvas, ...migradas };
}

// As buscas de hoje ficam guardadas: a escolha muda uma vez por dia.
const diaDeHoje = (agora) => new Date(agora - 3 * 3600 * 1000).toISOString().slice(0, 10);
export async function buscasDeHoje(agora = Date.now()) {
  const { buscasDoDia, rendimentoBuscas = {} } = await chrome.storage.local.get(["buscasDoDia", "rendimentoBuscas"]);
  const dia = diaDeHoje(agora);
  if (buscasDoDia?.dia === dia) return buscasDoDia.palavras;
  const palavras = palavrasDoDia(rendimentoBuscas);
  await chrome.storage.local.set({ buscasDoDia: { dia, palavras } });
  return palavras;
}

// Quantos produtos novos a palavra trouxe no dia (a soma das voltas).
export async function anotarRendimento(url, asins, agora = Date.now()) {
  const { asinsVistos = {}, rendimentoBuscas = {} } = await chrome.storage.local.get(["asinsVistos", "rendimentoBuscas"]);
  const { novas, vistos } = contarNovas(asins, asinsVistos, agora);
  const dados = { asinsVistos: vistos };
  if (ehBusca(url)) {
    const palavra = new URL(url).searchParams.get("k"), dia = diaDeHoje(agora), antes = rendimentoBuscas[palavra];
    dados.rendimentoBuscas = { ...rendimentoBuscas, [palavra]: { dia, novas: novas + (antes?.dia === dia ? antes.novas : 0) } };
  }
  await chrome.storage.local.set(dados);
  return novas;
}

// Lê a próxima página do rodízio em uma guia de segundo plano e envia ao site.
async function lerProximaPagina(opcoes) {
  let aba;
  let pagina = "";
  try {
    const token = await tokenDoSite();
    const { rodizioOfertas = 0 } = await chrome.storage.local.get("rodizioOfertas");
    await chrome.storage.local.set({ rodizioOfertas: rodizioOfertas + 1 });
    const url = paginaDaVez(rodizioOfertas, paginasCom(await buscasDeHoje()));
    pagina = nomeDaPagina(url);
    aba = await abrirGuia(url);
    await esperarCarregar(aba.id, 45000, "A página de ofertas não carregou.");
    await esperar(4000);
    const lidas = await lerNaAba(aba.id);
    if (!lidas.length) throw new Error("A página de ofertas veio sem produtos.");
    const ofertas = escolherOfertas(lidas, {
      descontoMin: Number(opcoes.descontoAuto) || PADRAO_BUSCA.descontoAuto,
      // Os cartões das Ofertas do Dia não mostram "compras no mês" (o filtro
      // descartaria tudo); os da página de busca mostram.
      vendasMin: ehBusca(url) ? VENDAS_MIN_BUSCA : 0,
      max: Number(opcoes.maxAuto) || PADRAO_BUSCA.maxAuto,
    });
    // A página de origem e o total lido mostram, no site, quais páginas rendem.
    await enviarAoSite("/api/amazon-deals", {
      deals: ofertas.map((o) => ({ ...o, pagina })), leitura: { pagina, lidas: lidas.length },
    }, token);
    const novas = await anotarRendimento(url, ofertas.map((o) => o.asin));
    return { ok: true, pagina, lidas: lidas.length, enviadas: ofertas.length, novas };
  } catch (erro) {
    // O nome da página vai junto ("(página: moda)") para saber se é sempre a mesma.
    const motivo = String(erro?.message || erro);
    return { ok: false, pagina, erro: pagina ? `${motivo} (página: ${pagina})` : motivo };
  } finally {
    if (aba?.id) await fecharGuia(aba.id);
  }
}

export async function buscarOfertas(forcar = false) {
  const opcoes = await opcoesDaBusca();
  if (!opcoes.buscaAuto && !forcar) return null;
  return comTrava("buscaAmazonDesde", async () => (
    registrar("ultimaBusca", "amazon-busca", await lerProximaPagina(opcoes))));
}

// --- Encher a reserva (botão, antes de fechar o Mac) -----------------------
// Lê as páginas do rodízio em sequência, uma guia por vez. O Chrome encerra a
// extensão depois de 5 min na mesma tarefa: para antes, e um novo clique
// continua da página seguinte. Três falhas seguidas = a Amazon não está abrindo.
export const RESERVA_LIMITE_MS = 200 * 1000;
export const PAUSA_RESERVA_MS = 2000;

export async function encherReserva(ler = lerProximaPagina, pausa = PAUSA_RESERVA_MS, agora = Date.now) {
  const opcoes = await opcoesDaBusca();
  return comTrava("buscaAmazonDesde", async () => {
    const inicio = agora();
    const total = PAGINAS_OFERTAS.length;
    let paginas = 0, enviadas = 0, seguidas = 0, feitas = 0, erro = "";
    while (feitas < total && seguidas < 3 && agora() - inicio < RESERVA_LIMITE_MS) {
      if (feitas) await esperar(pausa);
      const r = await ler(opcoes);
      feitas += 1;
      if (r.ok) { paginas += 1; enviadas += r.enviadas; seguidas = 0; } else { seguidas += 1; erro = r.erro; }
      await chrome.storage.local.set({ andamentoReserva: { feitas, total } });
    }
    const resultado = paginas ? { ok: true, paginas, total, enviadas } : { ok: false, erro: erro || "Nenhuma página foi lida." };
    return registrar("ultimaReserva", "amazon-busca", resultado);
  });
}

// Ícone com "OFF" enquanto a busca automática estiver desligada.
export async function mostrarEstadoDaBusca() {
  const { buscaAuto } = await chrome.storage.sync.get("buscaAuto");
  await chrome.action.setBadgeText({ text: buscaAuto ? "" : "OFF" });
  await chrome.action.setBadgeBackgroundColor({ color: "#c62828" });
}

export const ROTINAS = {
  "enviar-lista": () => enviarLista(),
  "buscar-ofertas": (botao) => buscarOfertas(botao),
  "encher-reserva": () => encherReserva(),
};

export const eDaAmazon = (url) => String(url || "").startsWith(AMAZON);
