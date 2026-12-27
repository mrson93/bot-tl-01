// Janela do ícone: resumo de todas as rotinas no topo e as opções de cada loja.
import { esteComputador, minhaVez, textoDaVez } from "./vez.js";

const $ = (id) => document.getElementById(id);
const CAMPANHA_ATE = Date.parse("2026-12-31T03:00:00Z");

// Uma linha por rotina: [nome do alarme/mensagem, título, chave do último resultado, resumo do ok].
export const ROTINAS = [
  ["enviar-mais-vendidos", "ML · mais vendidos e ofertas", "ultimoEnvio", (r) => `${r.produtos} produtos`],
  ["enviar-cupons", "ML · cupons", "ultimoEnvioCupons", (r) => `${r.cupons} cupons`],
  ["enviar-campanha", "ML · cupons com hora marcada", "ultimoEnvioCampanha", (r) => `${r.cupons} cupons`, CAMPANHA_ATE],
  ["enviar-monitor", "ML · monitor de preços", "ultimoEnvioMonitor", (r) => `${r.produtos} produto(s)`],
  ["enviar-lista", "Amazon · lista de ofertas", "ultimoEnvioAmazon", (r) => `${r.produtos} produtos em ${r.paginas} página(s)`],
  ["buscar-ofertas", "Amazon · busca automática", "ultimaBusca", (r) => `${r.lidas} lidas, ${r.enviadas} enviadas${Number.isInteger(r.novas) ? `, ${r.novas} novas` : ""}`],
  ["encher-reserva", "Amazon · encher reserva (antes de fechar o Mac)", "ultimaReserva", (r) => `${r.paginas} de ${r.total} páginas, ${r.enviadas} ofertas`],
  ["conferir-precos", "Preço ao vivo · próximas ofertas", "ultimaConferencia", (r) => `${r.lidos} de ${r.pedidos} confirmado(s)`],
  ["reler-antigas", "Preços antigos · releitura lenta", "ultimaReleitura", (r) => (r.pedidos ? `${r.lidos} de ${r.pedidos} lido(s)` : "nada para reler agora")],
  ["produto-do-painel", "Painel · produto pedido", "ultimoProdutoDoPainel", (r) => (r.pedidos ? `${r.lidos} de ${r.pedidos} lido(s)` : "nenhum pedido agora")],
  [null, "Amazon · limpeza da lista", "ultimaLimpeza", (r) => `${r.removidos} removido(s) de ${r.lidos}`],
];

const hora = (em) => new Date(em).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

export function textoEstado(ultimo, resumo) {
  if (!ultimo) return "ainda não rodou";
  if (!ultimo.ok) return `✗ ${hora(ultimo.em)}: ${ultimo.erro}`;
  return `✓ ${hora(ultimo.em)} · ${resumo(ultimo)}`;
}

async function montarResumo() {
  const lista = $("resumo");
  const chaves = ROTINAS.map(([, , chave]) => chave);
  const valores = await chrome.storage.local.get(chaves);
  lista.replaceChildren();
  for (const [tipo, titulo, chave, resumo, ate] of ROTINAS) {
    if (ate && Date.now() >= ate) continue;
    const ultimo = valores[chave];
    const linha = document.createElement("li");
    if (ultimo && !ultimo.ok) linha.className = "falhou";
    const texto = document.createElement("span");
    texto.className = "texto";
    const nome = document.createElement("span");
    nome.className = "nome";
    nome.textContent = titulo;
    const estado = document.createElement("span");
    estado.className = "estado";
    estado.textContent = textoEstado(ultimo, resumo);
    texto.append(nome, estado);
    linha.append(texto);
    if (tipo) {
      const botao = document.createElement("button");
      botao.textContent = "Agora";
      botao.addEventListener("click", async () => {
        botao.disabled = true;
        estado.textContent = tipo === "encher-reserva" ? "lendo as páginas… (uns 3 min, deixe o Mac aberto)" : "rodando…";
        await chrome.runtime.sendMessage({ tipo });
        await montarResumo();
      });
      linha.append(botao);
    }
    lista.append(linha);
  }
}
chrome.storage.onChanged.addListener((mudancas, area) => {
  if (area === "local" && ROTINAS.some(([, , chave]) => chave in mudancas)) montarResumo();
});
montarResumo();

