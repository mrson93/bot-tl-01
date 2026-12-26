// Mercado Livre: lê as páginas neste navegador (logado, sem a verificação
// anti-robô que o ML mostra ao servidor do bot) e guarda cópias no site.
// - mais vendidos + página Ofertas, a cada 25 min;
// - cupons públicos, a cada 30 min;
// - cupons com hora marcada da campanha (até CAMPANHA_ATE);
// - produtos de catálogo do monitor de preços, de hora em hora.
import { lerPagina, pediuVerificacao } from "./leitura.js";
import { lerCupons } from "./cupons.js";
import { PAGINA_CAMPANHA, horaDeLer, lerCampanha } from "./campanha.js";
import { lerProduto, paginaDoProduto } from "./monitor.js";
import {
  SITE, TRAVA_MS, abrirGuia, comLimite, comTrava, deveEnviarAtrasado as atrasado, enviarAoSite,
  esperar, esperarCarregar, fecharGuia, reaproveitarGuia, registrar, tokenDoSite,
} from "../comum.js";

export { reportarStatus } from "../comum.js";

const ML = "https://www.mercadolivre.com.br/";
const BASE = `${ML}mais-vendidos/`;
// Página "Ofertas" (desconto de verdade): a 1ª página e mais uma, em rodízio
// próprio (com o das categorias, que anda de 4 em 4, caía sempre na página 2).
const OFERTAS = `${ML}ofertas`;
const PAGINAS_OFERTAS = 5;
export function paginasDeOfertas(rodizio) {
  return [OFERTAS, `${OFERTAS}?page=${2 + (Number(rodizio) || 0) % (PAGINAS_OFERTAS - 1)}`];
}
// Mesmas categorias que o bot usa (config.MERCADOLIVRE_CATEGORIAS).
// Informática e Games deram lugar a Saúde (suplementos) e Joias e Relógios.
export const CATEGORIAS_PADRAO = ["MLB1574", "MLB5726", "MLB1000", "MLB264586", "MLB1051", "MLB1246",
  "MLB1276", "MLB263532", "MLB3937", "MLB1132", "MLB1071", "MLB1430"];
export const CAMPANHA_ATE = Date.parse("2026-12-31T03:00:00Z");
const POR_RODADA = 4;
const PAUSA_MS = 4000;
const LIMITE_LEITURA_MS = 60000;

// Alarmes desta loja: nome → minutos (e atraso do primeiro).
export const ALARMES = {
  // 4 das 12 categorias por vez: todas em 75 min, dentro dos 90 min que o bot
  // aceita (de hora em hora, metade dos produtos vencia antes da releitura).
  "enviar-mais-vendidos": { periodo: 25, atraso: 1 },
  "enviar-cupons": { periodo: 30, atraso: 2 },
  "enviar-monitor": { periodo: 60, atraso: 5 },
  "enviar-campanha": { periodo: 1, atraso: 1, ate: CAMPANHA_ATE },
};

// --- Aba do Mercado Livre -------------------------------------------------
// Lido do service worker, o ML não recebe o login (cookie de terceiro) e
// devolve uma página vazia. A leitura roda dentro de uma aba do ML: uma sua,
// carregada e acordada, ou uma aberta em segundo plano. Rotinas que rodam ao
// mesmo tempo dividem a mesma aba de segundo plano, fechada quando a última
// termina (antes cada rotina abria e fechava a sua).
let compartilhada = null;   // { aba: Promise<{id,temporaria}>, usos }

async function abrirAba(evitar = null) {
  const abas = await chrome.tabs.query({ url: `${ML}*` });
  const pronta = abas.find((aba) => aba.id !== evitar && aba.status === "complete" && !aba.discarded && !aba.frozen);
  if (pronta?.id) return { id: pronta.id, temporaria: !pronta.active && await reaproveitarGuia(pronta.id) };
  const nova = await abrirGuia(ML);
  await esperarCarregar(nova.id);
  return { id: nova.id, temporaria: true };
}

export async function comAbaDoMl(rodar) {
  if (!compartilhada) compartilhada = { aba: abrirAba(), usos: 0 };
  const atual = compartilhada;
  atual.usos += 1;
  try {
    return await rodar(await atual.aba);
  } finally {
    atual.usos -= 1;
    if (!atual.usos) {
      if (compartilhada === atual) compartilhada = null;
      const aba = await atual.aba.catch(() => null);
      if (aba?.temporaria) await fecharGuia(aba.id);
    }
  }
}

async function lerNaAbaDoMl(abaId, endereco) {
  const [{ result } = {}] = await chrome.scripting.executeScript({
    target: { tabId: abaId },
    func: async (url) => {
      // O erro volta como texto: sem isso, uma falha de rede chegava aqui só
      // como "sem resultado" e não dava para saber o motivo.
      try {
        const r = await fetch(url, { credentials: "include", cache: "no-store" });
        return { html: await r.text(), url: r.url, status: r.status };
      } catch (erro) {
        return { erro: String(erro?.message || erro) };
      }
    },
    args: [endereco],
  });
  if (!result) throw new Error("Não consegui ler a página na aba do Mercado Livre.");
  if (result.erro) throw new Error(`Falha de rede ao ler o Mercado Livre (${result.erro.slice(0, 80)}).`);
  return result;
}

