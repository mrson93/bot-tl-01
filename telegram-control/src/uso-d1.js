// Alarme da cota diária de leituras do D1 (plano gratuito: 5 milhões de linhas
// por dia, somando todos os bancos da conta). Passou do limite, o site, o radar
// de cupons, as imagens dos Stories e o monitor de preços param até a
// meia-noite UTC. A conta vem da API de análise da Cloudflare e só roda com o
// segredo CF_ANALYTICS_TOKEN (permissão "Account Analytics: Read") e a
// variável CF_ACCOUNT_ID; sem eles, o alarme fica desligado.
export const LIMITE_DIARIO = 5_000_000;
export const FAIXAS = [1, 0.9, 0.7];

const CONSULTA = `query($conta: String!, $dia: Date!) { viewer { accounts(filter: {accountTag: $conta}) {
  d1AnalyticsAdaptiveGroups(limit: 100, filter: {date_geq: $dia, date_leq: $dia}) { sum { rowsRead } } } } }`;

export function diaUtc(agora) {
  return new Date(agora).toISOString().slice(0, 10);
}

export async function leiturasHoje(env, agora = Date.now(), fetchImpl = fetch) {
  const token = String(env.CF_ANALYTICS_TOKEN || "");
  const conta = String(env.CF_ACCOUNT_ID || "");
  if (!token || !/^[a-f0-9]{32}$/.test(conta)) return null;
  const resposta = await fetchImpl("https://api.cloudflare.com/client/v4/graphql", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ query: CONSULTA, variables: { conta, dia: diaUtc(agora) } }),
  });
  if (!resposta.ok) throw new Error(`cf_graphql_${resposta.status}`);
  const dados = await resposta.json();
  if (dados?.errors?.length) throw new Error("cf_graphql_erro");
  const grupos = dados?.data?.viewer?.accounts?.[0]?.d1AnalyticsAdaptiveGroups || [];
  return grupos.reduce((total, grupo) => total + Number(grupo?.sum?.rowsRead || 0), 0);
}

export function faixaAtingida(lidas) {
  return FAIXAS.find((faixa) => lidas >= LIMITE_DIARIO * faixa) ?? null;
}

export function textoUso(lidas, faixa) {
  const milhoes = (lidas / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 });
  const pct = Math.round((lidas / LIMITE_DIARIO) * 100);
  if (faixa >= 1) {
    return `🛑 O banco do site passou do limite do dia: ${milhoes} milhões de linhas lidas (${pct}%).\n\n`
      + "Até 21h (meia-noite UTC) o site mostra cópias guardadas e param o radar de cupons, "
      + "as imagens dos Stories, o carrossel e o monitor de preços. O Telegram segue postando ofertas.";
  }
  return `⚠️ O banco do site já leu ${milhoes} milhões de linhas hoje (${pct}% do limite de 5 milhões).\n\n`
    + "Se passar do limite, o radar de cupons, os Stories, o carrossel e o monitor de preços param até 21h. "
    + "Confira em: npx wrangler d1 insights canaltabarato-ofertas --sort-by reads --sort-type sum";
}

// Uma linha por dia, para a página de saúde do painel (/admin/saude).
async function guardarUso(env, agora, lidas) {
  try {
    await env.MONITOR_DB.prepare("INSERT INTO uso_d1(dia,lidas,medido_em) VALUES(?,?,?) "
      + "ON CONFLICT(dia) DO UPDATE SET lidas=excluded.lidas,medido_em=excluded.medido_em")
      .bind(diaUtc(agora), lidas, Math.floor(agora / 1000)).run();
  } catch {
    console.error(JSON.stringify({ event: "uso_d1_nao_gravado" }));
  }
}

// Avisa uma vez por faixa por dia. O registro fica no próprio D1; se ele não
// responder (cota estourada), avisa só de 3 em 3 horas para não insistir.
export async function checarUsoD1(env, agora, enviar, fetchImpl = fetch) {
  const lidas = await leiturasHoje(env, agora, fetchImpl);
  if (lidas === null) return null;
  await guardarUso(env, agora, lidas);
  const faixa = faixaAtingida(lidas);
  if (faixa === null) return null;
  const chave = `${diaUtc(agora)}:${faixa}`;
  let novo;
  try {
    await env.MONITOR_DB.prepare("CREATE TABLE IF NOT EXISTS avisos_uso_d1(chave TEXT PRIMARY KEY)").run();
    const r = await env.MONITOR_DB.prepare("INSERT OR IGNORE INTO avisos_uso_d1(chave) VALUES(?)").bind(chave).run();
    novo = Number(r?.meta?.changes || 0) > 0;
  } catch {
    novo = new Date(agora).getUTCHours() % 3 === 0;
  }
  if (!novo) return null;
  await enviar(textoUso(lidas, faixa));
  return faixa;
}
