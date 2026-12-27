// Dois computadores com a extensão ligada ao mesmo tempo: só um lê as lojas.
// O site guarda de quem é a vez (/api/extensao-vez); quem não é o leitor fica
// esperando e assume sozinho se o outro passar 10 min sem aparecer (Mac
// fechado, computador desligado). Os botões "Agora" funcionam nos dois.
import { SITE } from "./comum.js";

export const VEZ_MS = 2 * 60 * 1000;
const LIMITE_MS = 10000;

export async function esteComputador() {
  const { computadorId, computadorNome = "" } = await chrome.storage.local.get(["computadorId", "computadorNome"]);
  if (computadorId) return { id: computadorId, nome: computadorNome };
  const id = crypto.randomUUID();
  await chrome.storage.local.set({ computadorId: id });
  return { id, nome: computadorNome };
}

// true = este computador lê. Sem resposta do site, vale a última; sem nenhuma,
// lê: ler em dobro é melhor do que ninguém ler.
export async function minhaVez({ assumir = false, agora = Date.now(), fetchImpl = fetch } = {}) {
  const { vez, tokenSite } = await chrome.storage.local.get(["vez", "tokenSite"]);
  const idade = agora - (vez?.em || 0);
  if (!assumir && vez && idade >= 0 && idade < VEZ_MS) return vez.leitor;
  if (!tokenSite) return true;
  try {
    const eu = await esteComputador();
    const resposta = await fetchImpl(`${SITE}/api/extensao-vez`, {
      method: "POST",
      headers: { Authorization: `Bearer ${tokenSite}`, "Content-Type": "application/json" },
      body: JSON.stringify({ ...eu, assumir }),
      signal: AbortSignal.timeout(LIMITE_MS),
    });
    if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
    const { leitor, nome } = await resposta.json();
    await chrome.storage.local.set({ vez: { leitor: leitor === true, nome: String(nome || ""), em: agora } });
    return leitor === true;
  } catch {
    return vez ? vez.leitor : true;
  }
}

export function textoDaVez(vez) {
  if (!vez) return "Ainda não perguntei ao site de quem é a vez.";
  return vez.leitor ? "✓ Este computador está lendo as lojas."
    : `Em espera: ${vez.nome ? `o computador "${vez.nome}"` : "outro computador"} está lendo. Se ele parar por 10 min, este assume sozinho.`;
}
