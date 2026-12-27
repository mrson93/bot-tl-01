// Ajustes feitos no painel web (/admin/controles). O site só grava o pedido no
// D1; este Worker, que roda a cada minuto, confere, aplica no GitHub e responde
// na mesma linha. O token do GitHub nunca sai daqui.
import {
  AUDIT_VARIABLE, CATEGORIES, DISTRIBUTION_KEYS, SETTINGS, STORE_KEYS,
  displayValue, effectiveValue, validateDistribution, validateSetting,
} from "./settings.js";

export const VALIDADE_S = 10 * 60;      // pedido velho não é aplicado de surpresa
const ATUALIZAR_MIN = 5;                // relê os valores (mudanças feitas no Telegram)
const MODO = "BOT_MODE";
const NOMES = { [MODO]: "Ritmo do bot", DISTRIBUICAO_LOJAS: "Distribuição das lojas", PADROES_SEGUROS: "Padrões seguros" };

const modoAtual = (variables, modos) => {
  const modo = String(variables[MODO] || "").toLowerCase();
  return modos[modo] ? modo : "economico";
};
const valorAtual = (chave, variables, modos) =>
  chave === MODO ? modoAtual(variables, modos) : effectiveValue(chave, variables);
const mostrar = (chave, valor, modos) =>
  chave === MODO ? modos[valor]?.label || String(valor) : displayValue(chave, valor);
const nome = (chave) => SETTINGS[chave]?.label || NOMES[chave] || chave;

// O pedido vira a lista do que muda de verdade, ou o motivo da recusa.
export function conferirPedido(itens, antes, variables, modos) {
  const pedidos = Object.entries(itens || {});
  if (!pedidos.length) return { ok: false, erro: "Nenhuma alteração no pedido." };
  const valores = {};
  for (const [chave, bruto] of pedidos) {
    const atual = chave === MODO || Object.hasOwn(SETTINGS, chave) ? valorAtual(chave, variables, modos) : null;
    if (atual === null) return { ok: false, erro: "Configuração não permitida." };
    if (String(antes?.[chave] ?? "") !== atual) {
      return { ok: false, erro: `${nome(chave)} mudou para ${mostrar(chave, atual, modos)} enquanto você editava. Confira e envie de novo.` };
    }
    if (chave === MODO) {
      if (!Object.hasOwn(modos, bruto)) return { ok: false, erro: "Ritmo desconhecido." };
      valores[chave] = bruto;
    } else {
      const resultado = validateSetting(chave, bruto);
      if (!resultado.ok) return { ok: false, erro: `${nome(chave)}: ${resultado.error}` };
      valores[chave] = resultado.value;
    }
    if (valores[chave] === atual) delete valores[chave];
  }
  if (!Object.keys(valores).length) return { ok: false, erro: "Esses valores já estão ativos." };
  const depois = { ...variables, ...valores };
  if (DISTRIBUTION_KEYS.some((chave) => chave in valores)) {
    const soma = validateDistribution(DISTRIBUTION_KEYS.map((chave) => effectiveValue(chave, depois)).join(" "));
    if (!soma.ok) return { ok: false, erro: soma.error };
  }
  if (!STORE_KEYS.some((chave) => effectiveValue(chave, depois) === "true")) {
    return { ok: false, erro: "Pelo menos uma loja precisa permanecer ativa." };
  }
  return { ok: true, valores };
}

function historico(variables, modos) {
  let lista = [];
  try { lista = JSON.parse(variables[AUDIT_VARIABLE] || "[]"); } catch { /* histórico estragado: mostra vazio */ }
  return (Array.isArray(lista) ? lista : []).slice(-30).reverse().map((item) => ({
    em: Math.floor(Date.parse(item.at) / 1000) || null, nome: nome(item.key), via: item.via || "Telegram",
    de: mostrar(item.key, item.before, modos), para: mostrar(item.key, item.after, modos),
  }));
}

// Tudo o que a página precisa para se desenhar: só ajustes da lista, nunca
// outra variável do GitHub.
export function montarEstado(variables, modos) {
  return {
    modo: { valor: modoAtual(variables, modos), opcoes: Object.entries(modos).map(([valor, m]) => ({ valor, nome: m.label, detalhe: m.detail })) },
    categorias: Object.entries(CATEGORIES).map(([id, c]) => ({ id, nome: c.label.replace(/^[^\p{L}]+/u, ""), descricao: c.description })),
    ajustes: Object.entries(SETTINGS).map(([chave, s]) => ({
      chave, categoria: s.category, nome: s.label, dica: s.hint, tipo: s.type, min: s.min, max: s.max,
      opcoes: s.choices, padrao: s.default, valor: effectiveValue(chave, variables),
    })),
    historico: historico(variables, modos),
  };
}