// Rede que oscila (Mac acordando, Wi-Fi trocando): uma nova tentativa na
// mesma aba depois de alguns segundos, em vez de esperar a próxima hora.
export const ESPERA_REDE_MS = 5000;
const FALHA_DE_REDE = /Falha de rede|Failed to fetch|NetworkError|Não consegui ler a página/i;

export async function baixarNaAba(aba, endereco) {
  try {
    return await comLimite(lerNaAbaDoMl(aba.id, endereco), LIMITE_LEITURA_MS);
  } catch (erro) {
    if (FALHA_DE_REDE.test(String(erro?.message || erro))) {
      await esperar(ESPERA_REDE_MS);
      return comLimite(lerNaAbaDoMl(aba.id, endereco), LIMITE_LEITURA_MS);
    }
    if (!/No tab with id|tab was closed|Frame with ID|No frame|tempo_esgotado|discarded/i.test(String(erro?.message || erro))) throw erro;
    if (aba.temporaria) await fecharGuia(aba.id);
    const nova = await abrirGuia(ML);
    await esperarCarregar(nova.id);
    Object.assign(aba, { id: nova.id, temporaria: true });
    return comLimite(lerNaAbaDoMl(aba.id, endereco), LIMITE_LEITURA_MS);
  }
}

export async function baixarConferido(aba, endereco) {
  const pagina = await baixarNaAba(aba, endereco);
  if (pediuVerificacao(pagina.html, pagina.url)) {
    throw new Error("O Mercado Livre pediu verificação. Abra mercadolivre.com.br e entre na conta.");
  }
  return pagina;
}