// --- Este computador --------------------------------------------------------
async function mostrarVez() {
  const { vez } = await chrome.storage.local.get("vez");
  $("vez-estado").textContent = textoDaVez(vez);
  $("vez-assumir").hidden = !vez || vez.leitor;
}
esteComputador().then(({ nome }) => { $("computador").value = nome; });
minhaVez().then(mostrarVez, mostrarVez);
$("salvar-computador").addEventListener("click", async () => {
  await chrome.storage.local.set({ computadorNome: $("computador").value.trim().slice(0, 30), vez: null });
  await minhaVez();
  await mostrarVez();
});
$("vez-assumir").addEventListener("click", async () => {
  $("vez-estado").textContent = "Passando a leitura para este computador…";
  await minhaVez({ assumir: true });
  await mostrarVez();
});
chrome.storage.onChanged.addListener((mudancas, area) => { if (area === "local" && "vez" in mudancas) mostrarVez(); });

// --- Token ------------------------------------------------------------------
chrome.storage.local.get("tokenSite").then(({ tokenSite }) => {
  if (tokenSite) $("token").placeholder = "token salvo (cole outro para trocar)";
});
$("salvar-token").addEventListener("click", async () => {
  const valor = $("token").value.trim();
  if (valor.length < 20) { $("token-estado").textContent = "Token curto demais."; return; }
  await chrome.storage.local.set({ tokenSite: valor });
  $("token").value = "";
  $("token").placeholder = "token salvo (cole outro para trocar)";
  $("token-estado").textContent = "Salvo. Conferindo com o site…";
  // Confere o token direto com o site, sem depender de ler uma loja.
  const r = await chrome.runtime.sendMessage({ tipo: "conferir-token" });
  $("token-estado").textContent = r?.ok ? "✓ Token aceito pelo site." : `✗ ${r?.erro || "sem resposta"}`;
});

// --- Mercado Livre ------------------------------------------------------------
chrome.storage.sync.get("categorias").then(({ categorias }) => {
  $("categorias").value = Array.isArray(categorias) ? categorias.join(", ") : "";
});
$("salvar-categorias").addEventListener("click", async () => {
  const lista = $("categorias").value.toUpperCase().split(/[\s,;]+/).filter(Boolean);
  if (lista.some((codigo) => !/^MLB\d{3,9}$/.test(codigo))) {
    $("categorias-estado").textContent = "Código de categoria inválido.";
    return;
  }
  await chrome.storage.sync.set({ categorias: lista });
  await chrome.storage.local.set({ rodizio: 0 });
  $("categorias-estado").textContent = lista.length ? "Categorias salvas." : "Usando as categorias do bot.";
});

// --- Amazon: lista e vitrine ----------------------------------------------------
const tags = [...document.querySelectorAll(".tag")];
chrome.storage.sync.get(["listaId", "listaNome", "vitrine", "filtroTags", "descontoMin", "soOfertas", "vendasMin", "ordenarVendas"]).then((v) => {
  $("lista").value = v.listaId || "2ZUSMM2BR8LVZ";
  $("nome").value = v.listaNome || "Ofertas";
  $("vitrine").value = v.vitrine || "";
  const marcadas = v.filtroTags || (v.soOfertas ? ["oferta"] : []);
  for (const caixa of tags) caixa.checked = marcadas.includes(caixa.value);
  $("desconto-min").value = v.descontoMin || "";
  $("vendas-min").value = String(v.vendasMin || 0);
  $("ordenar-vendas").checked = Boolean(v.ordenarVendas);
});
$("salvar").addEventListener("click", async () => {
  const lista = $("lista").value.trim().toUpperCase();
  if (!/^[A-Z0-9]{8,20}$/.test(lista)) { $("estado").textContent = "Código inválido."; return; }
  const loja = $("vitrine").value.trim();
  if (!/^[\w-]{1,64}$/.test(loja)) { $("estado").textContent = "Vitrine inválida."; return; }
  await chrome.storage.sync.set({ listaId: lista, listaNome: $("nome").value.trim() || "Ofertas", vitrine: loja });
  $("estado").textContent = "Salvo.";
});