async function guardarEstado(db, estado, agora) {
  const dados = JSON.stringify(estado);
  const salvo = await db.prepare("SELECT dados FROM controle_estado WHERE id=1").first();
  if (salvo?.dados === dados) return;
  await db.prepare("INSERT INTO controle_estado(id,dados,atualizado_em) VALUES(1,?,?) "
    + "ON CONFLICT(id) DO UPDATE SET dados=excluded.dados,atualizado_em=excluded.atualizado_em").bind(dados, agora).run();
}

function registros(valores, variables, modos) {
  const linhas = Object.keys(valores).filter((chave) => !DISTRIBUTION_KEYS.includes(chave))
    .map((key) => ({ key, before: valorAtual(key, variables, modos), after: valores[key], via: "Painel" }));
  if (DISTRIBUTION_KEYS.some((chave) => chave in valores)) {
    const juntar = (fonte) => DISTRIBUTION_KEYS.map((chave) => effectiveValue(chave, fonte)).join("/");
    linhas.push({ key: "DISTRIBUICAO_LOJAS", before: juntar(variables), after: juntar({ ...variables, ...valores }), via: "Painel" });
  }
  return linhas;
}

// Grava tudo ou volta ao que era. O item que falhou também volta: a resposta
// pode ter se perdido depois de o GitHub gravar.
async function gravar(valores, variables, modos, setVariable) {
  const tentadas = [];
  try {
    for (const [chave, valor] of Object.entries(valores)) {
      tentadas.push(chave);
      await setVariable(chave, valor);
    }
    return null;
  } catch {
    const volta = await Promise.allSettled(tentadas.map((chave) => setVariable(chave, valorAtual(chave, variables, modos))));
    return volta.some((item) => item.status === "rejected")
      ? "O GitHub falhou no meio e não confirmei a volta aos valores anteriores. Confira os ajustes antes da próxima rodada."
      : "O GitHub não respondeu. Nada mudou; tente de novo.";
  }
}

// gh: { getVariables, setVariable, recordAudit, recalcularRitmo, avisar }
export async function runControles(env, agora, modos, gh) {
  const db = env.MONITOR_DB;
  if (!db) return null;
  let pedido;
  try {
    pedido = await db.prepare("SELECT id,itens,antes,estado,criado_em FROM controle_pedidos "
      + "WHERE estado IN ('pendente','aplicando') ORDER BY id LIMIT 1").first();
  } catch {
    return null;                        // tabela ainda não criada, ou cota do banco estourada
  }
  const responder = (estado, erro = null) => db.prepare("UPDATE controle_pedidos SET estado=?,erro=?,respondido_em=? WHERE id=?")
    .bind(estado, erro, agora, pedido.id).run();

  if (!pedido) {
    if (new Date(agora * 1000).getUTCMinutes() % ATUALIZAR_MIN) return null;
    await guardarEstado(db, montarEstado(await gh.getVariables(), modos), agora);
    return "lido";
  }
  if (agora - Number(pedido.criado_em) > VALIDADE_S) {
    await responder("erro", pedido.estado === "aplicando"
      ? "O pedido parou no meio. Confira os valores antes de tentar de novo."
      : "O pedido passou de 10 minutos sem ser aplicado e foi descartado.");
    return "vencido";
  }
  if (pedido.estado === "aplicando") return null;
  const reserva = await db.prepare("UPDATE controle_pedidos SET estado='aplicando' WHERE id=? AND estado='pendente'").bind(pedido.id).run();
  if (Number(reserva?.meta?.changes || 0) !== 1) return null;

  let variables;
  try {
    variables = await gh.getVariables();
  } catch {
    await responder("erro", "O GitHub não respondeu. Nada mudou; tente de novo.");
    return "erro";
  }
  let itens = {}, antes = {};
  try { itens = JSON.parse(pedido.itens); antes = JSON.parse(pedido.antes); } catch { /* cai na recusa abaixo */ }
  const conferido = conferirPedido(itens, antes, variables, modos);
  const falha = conferido.ok ? await gravar(conferido.valores, variables, modos, gh.setVariable) : conferido.erro;
  if (falha) {
    await guardarEstado(db, montarEstado(conferido.ok ? await gh.getVariables().catch(() => variables) : variables, modos), agora);
    await responder("erro", falha);
    return "erro";
  }

  const { valores } = conferido;
  const linhas = registros(valores, variables, modos);
  // Daqui em diante o ajuste já vale: nada abaixo pode virar "erro" para o dono.
  if (valores[MODO] && valores[MODO] !== "pausado") await gh.recalcularRitmo(valores[MODO]).catch(() => {});
  await gh.recordAudit(linhas).catch(() => {});
  const novas = await gh.getVariables().catch(() => variables);
  await guardarEstado(db, montarEstado({ ...novas, ...valores }, modos), agora);
  await responder("feito");
  await gh.avisar(`⚙️ Ajuste feito pelo painel do site:\n${linhas.map((l) =>
    `• ${nome(l.key)}: ${mostrar(l.key, l.before, modos)} → ${mostrar(l.key, l.after, modos)}`).join("\n")}\n\nSe não foi você, saia do painel e troque a senha do Google.`).catch(() => {});
  return "feito";
}
