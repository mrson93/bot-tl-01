const token = document.getElementById("token");
const categorias = document.getElementById("categorias");
const envio = document.getElementById("envio");

function mostrarEnvio(ultimo) {
  if (!ultimo) {
    envio.textContent = "Nenhum envio ainda.";
    return;
  }
  const quando = new Date(ultimo.em).toLocaleString("pt-BR");
  envio.textContent = ultimo.ok
    ? `Último envio: ${quando} · ${ultimo.produtos} produtos (${(ultimo.categorias || []).join(", ")}).`
    : `Último envio falhou (${quando}): ${ultimo.erro}`;
}

async function enviarAgora() {
  envio.textContent = "Lendo os mais vendidos…";
  mostrarEnvio(await chrome.runtime.sendMessage({ tipo: "enviar-mais-vendidos" }).then(
    (resultado) => ({ ...resultado, em: Date.now() }),
  ));
  mostrarProximo();
}

const proximo = document.getElementById("proximo");
async function mostrarProximo() {
  const alarme = await chrome.alarms.get("enviar-mais-vendidos");
  proximo.textContent = alarme
    ? `Próximo envio automático: ${new Date(alarme.scheduledTime).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}.`
    : "Envio automático desligado: clique em Enviar agora para religar.";
}

const cuponsInfo = document.getElementById("cupons");
function mostrarCupons(ultimo) {
  if (!ultimo) { cuponsInfo.textContent = "Cupons: nenhum envio ainda (a cada 30 min)."; return; }
  const quando = new Date(ultimo.em).toLocaleString("pt-BR");
  cuponsInfo.textContent = ultimo.ok ? `Cupons: ${ultimo.cupons} enviados em ${quando}.` : `Cupons: falhou em ${quando}: ${ultimo.erro}`;
}
document.getElementById("enviar-cupons").addEventListener("click", async () => {
  cuponsInfo.textContent = "Lendo a página de cupons…";
  mostrarCupons({ ...(await chrome.runtime.sendMessage({ tipo: "enviar-cupons" })), em: Date.now() });
});

chrome.storage.local.get(["tokenSite", "ultimoEnvio", "ultimoEnvioCupons"]).then((valores) => {
  if (valores.tokenSite) token.placeholder = "token salvo (cole outro para trocar)";
  mostrarEnvio(valores.ultimoEnvio);
  mostrarProximo();
  mostrarCupons(valores.ultimoEnvioCupons);
});
chrome.storage.sync.get("categorias").then(({ categorias: lista }) => {
  categorias.value = Array.isArray(lista) ? lista.join(", ") : "";
});

document.getElementById("salvar-token").addEventListener("click", async () => {
  const valor = token.value.trim();
  if (valor.length < 20) {
    envio.textContent = "Token curto demais.";
    return;
  }
  await chrome.storage.local.set({ tokenSite: valor });
  token.value = "";
  token.placeholder = "token salvo (cole outro para trocar)";
  await enviarAgora(); // confere o token na hora, sem esperar a próxima hora
});

document.getElementById("salvar-categorias").addEventListener("click", async () => {
  const lista = categorias.value.toUpperCase().split(/[\s,;]+/).filter(Boolean);
  if (lista.some((codigo) => !/^MLB\d{3,9}$/.test(codigo))) {
    envio.textContent = "Código de categoria inválido.";
    return;
  }
  await chrome.storage.sync.set({ categorias: lista });
  await chrome.storage.local.set({ rodizio: 0 });
  envio.textContent = lista.length ? "Categorias salvas." : "Usando as categorias do bot.";
});

document.getElementById("enviar-agora").addEventListener("click", enviarAgora);

const campanhaInfo = document.getElementById("campanha");
function mostrarCampanha(ultimo) {
  if (!ultimo) { campanhaInfo.textContent = "Cupons do 12.12: nenhum envio ainda (a cada 15 min; perto do horário, a cada minuto)."; return; }
  const quando = new Date(ultimo.em).toLocaleString("pt-BR");
  campanhaInfo.textContent = ultimo.ok ? `Cupons do 12.12: ${ultimo.cupons} enviados em ${quando}.` : `Cupons do 12.12: falhou em ${quando}: ${ultimo.erro}`;
}
document.getElementById("enviar-campanha").addEventListener("click", async () => {
  campanhaInfo.textContent = "Lendo a página do 12.12…";
  mostrarCampanha({ ...(await chrome.runtime.sendMessage({ tipo: "enviar-campanha" })), em: Date.now() });
});
chrome.storage.local.get("ultimoEnvioCampanha").then(({ ultimoEnvioCampanha }) => mostrarCampanha(ultimoEnvioCampanha));

const monitorInfo = document.getElementById("monitor");
function mostrarMonitor(ultimo) {
  if (!ultimo) { monitorInfo.textContent = "Monitor de preços: nenhuma leitura ainda (de hora em hora)."; return; }
  const quando = new Date(ultimo.em).toLocaleString("pt-BR");
  monitorInfo.textContent = ultimo.ok ? `Monitor de preços: ${ultimo.produtos} produto(s) lido(s) em ${quando}.` : `Monitor de preços: falhou em ${quando}: ${ultimo.erro}`;
}
document.getElementById("enviar-monitor").addEventListener("click", async () => {
  monitorInfo.textContent = "Lendo os produtos do monitor…";
  mostrarMonitor({ ...(await chrome.runtime.sendMessage({ tipo: "enviar-monitor" })), em: Date.now() });
});
chrome.storage.local.get("ultimoEnvioMonitor").then(({ ultimoEnvioMonitor }) => mostrarMonitor(ultimoEnvioMonitor));