function salvarFiltro() {
  chrome.storage.sync.set({
    filtroTags: tags.filter((caixa) => caixa.checked).map((caixa) => caixa.value),
    descontoMin: Math.min(95, Math.max(0, Number($("desconto-min").value) || 0)),
    vendasMin: Number($("vendas-min").value) || 0,
    ordenarVendas: $("ordenar-vendas").checked,
  });
}
for (const caixa of tags) caixa.addEventListener("change", salvarFiltro);
$("desconto-min").addEventListener("input", salvarFiltro);
$("vendas-min").addEventListener("change", salvarFiltro);
$("ordenar-vendas").addEventListener("change", salvarFiltro);

// --- Amazon: limpeza --------------------------------------------------------------
chrome.storage.sync.get(["limpezaAtiva", "limpezaDias", "limpezaDescontoMin"]).then((v) => {
  $("limpeza-ativa").checked = v.limpezaAtiva !== false;
  $("limpeza-dias").value = v.limpezaDias || "";
  $("limpeza-desconto").value = v.limpezaDescontoMin ?? "";
});
function salvarLimpeza() {
  chrome.storage.sync.set({
    limpezaAtiva: $("limpeza-ativa").checked,
    limpezaDias: Math.min(30, Math.max(1, Number($("limpeza-dias").value) || 3)),
    limpezaDescontoMin: Math.min(90, Math.max(0, Number($("limpeza-desconto").value) || 20)),
  });
}
$("limpeza-ativa").addEventListener("change", salvarLimpeza);
$("limpeza-dias").addEventListener("input", salvarLimpeza);
$("limpeza-desconto").addEventListener("input", salvarLimpeza);
$("limpar-agora").addEventListener("click", async () => {
  await chrome.storage.local.set({ ultimaLimpeza: null, limpezaTrava: 0 });
  $("limpar-agora").textContent = "Agendada: abra uma página da Amazon";
});

// --- Amazon: busca automática -------------------------------------------------------
chrome.storage.sync.get(["buscaAuto", "descontoAuto", "maxAuto"]).then((v) => {
  $("busca-auto").checked = Boolean(v.buscaAuto);
  $("desconto-auto").value = v.descontoAuto || 20;
  $("max-auto").value = v.maxAuto || 40;
  mostrarEstadoBusca(Boolean(v.buscaAuto));
});
function salvarBusca() {
  chrome.storage.sync.set({
    buscaAuto: $("busca-auto").checked,
    descontoAuto: Math.min(90, Math.max(5, Number($("desconto-auto").value) || 20)),
    maxAuto: Math.min(60, Math.max(1, Number($("max-auto").value) || 40)),
  });
}
$("busca-auto").addEventListener("change", salvarBusca);
$("desconto-auto").addEventListener("change", salvarBusca);
$("max-auto").addEventListener("change", salvarBusca);
function mostrarEstadoBusca(ligada) {
  $("estado-busca").textContent = ligada ? "🟢 Busca automática: LIGADA" : "🔴 Busca automática: DESLIGADA (marque abaixo)";
  $("estado-busca").style.background = ligada ? "#e6f4ea" : "#fde8e8";
}
chrome.storage.onChanged.addListener((m, area) => {
  if (area === "sync" && "buscaAuto" in m) mostrarEstadoBusca(Boolean(m.buscaAuto.newValue));
});
