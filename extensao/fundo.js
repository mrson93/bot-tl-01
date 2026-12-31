// Tá Barato · Ofertas: um processo de fundo para as duas lojas. Cada loja
// declara seus alarmes (ALARMES) e o que cada um faz (ROTINAS); aqui só se
// agenda, despacha e recupera o que ficou atrasado.
import * as ml from "./mercadolivre/rotinas.js";
import * as amazon from "./amazon/rotinas.js";
import * as conferencia from "./conferencia.js";
import { conferirToken, fecharEsquecidas, fecharJanelaParada, fecharSobraDaRecarga } from "./comum.js";
import { minhaVez } from "./vez.js";

export const LOJAS = [ml, amazon, conferencia];
export const ALARMES = Object.assign({}, ...LOJAS.map((loja) => loja.ALARMES));
export const ROTINAS = Object.assign({}, ...LOJAS.map((loja) => loja.ROTINAS));

// Cria o alarme que falta (o Chrome às vezes perde algum). Os que já
// existem ficam como estão, para não empurrar o horário a cada acordar; só é
// recriado o que ficou com um intervalo antigo (ex.: busca de 60 para 20 min).
export async function garantirAgendamento(agora = Date.now()) {
  for (const [nome, { periodo, atraso, ate }] of Object.entries(ALARMES)) {
    if (ate && agora >= ate) continue;
    const atual = await chrome.alarms.get(nome);
    const intervaloAntigo = Number.isFinite(atual?.periodInMinutes) && atual.periodInMinutes !== periodo;
    if (!atual || intervaloAntigo) {
      chrome.alarms.create(nome, { delayInMinutes: atraso, periodInMinutes: periodo });
    }
  }
}

if (globalThis.chrome?.runtime?.onInstalled) {
  const iniciar = () => { garantirAgendamento(); amazon.mostrarEstadoDaBusca(); };
  chrome.runtime.onInstalled.addListener(() => { iniciar(); fecharSobraDaRecarga().catch(() => {}); });
  chrome.runtime.onStartup.addListener(iniciar);
  chrome.alarms.onAlarm.addListener(async (alarme) => {
    await fecharEsquecidas();   // guia que sobrou de uma leitura interrompida
    await fecharJanelaParada();   // e a janela, se a extensão foi suspensa antes de fechá-la
    if (ROTINAS[alarme.name] && await minhaVez()) ROTINAS[alarme.name](false);
  });
  // Toda vez que a extensão acorda (alarme, mensagem, aba): os alarmes existem?
  garantirAgendamento();
  // Página da loja carregada com o envio atrasado: envia agora.
  chrome.tabs.onUpdated.addListener(async (_id, mudanca, aba) => {
    if (mudanca.status !== "complete" || !(ml.eDoMercadoLivre(aba?.url) || amazon.eDaAmazon(aba?.url))) return;
    if (!await minhaVez()) return;
    if (ml.eDoMercadoLivre(aba?.url)) ml.enviarSeAtrasado();
    if (amazon.eDaAmazon(aba?.url)) amazon.enviarListaSeAtrasada();
  });
  chrome.storage.onChanged.addListener((mudancas, area) => {
    if (area === "sync" && "buscaAuto" in mudancas) amazon.mostrarEstadoDaBusca();
  });
  // Botões da janela: { tipo: <nome do alarme> } roda a rotina na hora.
  chrome.runtime.onMessage.addListener((mensagem, _remetente, responder) => {
    if (mensagem?.tipo === "conferir-token") {
      conferirToken().then(responder);
      return true;
    }
    const rotina = ROTINAS[mensagem?.tipo];
    if (!rotina) return false;
    Promise.resolve(rotina(true)).then(responder, (erro) => responder({ ok: false, erro: String(erro?.message || erro) }));
    return true;
  });
}