async function lerCategoria(aba, categoria, endereco = BASE + categoria) {
  const pagina = await baixarConferido(aba, endereco);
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

// O ML pediu verificação: espera 2 h antes de ler sozinho de novo (o botão lê
// na hora, depois que você fizer a verificação).
export const PAUSA_VERIFICACAO_MS = 2 * 3600 * 1000;
export async function mlEmPausa(agora = Date.now()) {
  const { mlPausaAte = 0 } = await chrome.storage.local.get("mlPausaAte");
  return agora < mlPausaAte;
}
export async function pausarMl(erro, agora = Date.now()) {
  if (/pediu verifica/i.test(String(erro?.message || erro))) {
    await chrome.storage.local.set({ mlPausaAte: agora + PAUSA_VERIFICACAO_MS });
  }
}

const erroDe = (erro) => ({ ok: false, erro: String(erro?.message || erro) });

// --- Mais vendidos + Ofertas ---------------------------------------------
// Em 25/11/2026 a extensão ficou 7 h sem enviar (alarme perdido): uma página
// do ML aberta, ou a extensão acordando, dispara o envio atrasado.
export const ATRASO_MINUTOS = 35;
export function deveEnviarAtrasado(ultimoSucessoEm, agora, enviandoDesde) {
  return atrasado(ultimoSucessoEm, agora, enviandoDesde, ATRASO_MINUTOS);
}

export async function enviarSeAtrasado() {
  const { ultimoSucessoEm, enviandoDesde } = await chrome.storage.local.get(["ultimoSucessoEm", "enviandoDesde"]);
  if (deveEnviarAtrasado(ultimoSucessoEm, Date.now(), enviandoDesde)) await enviarMaisVendidos();
}

export async function enviarMaisVendidos(botao = false) {
  if (!botao && await mlEmPausa()) return null;
  return comTrava("enviandoDesde", lerMaisVendidos);
}

async function lerMaisVendidos() {
  const { rodizio = 0, rodizioOfertasMl = 0 } = await chrome.storage.local.get(["rodizio", "rodizioOfertasMl"]);
  const { categorias } = await chrome.storage.sync.get("categorias");
  const lista = Array.isArray(categorias) && categorias.length ? categorias : CATEGORIAS_PADRAO;
  const escolhidas = categoriasDaRodada(lista, rodizio);
  let resultado;
  try {
    const token = await tokenDoSite();
    const produtos = await comAbaDoMl(async (aba) => {
      const lidos = [];
      for (const [i, categoria] of escolhidas.entries()) {
        if (i) await esperar(PAUSA_MS);
        lidos.push(...await lerCategoria(aba, categoria));
      }
      // Ofertas do dia: se falhar, segue com os mais vendidos.
      for (const endereco of paginasDeOfertas(rodizioOfertasMl)) {
        await esperar(PAUSA_MS);
        try { lidos.push(...await lerCategoria(aba, "ofertas", endereco)); } catch { /* fora do ar */ }
      }
      return lidos;
    });
    if (!produtos.length) throw new Error("As páginas de mais vendidos vieram sem produtos.");
    await enviarAoSite("/api/ml-list", { categories: escolhidas, items: produtos }, token);
    await chrome.storage.local.set({
      rodizio: (rodizio + escolhidas.length) % lista.length, rodizioOfertasMl: rodizioOfertasMl + 1, mlPausaAte: 0,
    });
    resultado = { ok: true, produtos: produtos.length, categorias: escolhidas };
  } catch (erro) {
    await pausarMl(erro);
    resultado = erroDe(erro);
  }
  return registrar("ultimoEnvio", "lista", resultado, resultado.ok ? { ultimoSucessoEm: Date.now() } : {});
}

// --- Cupons públicos ------------------------------------------------------
export function enviarCupons() {
  return comTrava("cuponsDesde", async () => {
    let resultado;
    try {
      const token = await tokenDoSite();
      const pagina = await comAbaDoMl((aba) => baixarConferido(aba, `${ML}cupons`));
      const cupons = lerCupons(pagina.html);
      if (!cupons.length) throw new Error("A página de cupons veio sem cupons.");
      await enviarAoSite("/api/ml-coupons", { coupons: cupons }, token);
      resultado = { ok: true, cupons: cupons.length };
    } catch (erro) {
      resultado = erroDe(erro);
    }
    return registrar("ultimoEnvioCupons", "cupons", resultado);
  });
}

// --- Cupons com hora marcada da campanha ----------------------------------
// O alarme bate a cada minuto, mas só lê a cada 15 min ou perto de um resgate.
let lendoCampanha = false;

export async function enviarCampanha(forcar = false) {
  if (Date.now() >= CAMPANHA_ATE) {
    await chrome.alarms.clear("enviar-campanha");
    return { ok: false, erro: "Campanha encerrada." };
  }
  const { campanhaEventos = [], campanhaLidaEm = 0 } = await chrome.storage.local.get(["campanhaEventos", "campanhaLidaEm"]);
  const agora = Math.floor(Date.now() / 1000);
  if (lendoCampanha || (!forcar && !horaDeLer(campanhaEventos, campanhaLidaEm, agora))) return null;
  lendoCampanha = true;
  let resultado;
  try {
    await chrome.storage.local.set({ campanhaLidaEm: agora });
    const token = await tokenDoSite();
    const pagina = await comAbaDoMl((aba) => baixarConferido(aba, PAGINA_CAMPANHA));
    const cupons = lerCampanha(pagina.html);
    if (!cupons.length) throw new Error("A página da campanha veio sem cupons.");
    await enviarAoSite("/api/ml-campanha", { coupons: cupons }, token);
    const eventos = cupons.flatMap((c) => [c.rescue_at, c.starts_at]).filter((t) => t > agora - 3600);
    await chrome.storage.local.set({ campanhaEventos: [...new Set(eventos)].slice(0, 60) });
    resultado = { ok: true, cupons: cupons.length };
  } catch (erro) {
    resultado = erroDe(erro);
  } finally {
    lendoCampanha = false;
  }
  return registrar("ultimoEnvioCampanha", "campanha", resultado);
}

// --- Produtos do monitor de preços ----------------------------------------
export function enviarMonitor() {
  return comTrava("monitorDesde", async () => {
    let resultado;
    try {
      const token = await tokenDoSite();
      const lista = await fetch(`${SITE}/api/ml-monitor`, { headers: { Authorization: `Bearer ${token}` } });
      if (!lista.ok) throw new Error(`O site respondeu ${lista.status}`);
      const { produtos = [] } = await lista.json();
      if (!produtos.length) {
        // Nada para ler não é leitura: não avisa o site.
        await chrome.storage.local.set({ ultimoEnvioMonitor: { ok: true, produtos: 0, em: Date.now() } });
        return { ok: true, produtos: 0 };
      }
      const leituras = await comAbaDoMl(async (aba) => {
        const lidas = [];
        for (const [i, id] of produtos.entries()) {
          if (i) await esperar(PAUSA_MS);
          const pagina = await baixarConferido(aba, paginaDoProduto(id));
          if (pagina.status === 404) { lidas.push({ id_produto: id, preco: null, disponivel: false }); continue; }
          const lido = lerProduto(pagina.html, id);
          if (lido) lidas.push({ id_produto: id, ...lido });
        }
        return lidas;
      });
      if (!leituras.length) throw new Error("As páginas dos produtos vieram sem preço.");
      await enviarAoSite("/api/ml-monitor", { leituras }, token);
      resultado = { ok: true, produtos: leituras.length };
    } catch (erro) {
      resultado = erroDe(erro);
    }
    return registrar("ultimoEnvioMonitor", "monitor", resultado);
  });
}

export const ROTINAS = {
  "enviar-mais-vendidos": (botao) => enviarMaisVendidos(botao),
  "enviar-cupons": () => enviarCupons(),
  "enviar-monitor": () => enviarMonitor(),
  "enviar-campanha": (botao) => enviarCampanha(botao),
};

export const eDoMercadoLivre = (url) => String(url || "").startsWith(ML);
export { TRAVA_MS };
