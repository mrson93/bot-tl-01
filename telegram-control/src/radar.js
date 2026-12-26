// Radar de cupons em tempo real: a cada minuto, 24 horas por dia, lê
// a página pública t.me/s/<canal> dos canais configurados, publica no canal
// de cupons os códigos novos de Amazon, Mercado Livre e Shopee (com "Copiar
// código" e "Ativar na loja" pelo nosso link de afiliado da loja), coloca no
// site e avisa o admin com um botão para apagar. Quando o canal de origem diz
// que o código esgotou, o post vira "encerrado" e sai do site.

import { campanhaCobreHorario, runCampanha } from "./campanha.js";
import { avisarExtensao } from "./extensao.js";
import { atualizarMembros } from "./canal.js";
import { linhaDeVotos } from "./votos.js";

export const RADAR_PADRAO = "sddescontos,baixouprecofcupons";
export const CANAL_CUPONS_PADRAO = "@CanalTaBaratoCupons";
const SITE = "https://canaltabarato.com.br";
const FUSO_MS = 3 * 3600 * 1000;
const JANELA_S = 3 * 3600;          // só mensagens das últimas 3 h
const VALIDADE_S = 12 * 3600;       // sem data informada: 12 h no site
const LISTA_MIN = 4;                // a partir de 4 códigos novos na mesma mensagem, um post só
const LISTA_POR_POST = 20;
const LEGENDA_MAX = 900;            // legenda de foto vai até 1024; acima disso, post em texto
const APAGAR_ATE_S = 47 * 3600;     // o Telegram só apaga posts com menos de 48 h
// Cupons só no canal de cupons (14/12/2026): a cópia no canal principal fica
// desligada; RADAR_PRINCIPAL_POR_DIA=N religa com o teto de N por dia.
const PRINCIPAL_POR_DIA = 0;
const PRINCIPAL_PADRAO = "@CanalTaBarato";
const principalDe = (env) => env.TELEGRAM_CANAL_PRINCIPAL || PRINCIPAL_PADRAO;
const tetoPrincipal = (env) => {
  const n = Number.parseInt(env.RADAR_PRINCIPAL_POR_DIA ?? "", 10);
  return Number.isInteger(n) && n >= 0 ? Math.min(n, 40) : PRINCIPAL_POR_DIA;
};
// Começo do dia em Brasília (UTC-3), em segundos.
const inicioDoDiaBrt = (agora) => agora - ((agora - 3 * 3600) % 86400 + 86400) % 86400;
const LOJAS = [
  ["Shopee", "shopee", /shopee|shope\.ee/i],
  ["Amazon", "amazon", /amazon|amzn/i],
  ["Mercado Livre", "mercadolivre", /mercado\s*livre|meli\.la|mercadolivre/i],
];
const OUTRAS_LOJAS = /aliexpress|s\.click|magalu|magazine\s*luiza|shein|kabum|netshoes|centauro|casas\s*bahia/i;
const CODIGO = /(?:[🎟🏷🎫]️?|(?:[Cc][Uu][Pp][Oo][MmNn]|[Cc][ÓóOo][Dd][Ii][Gg][Oo]|[Cc][ÓóOo][Dd]\.?|[Uu][Ss][Ee]|[Aa][Pp][Ll][Ii][Qq][Uu][Ee]|[Vv][Oo][Uu][Cc][Hh][Ee][Rr])\s*(?:[Dd][Ee]\s+[Dd][Ee][Ss][Cc][Oo][Nn][Tt][Oo])?\s*[:\-–]?)\s*["'“`]?([A-Z0-9][A-Z0-9_-]{3,19})(?![a-z])/gu;
const NAO_CODIGO = new Set(("OFF AQUI LINK NOVO HOJE SHOPEE AMAZON PRIME FRETE GRATIS DESCONTO VALIDO ABAIXO ACIMA ATIVE "
  + "RESGATE APP MERCADO LIVRE MAGALU LIMITE CORRE CUPOM CUPONS CUPONZAO LISTA LOGO USA CLIQUE COMPRE ALIEXPRESS "
  + "SHEIN KABUM MAGAZINE LUIZA BLACK FRIDAY TODOS").split(" "));
const ESGOTOU = /esgot(?:ou|ado|ada|aram|amos)|acabou|encerr(?:ou|ado|ada)|expirou|n[aã]o (?:est[aá] )?funciona|morreu|caiu o cupom/i;
const CANAL_VALIDO = /^[A-Za-z][A-Za-z0-9_]{3,31}$/;

export function desescapar(texto) {
  return String(texto)
    .replace(/&#x([0-9a-f]{1,6});/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&#(\d{1,7});/g, (_, d) => String.fromCodePoint(Number(d)))
    .replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&nbsp;/g, " ").replace(/&amp;/g, "&");
}

const escaparHtml = (texto) => String(texto).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function textoDaMensagem(trechoHtml) {
  return desescapar(String(trechoHtml).replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim();
}

// A mesma mensagem, linha por linha (cada cupom de uma lista fica nas suas linhas).
export function linhasDaMensagem(trechoHtml) {
  return desescapar(String(trechoHtml).replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, " ")).split("\n")
    .map((linha) => linha.replace(/\s+/g, " ").trim()).filter(Boolean);
}

// [{texto, linhas, momento}] das mensagens da página pública do canal.
export function mensagensDaPagina(html) {
  const resultado = [];
  const padrao = /<div class="tgme_widget_message_text[^"]*"[^>]*>([\s\S]*?)<\/div>[\s\S]*?<time[^>]*datetime="([^"]+)"/g;
  for (const [, corpo, quando] of html.matchAll(padrao)) {
    const momento = Math.floor(Date.parse(quando) / 1000);
    if (Number.isFinite(momento)) resultado.push({ texto: textoDaMensagem(corpo), linhas: linhasDaMensagem(corpo), momento });
  }
  return resultado;
}

export function codigosDoTexto(texto) {
  const achados = [];
  for (const [, bruto] of String(texto).matchAll(CODIGO)) {
    const codigo = bruto.replace(/^[-_]+|[-_]+$/g, "");
    if (codigo.length < 4 || NAO_CODIGO.has(codigo) || !/[A-Z]/.test(codigo) || /^\d+$/.test(codigo)
        || achados.includes(codigo)) continue;
    achados.push(codigo);
  }
  return achados;
}

export function lojaDoTexto(texto) {
  const loja = LOJAS.find(([, , padrao]) => padrao.test(texto));
  return loja ? { nome: loja[0], slug: loja[1] } : null;
}

// Regra do cupom logo depois do código ("R$300 OFF acima de R$2299"), sem links.
export function regraDoCupom(texto, codigo) {
  const depois = String(texto).split(codigo)[1] || "";
  return depois.replace(/https?:\/\/\S+/g, "").split(/\p{Extended_Pictographic}|RESGATE|Na lista/iu)[0]
    .replace(/\s+/g, " ").replace(/^[\s:,.-]+|[\s,.-]+$/g, "").slice(0, 120);
}

// Regra do cupom na mensagem: depois do código (lista "🎟 CÓDIGO regra"),
// ou a mensagem inteira quando ela traz um código só (o @baixouprecofcupons
// escreve a regra antes: "R$200 OFF acima de R$500 · Cupom: BFMP100").
export function regraNaMensagem(texto, codigo, total) {
  const depois = formatarRegra(regraDoCupom(texto, codigo));
  if (depois) return depois;
  const semLinks = String(texto).replace(/https?:\/\/\S+/g, " ");
  if (total === 1) return formatarRegra(semLinks);
  const antes = semLinks.split(codigo)[0].split(/[🎟🏷🎫]/u).at(-1) || "";
  return formatarRegra(antes);
}

const semLinks = (texto) => String(texto).replace(/https?:\/\/\S+/g, " ");
const contem = (linha, codigo) => new RegExp(`(?<![A-Z0-9])${codigo.replace(/[-_]/g, "\\$&")}(?![A-Z0-9])`).test(linha);

// Regra de um trecho com um desconto só; com dois descontos diferentes não dá
// para saber qual é o do cupom.
function regraDoTrecho(linhas) {
  const texto = semLinks(linhas.join(" ")).replace(/^[^\p{L}\d]+/u, "");
  const descontos = new Set([...texto.matchAll(/(\d{1,2})\s*%|([\d.,]+)\s*(?:OFF|de desconto)/gi)].map((m) => m[1] ? `${m[1]}%` : m[2]));
  return descontos.size > 1 ? "" : formatarRegra(texto);
}

// [{codigo, regra, nota}] da mensagem. Com vários códigos, cada um fica com o
// desconto das suas próprias linhas: na mesma linha, logo abaixo ("🎟 CÓDIGO"
// e a regra embaixo) ou logo acima ("15% OFF acima de R$89" e o cupom embaixo).
// Se não dá para saber de quem é o desconto, a regra fica vazia (não publica).
export function cuponsDaMensagem({ texto, linhas = [] }) {
  const codigos = codigosDoTexto(texto);
  const montar = (codigo, regra, trecho) => ({ codigo, regra, nota: notaDoCupom(texto, trecho) });
  if (codigos.length <= 1 || linhas.length <= 1) {
    return codigos.map((codigo) => montar(codigo, regraNaMensagem(texto, codigo, codigos.length), codigos.length === 1 ? linhas : []));
  }
  const onde = codigos.map((codigo) => linhas.findIndex((linha) => contem(linha, codigo)));
  const naLinha = codigos.map((codigo, i) => {
    const linha = linhas[onde[i]] || "";
    const sozinho = onde.filter((x) => x === onde[i]).length === 1;
    return sozinho ? regraDoTrecho([linha.replace(codigo, " ")]) : formatarRegra(regraDoCupom(linha, codigo));
  });
  if (onde.includes(-1) || naLinha.some(Boolean) || new Set(onde).size !== onde.length) {
    return codigos.map((codigo, i) => montar(codigo, naLinha[i], naLinha[i] && [linhas[onde[i]]]));
  }
  const ordem = [...onde].sort((x, y) => x - y);
  const acima = (i) => linhas.slice(i ? ordem[i - 1] + 1 : 0, ordem[i]);
  const abaixo = (i) => linhas.slice(ordem[i] + 1, ordem[i + 1] ?? linhas.length);
  const temAcima = Boolean(regraDoTrecho(acima(0))), temAbaixo = Boolean(regraDoTrecho(abaixo(ordem.length - 1)));
  const trecho = temAcima === temAbaixo ? () => [] : temAcima ? acima : abaixo;
  return codigos.map((codigo, i) => {
    const linhasDele = trecho(ordem.indexOf(onde[i]));
    return montar(codigo, regraDoTrecho(linhasDele), linhasDele);
  });
}

// Condições que o canal de origem avisa ("*Válido cartão Mercado Pago", "em
// Lojas Oficiais"); `trecho` são as linhas do próprio cupom.
export function notaDoCupom(texto, trecho = []) {
  const notas = [];
  if (/cart[aã]o (?:de cr[eé]dito )?mercado ?pago/i.test(texto)) notas.push("Só no cartão Mercado Pago");
  if (/primeira compra/i.test(texto)) notas.push("Só na primeira compra");
  else if (/novos? (?:usu[aá]rios?|clientes?)/i.test(texto)) notas.push("Só para novos clientes");
  if (/quem (?:j[aá] )?resgatou/i.test(texto)) notas.push("Só para quem já resgatou");
  for (const linha of trecho || []) {
    const lugar = semLinks(linha).match(/(?:OFF|%|\d\)?)\s+em\s+(\p{Lu}[\p{L}&\- ]{2,40}?)\s*(?=$|[.|(!,:]|\bNa lista|\p{Extended_Pictographic})/u)?.[1];
    if (lugar && !/^(?:tod[oa]|compras?|app|site|at[eé])\b/i.test(lugar)) notas.push(`Só em ${lugar}`);
    else if (/lojas oficiais/i.test(linha)) notas.push("Só em Lojas Oficiais");
    if (/entrega full/i.test(linha)) notas.push("Só em itens com entrega Full");
  }
  return [...new Set(notas)].join(" · ");
}

const partesDaRegra = (regra) => {
  const partes = String(regra || "").split(" · ");
  const valor = (prefixo) => {
    const parte = partes.find((p) => p.startsWith(prefixo));
    return parte ? Number(parte.replace(/[^\d,]/g, "").replace(",", ".")) : null;
  };
  return { desconto: partes[0], minimo: valor("compra mínima "), maximo: valor("máximo ") };
};

// Dois canais falando do mesmo cupom: um completa o outro. Se discordam, fica
// a condição mais dura (mínimo maior, máximo menor), para não prometer demais.
// Descontos diferentes: null.
export function juntarRegras(a, b) {
  const x = partesDaRegra(a), y = partesDaRegra(b);
  if (!x.desconto || x.desconto !== y.desconto) return null;
  const minimo = Math.max(x.minimo || 0, y.minimo || 0);
  const maximos = [x.maximo, y.maximo].filter(Boolean);
  return [x.desconto, minimo && `compra mínima ${reais(String(minimo).replace(".", ","))}`,
    maximos.length && `máximo ${reais(String(Math.min(...maximos)).replace(".", ","))}`].filter(Boolean).join(" · ");
}

// "30% OFF acima de R$1": quase sempre é cupom de um vendedor só, sem dizer
// qual. Fica de fora.
const MINIMO_SUSPEITO = 10;
export const pareceDeVendedor = (regra) => {
  const { minimo } = partesDaRegra(regra);
  return minimo !== null && minimo < MINIMO_SUSPEITO;
};

// Cupons sem código, de resgatar na página da loja ("R$30 OFF acima de R$299 ·
// Resgate aqui"). Só Shopee e Amazon: os do Mercado Livre a extensão já lê na
// própria loja. Fora: anúncio de produto, cupom que só abre pelo link do outro
// canal, "até R$100" e desconto sem mínimo nem máximo informado.
const LOJAS_DE_RESGATE = new Set(["shopee", "amazon"]);
const NAO_E_RESGATE = /s[oó] consegue|an[uú]ncio|abaixo do (?:valor|pre[cç]o)|carrinho|sem juros|amanh[aã]|\bpor R\$/i;

export function resgatesDaMensagem({ texto, linhas = [], momento }) {
  const loja = lojaDoTexto(texto);
  if (!loja || !LOJAS_DE_RESGATE.has(loja.slug) || OUTRAS_LOJAS.test(texto) || ESGOTOU.test(texto)) return [];
  if (!/cupo[mn]/i.test(texto) || texto.length > 600 || NAO_E_RESGATE.test(texto)) return [];
  if (codigosDoTexto(texto).length || horarioDoCupom(texto, momento)) return [];
  const achados = new Map();
  for (const linha of linhas) {
    if (/frete|moedas|cashback|at[eé]\s*(?:R\$\s*)?\d/i.test(linha)) continue;
    const regra = regraDoTrecho([linha]);
    if (!regra) {
      if (/R\$\s*\d/.test(linha)) return [];   // preço de produto
      continue;
    }
    const { desconto } = partesDaRegra(regra);
    const anterior = achados.get(desconto);
    achados.set(desconto, anterior ? juntarRegras(anterior, regra) : regra);
  }
  const nota = notaDoCupom(texto, linhas);
  return [...achados.values()].filter((regra) => regra.includes(" · ") && !pareceDeVendedor(regra)).slice(0, 8)
    .map((regra) => ({ loja: loja.nome, slug: loja.slug, codigo: "", regra, nota }));
}

// Sem código, a identidade é loja + desconto + dia (Brasília).
export function chaveDoResgate(slug, regra, agora) {
  const { desconto } = partesDaRegra(regra);
  const valor = desconto.replace(/[^\d,]/g, "").replace(",", "_");
  const dia = new Date((agora - 3 * 3600) * 1000).toISOString().slice(0, 10).replace(/-/g, "");
  return `${slug}:resgate-${valor}${desconto.includes("%") ? "pct" : "reais"}-${dia}`;
}

// "2299" → "R$ 2.299"; "299,90" → "R$ 299,90"; "1.000" → "R$ 1.000".
function reais(texto) {
  const limpo = String(texto).replace(/\.(?=\d{3}(?:\D|$))/g, "").replace(",", ".");
  const valor = Number(limpo);
  if (!Number.isFinite(valor) || valor <= 0 || valor > 1_000_000) return null;
  return `R$ ${valor.toLocaleString("pt-BR", { minimumFractionDigits: Number.isInteger(valor) ? 0 : 2, maximumFractionDigits: 2 })}`;
}

// Regra do cupom em formato fixo: "15% OFF · compra mínima R$ 79 · máximo R$ 60".
// Os canais escrevem de vários jeitos ("200 de 799", "R$300 OFF acima de
// R$2299", "15% acima de 79 máx 60"); sem desconto reconhecido, não mostra nada.
export function formatarRegra(trecho) {
  const t = desescapar(String(trecho || "")).replace(/\s+/g, " ");
  const num = "(\\d{1,3}(?:\\.\\d{3})+(?:,\\d{1,2})?|\\d+(?:,\\d{1,2})?)";
  const pct = t.match(/(\d{1,2})\s*%/);
  const offReais = t.match(new RegExp(`R?\\$?\\s*${num}\\s*(?:OFF|de desconto)`, "i"));
  const deAte = t.match(new RegExp(`^\\s*R?\\$?\\s*${num}\\s+(?:de|em compras? de|acima de)\\s+R?\\$?\\s*${num}`, "i"));
  const minimo = t.match(new RegExp(`(?:acima de|a partir de|m[ií]n(?:imo|ima)?(?: de)?|compras? (?:acima )?de)\\s*R?\\$?\\s*${num}`, "i"));
  const maximo = t.match(new RegExp(`(?:m[aá]x(?:imo)?\\.?|limite(?: de)?|limitad[oa](?: a| em)?|at[eé])\\s*(?:de\\s*)?R?\\$?\\s*${num}`, "i"));
  let desconto = null, minimoTexto = minimo ? reais(minimo[1]) : null;
  if (pct) desconto = `${pct[1]}% OFF`;
  else if (offReais && reais(offReais[1])) desconto = `${reais(offReais[1])} OFF`;
  else if (deAte && reais(deAte[1])) { desconto = `${reais(deAte[1])} OFF`; minimoTexto = minimoTexto || reais(deAte[2]); }
  if (!desconto) return "";
  const partes = [desconto];
  if (minimoTexto) partes.push(`compra mínima ${minimoTexto}`);
  if (pct && maximo && reais(maximo[1])) partes.push(`máximo ${reais(maximo[1])}`);
  return partes.join(" · ");
}

export function radarAtivo(agoraMs) {
  const hora = new Date(agoraMs - FUSO_MS).getUTCHours();
  return hora >= 7 && hora < 23;
}

function canais(env) {
  return String(env.RADAR_CUPONS_CANAIS ?? RADAR_PADRAO).split(",").map((c) => c.trim().replace(/^@/, ""))
    .filter((c) => CANAL_VALIDO.test(c)).slice(0, 10);
}

async function telegram(env, metodo, corpo, fetchImpl) {
  const resposta = await fetchImpl(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${metodo}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo),
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!dados.ok) {
    const erro = new Error(`telegram_${metodo}_${dados.error_code || resposta.status}`);
    // Recusa explícita: a mensagem com certeza não saiu. Rede ou resposta sem corpo fica em dúvida.
    erro.recusado = dados.ok === false && Boolean(dados.error_code);
    throw erro;
  }
  return dados.result;
}

function registrarFalhaDeEnvio(error) {
  console.error(JSON.stringify({ event: "radar_envio_failed", reason: String(error?.message || error).slice(0, 80) }));
  return null;
}

// Post com foto (logo da loja): a edição vai na legenda; post antigo, só
// texto, edita o texto.
async function editarPost(env, mensagem, texto, marcacao, fetchImpl, chat = null) {
  const canal = chat || env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO;
  try {
    return await telegram(env, "editMessageCaption", { chat_id: canal, message_id: mensagem, caption: texto.slice(0, 1024),
      parse_mode: "HTML", reply_markup: marcacao }, fetchImpl);
  } catch {
    return telegram(env, "editMessageText", { chat_id: canal, message_id: mensagem, text: texto, parse_mode: "HTML",
      disable_web_page_preview: true, reply_markup: marcacao }, fetchImpl).catch(registrarFalhaDeEnvio);
  }
}

export const imagemDaLoja = (slug) => `${SITE}/img/cupom-${slug}.jpg`;

// Colunas novas e o acerto dos antigos: uma vez por instância do Worker e,
// fora isso, só uma vez por hora (antes rodava a cada 2 min e lia a tabela toda).
let tabelaConferidaEm = 0;

async function garantirTabela(db, agoraMs = Date.now()) {
  const conferir = !tabelaConferidaEm || agoraMs - tabelaConferidaEm >= 3600 * 1000;
  await db.prepare(`CREATE TABLE IF NOT EXISTS radar_cupons(chave TEXT PRIMARY KEY,loja TEXT NOT NULL,codigo TEXT NOT NULL,
    canal TEXT NOT NULL,regra TEXT,visto_em INTEGER NOT NULL,status TEXT NOT NULL,mensagem_canal INTEGER,cupom_id TEXT,link_slug TEXT)`).run();
  await db.prepare("CREATE TABLE IF NOT EXISTS radar_horarios(chave TEXT PRIMARY KEY,loja TEXT NOT NULL,slug TEXT NOT NULL,alvo INTEGER NOT NULL,aviso INTEGER,liberado INTEGER NOT NULL DEFAULT 0)").run();
  if (!conferir) return;
  tabelaConferidaEm = agoraMs;
  await db.prepare("DELETE FROM radar_horarios WHERE alvo<?").bind(Math.floor(agoraMs / 1000) - 2 * 86400).run().catch(() => {});
  // Tabela criada antes da coluna link_slug (27/11/2026).
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN link_slug TEXT").run().catch(() => {});
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN regra_v INTEGER").run().catch(() => {});
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN nota TEXT").run().catch(() => {});
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN ultimo_visto INTEGER").run().catch(() => {});
  // 1 = regra tirada de uma mensagem com um código só (mais confiável).
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN regra_unica INTEGER").run().catch(() => {});
  // Cópia no canal principal (12/12/2026): mensagem e quando saiu.
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN mensagem_principal INTEGER").run().catch(() => {});
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN principal_em INTEGER").run().catch(() => {});
  // 1 = divide o post com outros cupons (lista ou cupons de resgate).
  await db.prepare("ALTER TABLE radar_cupons ADD COLUMN grupo INTEGER").run().catch(() => {});
  // Publicados antes da verificação (28/11/2026): 12 h de prazo a partir de agora.
  await db.prepare("UPDATE radar_cupons SET ultimo_visto=? WHERE ultimo_visto IS NULL AND status='publicado'")
    .bind(Math.floor(Date.now() / 1000)).run().catch(() => {});
}

// "R$ 200 OFF · compra mínima R$ 500 · máximo R$ 60" → linhas do post.
export function linhasDaRegra(regra) {
  return String(regra || "").split(" · ").filter(Boolean).map((parte, i) => {
    if (/^compra mínima /.test(parte)) return `🛒 Compra mínima ${parte.slice(14)}`;
    if (/^máximo /.test(parte)) return `🔝 Desconto máximo ${parte.slice(7)}`;
    return i === 0 ? `💸 ${parte}` : parte;
  });
}

// Cupom com hora marcada ("Pra resgatar às 13h", "libera às 00h"): o canal
// de origem avisa antes; postamos um lembrete e, na hora, "LIBEROU AGORA".
const HORARIO = /(?:resgat\S*|libera\S*|sai\S*)[^\n.]{0,40}?\s[àa]s\s*(\d{1,2})\s*h/i;
const BRT_S = 3 * 3600;

export function horarioDoCupom(texto, momento) {
  const achado = String(texto).match(HORARIO);
  if (!achado) return null;
  // "Resgate AGORA e use às 00h": o cupom já está liberado; a hora é de usar, não de resgatar.
  if (/\b(?:agora|use|usar|uso)\b/i.test(achado[0])) return null;
  const hora = Number(achado[1]);
  if (!(hora >= 0 && hora <= 23)) return null;
  const inicioDia = Math.floor((momento - BRT_S) / 86400) * 86400 + BRT_S;
  let alvo = inicioDia + hora * 3600;
  if (alvo < momento - 600) alvo += 86400;   // "às 00h" dito às 23h: é o dia seguinte
  return alvo;
}

export function textoDoHorario(loja, alvo) {
  const hora = String(Math.floor(((alvo - BRT_S) % 86400) / 3600)).padStart(2, "0");
  return [`⏰ <b>CUPOM DO ${escaparHtml(loja.nome.toUpperCase())} ÀS ${hora}H</b>`, "",
    `Um cupom do ${escaparHtml(loja.nome)} será liberado daqui a 5 minutos, às ${hora}h.`, "",
    "👉 Na hora, toque no botão abaixo, entre na sua conta e resgate na página de cupons.",
    "⏳ Costuma acabar rápido.", "", `#${loja.nome.replace(/[^A-Za-z]/g, "")}`].join("\n");
}

// Detecta o aviso no canal de origem e só guarda; o lembrete sai 5 min antes.
async function avisarHorarios(env, recentes, agora) {
  for (const { texto, momento } of recentes) {
    if (ESGOTOU.test(texto) || codigosDoTexto(texto).length) continue;   // com código: fluxo normal
    const loja = lojaDoTexto(texto);
    const alvo = loja && !OUTRAS_LOJAS.test(texto) ? horarioDoCupom(texto, momento) : null;
    if (!alvo || alvo < agora + 60 || alvo > agora + 12 * 3600) continue;
    await env.MONITOR_DB.prepare("INSERT OR IGNORE INTO radar_horarios(chave,loja,slug,alvo,liberado) VALUES(?,?,?,?,0)")
      .bind(`${loja.slug}:${alvo}`, loja.nome, loja.slug, alvo).run();
  }
}

const LEMBRETE_ANTES_S = 5 * 60;

// A cada minuto: lembrete 5 min antes e "LIBEROU AGORA" na hora.
async function liberarHorarios(env, agora, fetchImpl) {
  const canal = env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO;
  const { results: lembrar = [] } = await env.MONITOR_DB.prepare(
    "SELECT chave,loja,slug,alvo FROM radar_horarios WHERE liberado=0 AND aviso IS NULL AND alvo>? AND alvo<=?")
    .bind(agora, agora + LEMBRETE_ANTES_S).all();
  for (const linha of lembrar) {
    // Cupom da campanha que a extensão já leu: o lembrete sai pelo fluxo da campanha.
    if (linha.slug === "mercadolivre" && await campanhaCobreHorario(env.MONITOR_DB, linha.alvo)) {
      await env.MONITOR_DB.prepare("UPDATE radar_horarios SET aviso=-1,liberado=1 WHERE chave=?").bind(linha.chave).run();
      continue;
    }
    const post = await telegram(env, "sendMessage", {
      chat_id: canal, text: textoDoHorario({ nome: linha.loja, slug: linha.slug }, linha.alvo), parse_mode: "HTML",
      disable_web_page_preview: true,
      reply_markup: { inline_keyboard: [[{ text: `🛒 Abrir cupons do ${linha.loja}`, url: `${SITE}/loja/cupons-${linha.slug}?c=telegram` }]] },
    }, fetchImpl).catch(registrarFalhaDeEnvio);
    await env.MONITOR_DB.prepare("UPDATE radar_horarios SET aviso=? WHERE chave=?").bind(post?.message_id || -1, linha.chave).run();
  }
  const { results = [] } = await env.MONITOR_DB.prepare("SELECT chave,loja,slug,alvo,aviso FROM radar_horarios WHERE liberado=0 AND alvo<=?")
    .bind(agora).all();
  for (const linha of results) {
    await env.MONITOR_DB.prepare("UPDATE radar_horarios SET liberado=1 WHERE chave=?").bind(linha.chave).run();
    if (agora - linha.alvo > 30 * 60) continue;   // atrasou demais: não avisa
    const hora = String(Math.floor(((linha.alvo - BRT_S) % 86400) / 3600)).padStart(2, "0");
    await telegram(env, "sendMessage", {
      chat_id: canal, parse_mode: "HTML", disable_web_page_preview: true,
      text: `🚨 <b>LIBEROU AGORA · CUPOM DO ${escaparHtml(String(linha.loja).toUpperCase())} DAS ${hora}H</b>\n\nCorra para resgatar: costuma acabar rápido.`,
      ...(linha.aviso > 0 ? { reply_to_message_id: linha.aviso } : {}),
      reply_markup: { inline_keyboard: [[{ text: "🛒 Resgatar agora", url: `${SITE}/loja/cupons-${linha.slug}?c=telegram` }]] },
    }, fetchImpl).catch(registrarFalhaDeEnvio);
  }
}

const linhasDaNota = (nota) => String(nota || "").split(" · ").filter(Boolean)
  .map((parte) => `${/cart[aã]o/i.test(parte) ? "💳" : "📌"} ${escaparHtml(parte)}`);
const hashtagDaLoja = (loja) => `#${String(loja || "").replace(/[^A-Za-z]/g, "")}`;

// Vários cupons num post só: lista de códigos ou cupons de resgate (sem código).
export function textoDaLista(cupons) {
  const semCodigo = cupons.every((c) => !c.codigo), loja = escaparHtml(cupons[0].loja.toUpperCase());
  const titulo = semCodigo ? (cupons.length > 1 ? "CUPONS PARA RESGATAR" : "CUPOM PARA RESGATAR") : "CUPONS DISPONÍVEIS";
  const blocos = cupons.map((c) => [...(c.codigo ? [`🔑 <code>${escaparHtml(c.codigo)}</code>`] : []),
    `💸 ${escaparHtml(c.regra)}`, ...linhasDaNota(c.nota)].join("\n"));
  const comoUsar = semCodigo
    ? "✅ Não precisa de código.\n\n👉 Toque no botão, entre na sua conta e resgate na página de cupons."
    : "👉 Copie o código e use no carrinho.";
  return [`🎟 <b>${titulo} · ${loja}</b>`, ...blocos, comoUsar, "⏳ Podem acabar a qualquer momento.", hashtagDaLoja(cupons[0].loja)].join("\n\n");
}

export function botoesDaLista(cupons) {
  const copiar = cupons.filter((c) => c.codigo).map((c) => ({ text: `📋 ${c.codigo}`, copy_text: { text: c.codigo } }));
  const linhas = [];
  for (let i = 0; i < copiar.length; i += 2) linhas.push(copiar.slice(i, i + 2));
  const { loja, slug, linkSlug } = cupons[0];
  linhas.push([{ text: `🛒 ${copiar.length ? "Ativar" : "Resgatar"} na ${loja === "Mercado Livre" ? "loja" : loja}`, url: `${SITE}/loja/${linkSlug || slug}?c=telegram` }]);
  return { inline_keyboard: linhas };
}

export function textoDoPost(cupom) {
  const linhas = [`🎟 <b>CUPOM DISPONÍVEL · ${escaparHtml(cupom.loja.toUpperCase())}</b>`, "",
    `🔑 Código: <code>${escaparHtml(cupom.codigo)}</code>`, ...linhasDaRegra(cupom.regra).map(escaparHtml)];
  linhas.push(...linhasDaNota(cupom.nota));
  linhas.push("", "👉 Copie o código e use no carrinho.", "⏳ Pode acabar a qualquer momento.");
  // Hashtag da loja: no Telegram, toca e vê só os cupons dela.
  const tag = String(cupom.loja || "").replace(/[^A-Za-z]/g, "");
  if (tag) linhas.push("", `#${tag}`);
  return linhas.join("\n");
}

export function idDoCupom(cupom) {
  return `radar_${cupom.slug}_${cupom.codigo}`.slice(0, 100);
}

export function botoesDoPost(cupom) {
  const votos = linhaDeVotos(idDoCupom(cupom));
  return { inline_keyboard: [
    [{ text: "📋 Copiar código", copy_text: { text: cupom.codigo } }],
    [{ text: `🛒 Ativar na ${cupom.loja === "Mercado Livre" ? "loja" : cupom.loja}`, url: `${SITE}/loja/${cupom.linkSlug || cupom.slug}?c=telegram` }],
    ...(votos ? [votos] : []),
  ] };
}

// Página de cupons da loja (link de afiliado sem o nosso perfil), guardada
// pelo bot em store_links como "cupons-<loja>"; sem ela, o atalho da loja.
async function linkDaLoja(db, slug) {
  for (const candidato of [`cupons-${slug}`, slug]) {
    const linha = await db.prepare("SELECT destination FROM store_links WHERE slug=?").bind(candidato).first().catch(() => null);
    if (linha?.destination) return { linkSlug: candidato, destino: linha.destination };
  }
  return { linkSlug: slug, destino: null };
}

// Cópia no canal principal, até o teto do dia (conta os já copiados hoje).
async function copiarNoPrincipal(env, cupom, agora, fetchImpl) {
  const teto = tetoPrincipal(env);
  if (!teto) return false;
  const linha = await env.MONITOR_DB.prepare("SELECT COUNT(*) AS n FROM radar_cupons WHERE principal_em>=?")
    .bind(inicioDoDiaBrt(agora)).first();
  if (Number(linha?.n || 0) >= teto) return false;
  const chat = principalDe(env);
  const post = await telegram(env, "sendPhoto", {
    chat_id: chat, photo: imagemDaLoja(cupom.slug), caption: textoDoPost(cupom), parse_mode: "HTML",
    reply_markup: botoesDoPost(cupom),
  }, fetchImpl).catch(() => telegram(env, "sendMessage", {
    chat_id: chat, text: textoDoPost(cupom), parse_mode: "HTML", disable_web_page_preview: true,
    reply_markup: botoesDoPost(cupom),
  }, fetchImpl));
  if (!post?.message_id) return false;
  await env.MONITOR_DB.prepare("UPDATE radar_cupons SET mensagem_principal=?,principal_em=? WHERE chave=?")
    .bind(post.message_id, agora, cupom.chave).run();
  return true;
}

// Foto com o logo da loja; se o Telegram não baixar a imagem, vai em texto.
async function enviarPost(env, slug, texto, marcacao, fetchImpl) {
  const canal = env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO;
  const emTexto = () => telegram(env, "sendMessage", {
    chat_id: canal, text: texto, parse_mode: "HTML", disable_web_page_preview: true, reply_markup: marcacao,
  }, fetchImpl);
  if (texto.length > LEGENDA_MAX) {
    return emTexto().catch((erro) => { erro.naoPublicado = Boolean(erro.recusado); throw erro; });
  }
  return telegram(env, "sendPhoto", {
    chat_id: canal, photo: imagemDaLoja(slug), caption: texto, parse_mode: "HTML", reply_markup: marcacao,
  }, fetchImpl).catch((erroDaFoto) => emTexto().catch((erro) => {
    erro.naoPublicado = Boolean(erroDaFoto?.recusado && erro.recusado);
    throw erro;
  }));
}

async function guardarNoSite(env, id, cupom, destino, agora) {
  // Sem código, o título é o desconto e a condição é o resto da regra.
  const [desconto, ...resto] = String(cupom.regra || "").split(" · ");
  const condicao = [...(cupom.codigo ? [cupom.regra] : resto), cupom.nota].filter(Boolean).join(" · ") || null;
  await env.MONITOR_DB.prepare(`INSERT INTO coupons(id,source,code,title,kind,condition,destination,active_at,expires_at,published_at)
      VALUES(?,?,?,?,'${cupom.codigo ? "code" : "voucher"}',?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET condition=excluded.condition,expires_at=excluded.expires_at,published_at=excluded.published_at`)
    .bind(id, cupom.loja, cupom.codigo, cupom.codigo || desconto, condicao, destino, agora, agora + VALIDADE_S, agora).run();
  // "Verificado em" no site (coluna da migração 0034; antes dela, ignora).
  await env.MONITOR_DB.prepare("UPDATE coupons SET verified_at=? WHERE id=?").bind(agora, id).run().catch(() => {});
}

// Um post para vários cupons. Os da lista de códigos ficam só no canal de
// cupons e no site (id "lista_"); os de resgate seguem para as redes ("radar_").
async function publicarLista(env, cupons, agora, fetchImpl) {
  const { linkSlug, destino } = await linkDaLoja(env.MONITOR_DB, cupons[0].slug);
  for (const cupom of cupons) cupom.linkSlug = linkSlug;
  const post = await enviarPost(env, cupons[0].slug, textoDaLista(cupons), botoesDaLista(cupons), fetchImpl);
  for (const cupom of cupons) {
    const id = `${cupom.codigo ? "lista" : "radar"}_${cupom.chave.replace(":", "_")}`.slice(0, 100);
    if (destino) await guardarNoSite(env, id, cupom, destino, agora);
    await env.MONITOR_DB.prepare("UPDATE radar_cupons SET status='publicado',mensagem_canal=?,cupom_id=?,link_slug=?,regra_v=3,nota=?,ultimo_visto=?,regra_unica=?,grupo=1 WHERE chave=?")
      .bind(post?.message_id || null, destino ? id : null, linkSlug, cupom.nota || null, agora, cupom.unico ? 1 : 0, cupom.chave).run();
  }
  await telegram(env, "sendMessage", {
    chat_id: env.TELEGRAM_ADMIN_ID, disable_web_page_preview: true,
    text: `🎟 Publicado no canal de cupons: ${cupons[0].loja} · ${cupons.length} cupom(ns) num post — de @${cupons[0].canal}\n`
      + cupons.map((c) => `• ${c.codigo || "sem código"} (${c.regra})`).join("\n"),
    ...(post?.message_id ? { reply_markup: { inline_keyboard: [[{ text: "🗑 Apagar", callback_data: `rc:del:lista:${post.message_id}` }]] } } : {}),
  }, fetchImpl).catch(() => {});
}

// Algum cupom do post mudou ou acabou: refaz o post com os que ainda valem;
// sem nenhum, apaga (até 48 h) ou marca como encerrado.
async function refazerLista(env, mensagem, agora, fetchImpl) {
  const { results = [] } = await env.MONITOR_DB.prepare("SELECT chave,loja,codigo,regra,nota,link_slug,status,visto_em FROM radar_cupons WHERE mensagem_canal=? AND grupo=1")
    .bind(mensagem).all();
  const valendo = results.filter((l) => l.status === "publicado")
    .map((l) => ({ ...l, slug: l.chave.split(":")[0], linkSlug: l.link_slug }));
  if (valendo.length) return editarPost(env, mensagem, textoDaLista(valendo), botoesDaLista(valendo), fetchImpl);
  if (!results.length) return null;
  const apagado = agora - results[0].visto_em < APAGAR_ATE_S && await telegram(env, "deleteMessage",
    { chat_id: env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO, message_id: mensagem }, fetchImpl).then(() => true).catch(() => false);
  return apagado || editarPost(env, mensagem, `❌ <b>CUPONS ENCERRADOS · ${escaparHtml(results[0].loja.toUpperCase())}</b>\n\nEstes cupons acabaram. Ative as notificações para pegar os próximos.`,
    { inline_keyboard: [] }, fetchImpl);
}

async function publicar(env, cupom, agora, fetchImpl) {
  const { linkSlug, destino } = await linkDaLoja(env.MONITOR_DB, cupom.slug);
  cupom.linkSlug = linkSlug;
  const post = await enviarPost(env, cupom.slug, textoDoPost(cupom), botoesDoPost(cupom), fetchImpl);
  const cupomId = idDoCupom(cupom);
  if (destino) await guardarNoSite(env, cupomId, cupom, destino, agora);
  await env.MONITOR_DB.prepare("UPDATE radar_cupons SET status='publicado',mensagem_canal=?,cupom_id=?,link_slug=?,regra_v=3,nota=?,ultimo_visto=?,regra_unica=? WHERE chave=?")
    .bind(post?.message_id || null, destino ? cupomId : null, linkSlug, cupom.nota || null, agora, cupom.unico ? 1 : 0, cupom.chave).run();
  await copiarNoPrincipal(env, cupom, agora, fetchImpl).catch(() => {});
  await telegram(env, "sendMessage", {
    chat_id: env.TELEGRAM_ADMIN_ID, disable_web_page_preview: true,
    text: `🎟 Publicado no canal de cupons: ${cupom.loja} · ${cupom.codigo}${cupom.regra ? ` (${cupom.regra})` : ""} — de @${cupom.canal}`,
    reply_markup: { inline_keyboard: [[{ text: "🗑 Apagar", callback_data: `rc:del:${cupom.chave}`.slice(0, 64) }]] },
  }, fetchImpl).catch(() => {});
}

async function encerrar(env, linha, agora, fetchImpl, listas) {
  if (!linha.grupo) await tirarPost(env, linha, agora, fetchImpl);
  else if (linha.mensagem_canal) listas.add(linha.mensagem_canal);   // divide o post: refaz no fim da rodada
  if (linha.cupom_id) {
    await env.MONITOR_DB.prepare("UPDATE coupons SET expires_at=MIN(COALESCE(expires_at,?),?) WHERE id=?")
      .bind(agora, agora, linha.cupom_id).run();
  }
  await env.MONITOR_DB.prepare("UPDATE radar_cupons SET status='encerrado' WHERE chave=?").bind(linha.chave).run();
}

async function tirarPost(env, linha, agora, fetchImpl) {
  const textoEncerrado = `❌ <b>CUPOM ENCERRADO · ${escaparHtml(linha.loja.toUpperCase())}</b>\n\n🔑 <s>${escaparHtml(linha.codigo)}</s>\n\nEste cupom acabou. Ative as notificações para pegar o próximo.`;
  const posts = [[env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO, linha.mensagem_canal, linha.visto_em],
    [principalDe(env), linha.mensagem_principal, linha.principal_em]];
  for (const [chat, mensagem, publicadoEm] of posts) {
    if (!mensagem) continue;
    // Apagar deixa o canal só com cupons válidos (antes virava uma parede de ❌).
    // O Telegram só deixa apagar até 48 h; depois disso, ou se falhar, edita.
    const apagado = publicadoEm && agora - publicadoEm < APAGAR_ATE_S
      ? await telegram(env, "deleteMessage", { chat_id: chat, message_id: mensagem }, fetchImpl).then(() => true).catch(() => false)
      : false;
    if (!apagado) await editarPost(env, mensagem, textoEncerrado, { inline_keyboard: [] }, fetchImpl, chat);
  }
}

// Outra mensagem completou a regra (compra mínima, máximo) ou, vinda de um
// código só, é mais confiável que a da lista: corrige o post e o site.
async function corrigirRegra(env, linha, cupom, fetchImpl, listas) {
  const canal = env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO;
  await env.MONITOR_DB.prepare("UPDATE radar_cupons SET regra=?,nota=?,regra_unica=? WHERE chave=?")
    .bind(cupom.regra, cupom.nota || null, cupom.unico ? 1 : 0, linha.chave).run();
  if (linha.cupom_id) {
    await env.MONITOR_DB.prepare("UPDATE coupons SET condition=? WHERE id=?")
      .bind([cupom.regra, cupom.nota].filter(Boolean).join(" · ") || null, linha.cupom_id).run();
  }
  if (linha.grupo && linha.mensagem_canal) listas.add(linha.mensagem_canal);
  else if (linha.mensagem_canal) {
    const [slug] = linha.chave.split(":");
    const post = { loja: linha.loja, slug, codigo: linha.codigo, regra: cupom.regra, nota: cupom.nota, linkSlug: linha.link_slug };
    await editarPost(env, linha.mensagem_canal, textoDoPost(post), botoesDoPost(post), fetchImpl);
    if (linha.mensagem_principal) {
      await editarPost(env, linha.mensagem_principal, textoDoPost(post), botoesDoPost(post), fetchImpl, principalDe(env));
    }
  }
}

// Conserto único (27/11/2026): os primeiros posts vieram com "R&#036;" da
// página do canal e com o botão para o atalho da loja (que mostra o nosso
// perfil). Corrige o texto, o botão (página de cupons) e o site.
async function consertarRegras(env, fetchImpl) {
  const { results = [] } = await env.MONITOR_DB.prepare(`SELECT chave,loja,codigo,regra,nota,mensagem_canal,cupom_id FROM radar_cupons
    WHERE status='publicado' AND COALESCE(grupo,0)=0 AND (link_slug IS NULL OR link_slug NOT LIKE 'cupons-%' OR COALESCE(regra_v,0)<3) LIMIT 30`).all();
  const canal = env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO;
  for (const linha of results) {
    const regra = formatarRegra(linha.regra || "");
    const [slug] = linha.chave.split(":");
    const link = await linkDaLoja(env.MONITOR_DB, slug);
    if (!link.linkSlug.startsWith("cupons-")) continue;   // página de cupons ainda não salva pelo bot
    const cupom = { loja: linha.loja, slug, codigo: linha.codigo, regra, nota: linha.nota, ...link };
    await env.MONITOR_DB.prepare("UPDATE radar_cupons SET regra=?,link_slug=?,regra_v=3 WHERE chave=?").bind(regra, link.linkSlug, linha.chave).run();
    if (linha.cupom_id) {
      await env.MONITOR_DB.prepare("UPDATE coupons SET condition=?,destination=COALESCE(?,destination) WHERE id=?")
        .bind(regra || null, link.destino, linha.cupom_id).run();
    }
    if (linha.mensagem_canal) {
      await editarPost(env, linha.mensagem_canal, textoDoPost(cupom), botoesDoPost(cupom), fetchImpl);
    }
  }
}

// Assinatura da última página lida de cada canal (nesta instância do Worker):
// página igual à anterior não toca no banco, exceto a cada 10 min (reconfirma
// os cupons e encerra os que sumiram). Assim dá para olhar a cada minuto.
const ultimaPagina = new Map();
const assinaturaDaPagina = (mensagens) => mensagens.map((m) => `${m.momento}:${m.texto.length}`).join("|");

export function _zerarConferencia() { tabelaConferidaEm = 0; ultimaPagina.clear(); }

export async function runRadarCupons(controller, env, fetchImpl = fetch) {
  const agoraMs = Number(controller?.scheduledTime || Date.now());
  if (!env.MONITOR_DB || !env.TELEGRAM_BOT_TOKEN) return null;
  const dezEmDez = new Date(agoraMs).getUTCMinutes() % 10 === 0;
  await garantirTabela(env.MONITOR_DB, agoraMs);
  // Refazer posts antigos (regra/atalho): uma vez por hora basta.
  if (new Date(agoraMs).getUTCMinutes() < 2) await consertarRegras(env, fetchImpl).catch(() => {});
  // Cupons com hora marcada da campanha do Mercado Livre (lidos pela extensão).
  await runCampanha(env, Math.floor(agoraMs / 1000), fetchImpl).catch((error) => {
    console.error(JSON.stringify({ event: "campanha_failed", reason: String(error?.message || error).slice(0, 80) }));
  });
  // Inscritos do canal (para a landing page), uma vez por hora.
  if (new Date(agoraMs).getUTCMinutes() === 30) {
    await atualizarMembros(env, Math.floor(agoraMs / 1000), fetchImpl).catch(() => null);
  }
  // Extensão do Mercado Livre parada (Mac dormindo, verificação do ML): avisa o dono.
  await avisarExtensao(env, Math.floor(agoraMs / 1000), fetchImpl).catch((error) => {
    console.error(JSON.stringify({ event: "aviso_extensao_failed", reason: String(error?.message || error).slice(0, 80) }));
  });
  const lista = canais(env);
  if (!lista.length) return null;
  const agora = Math.floor(agoraMs / 1000);
  let publicados = 0, encerrados = 0;
  const listas = new Set();   // posts com vários cupons a refazer no fim
  for (const canal of lista) {
    let pagina;
    try {
      const resposta = await fetchImpl(`https://t.me/s/${canal}`, { headers: { "User-Agent": "Mozilla/5.0 (compatible; radar-cupons)" } });
      if (!resposta.ok) continue;
      pagina = await resposta.text();
    } catch (error) {
      // Um canal fora do ar não pode parar os outros nem os avisos de horário.
      console.error(JSON.stringify({ event: "radar_canal_failed", canal, reason: String(error?.message || error).slice(0, 80) }));
      continue;
    }
    const todas = mensagensDaPagina(pagina);
    const assinatura = assinaturaDaPagina(todas);
    if (!dezEmDez && ultimaPagina.get(canal) === assinatura) continue; // nada novo no canal
    ultimaPagina.set(canal, assinatura);
    const recentes = todas.filter((m) => agora - m.momento <= JANELA_S);
    await avisarHorarios(env, recentes, agora).catch(() => {});
    const candidatos = new Map();
    // O que a página inteira diz de cada código, para completar ou corrigir
    // cupons já publicados. Mensagem com um código só vale mais que lista.
    const lidos = new Map();
    for (const mensagem of todas) {
      const loja = !ESGOTOU.test(mensagem.texto) && !OUTRAS_LOJAS.test(mensagem.texto) ? lojaDoTexto(mensagem.texto) : null;
      if (!loja) continue;
      const cupons = cuponsDaMensagem(mensagem);
      for (const { codigo, regra, nota } of cupons) {
        if (!regra || pareceDeVendedor(regra)) continue;
        const chave = `${loja.slug}:${codigo}`, unico = cupons.length === 1, antes = lidos.get(chave);
        const junta = antes && juntarRegras(antes.regra, regra);
        if (junta) lidos.set(chave, { regra: junta, nota: antes.nota || nota, unico: antes.unico || unico });
        else if (!antes || unico) lidos.set(chave, { regra, nota, unico });
      }
    }
    const vistos = new Set();
    const resgates = new Map();
    for (const [indice, mensagem] of recentes.entries()) {
      const { texto } = mensagem;
      if (ESGOTOU.test(texto)) continue;
      const loja = lojaDoTexto(texto);
      if (!loja || OUTRAS_LOJAS.test(texto)) continue;
      for (const codigo of codigosDoTexto(texto)) {
        const chave = `${loja.slug}:${codigo}`;
        vistos.add(chave);
        // Só publica cupom com regra reconhecida (desconto em % ou R$):
        // código solto, sem valor nem mínimo, fica estranho no canal.
        const lido = lidos.get(chave);
        if (!lido || candidatos.has(chave)) continue;
        candidatos.set(chave, { chave, loja: loja.nome, slug: loja.slug, codigo, canal, indice, ...lido });
      }
      for (const resgate of resgatesDaMensagem(mensagem)) {
        const chave = chaveDoResgate(resgate.slug, resgate.regra, agora);
        const ontem = chaveDoResgate(resgate.slug, resgate.regra, agora - 86400);
        vistos.add(chave).add(ontem);
        if (!resgates.has(chave)) resgates.set(chave, { ...resgate, chave, ontem, canal, indice });
      }
    }
    // Reapareceu no canal de origem: continua valendo ("Verificado em" no site).
    const reconfirmados = [...vistos];
    for (let i = 0; i < reconfirmados.length; i += 50) {
      const lote = reconfirmados.slice(i, i + 50);
      const marcas = lote.map(() => "?").join(",");
      await env.MONITOR_DB.prepare(`UPDATE radar_cupons SET ultimo_visto=? WHERE status='publicado' AND chave IN (${marcas})`).bind(agora, ...lote).run();
      await env.MONITOR_DB.prepare(`UPDATE coupons SET verified_at=?,expires_at=MAX(COALESCE(expires_at,0),?) WHERE id IN
        (SELECT cupom_id FROM radar_cupons WHERE status='publicado' AND chave IN (${marcas}))`).bind(agora, agora + VALIDADE_S, ...lote).run().catch(() => {});
    }
    const chaves = [...new Set([...candidatos.keys(), ...lidos.keys(), ...[...resgates.values()].flatMap((r) => [r.chave, r.ontem])])];
    const existentes = new Map();
    for (let i = 0; i < chaves.length; i += 50) {
      const lote = chaves.slice(i, i + 50);
      const { results = [] } = await env.MONITOR_DB.prepare(`SELECT chave,loja,codigo,status,regra,regra_unica,nota,visto_em,grupo,mensagem_canal,cupom_id,link_slug,mensagem_principal
        FROM radar_cupons WHERE chave IN (${lote.map(() => "?").join(",")})`).bind(...lote).all();
      for (const linha of results) {
        existentes.set(linha.chave, linha);
        const lido = lidos.get(linha.chave);
        if (!lido || linha.status !== "publicado") continue;
        const junta = juntarRegras(linha.regra, lido.regra);
        const regra = junta || (lido.unico && !linha.regra_unica ? lido.regra : linha.regra);
        const nota = junta ? linha.nota || lido.nota : lido.nota;
        if (regra !== linha.regra || (junta && (nota || "") !== (linha.nota || ""))) {
          await corrigirRegra(env, linha, { regra, nota, unico: lido.unico || linha.regra_unica }, fetchImpl, listas);
        }
      }
    }
    // Códigos novos da mesma mensagem: até 3, um post cada; lista maior, um post só.
    const porMensagem = new Map();
    for (const cupom of candidatos.values()) {
      if (existentes.has(cupom.chave)) continue;
      porMensagem.set(cupom.indice, [...(porMensagem.get(cupom.indice) || []), cupom]);
    }
    const posts = [];
    for (const novos of porMensagem.values()) {
      if (novos.length < LISTA_MIN) posts.push(...novos.map((cupom) => [cupom]));
      else for (let i = 0; i < novos.length; i += LISTA_POR_POST) posts.push(novos.slice(i, i + LISTA_POR_POST));
    }
    // Cupons de resgate: os da mesma mensagem num post; o mesmo desconto só
    // volta depois de 20 h.
    const resgatesNovos = new Map();
    for (const r of resgates.values()) {
      if (existentes.has(r.chave) || existentes.get(r.ontem)?.visto_em > agora - 20 * 3600) continue;
      resgatesNovos.set(r.indice, [...(resgatesNovos.get(r.indice) || []), r]);
    }
    posts.push(...resgatesNovos.values());
    for (const cupons of posts) {
      for (const cupom of cupons) {
        await env.MONITOR_DB.prepare("INSERT OR IGNORE INTO radar_cupons(chave,loja,codigo,canal,regra,visto_em,status) VALUES(?,?,?,?,?,?,'novo')")
          .bind(cupom.chave, cupom.loja, cupom.codigo, canal, cupom.regra || null, agora).run();
      }
      try {
        if (cupons.length === 1 && cupons[0].codigo) await publicar(env, cupons[0], agora, fetchImpl);
        else await publicarLista(env, cupons, agora, fetchImpl);
        publicados += cupons.length;
      } catch (error) {
        console.error(JSON.stringify({ event: "radar_publish_failed", chave: cupons[0].chave, reason: String(error?.message || error).slice(0, 80) }));
        // O Telegram recusou foto e texto: solta o cupom para a próxima leitura.
        if (error?.naoPublicado) {
          for (const { chave } of cupons) {
            await env.MONITOR_DB.prepare("DELETE FROM radar_cupons WHERE chave=? AND status='novo'").bind(chave).run().catch(() => {});
          }
        }
      }
    }
    // Esgotou? Os publicados que o canal de origem disse que acabaram.
    const avisos = recentes.filter((m) => ESGOTOU.test(m.texto));
    if (avisos.length) {
      const { results = [] } = await env.MONITOR_DB.prepare("SELECT chave,loja,codigo,mensagem_canal,cupom_id,visto_em,mensagem_principal,principal_em,grupo FROM radar_cupons WHERE status='publicado' AND canal=? AND visto_em>=?")
        .bind(canal, agora - 2 * 86400).all();
      for (const linha of results) {
        const citado = linha.codigo && avisos.some((m) => contem(m.texto, linha.codigo));
        if (!citado) continue;
        await encerrar(env, linha, agora, fetchImpl, listas);
        encerrados += 1;
      }
    }
  }
  await liberarHorarios(env, agora, fetchImpl).catch(() => {});
  // Sumiu do canal de origem há 12 h: encerra (não dá para saber se ainda vale).
  // Lê a tabela inteira: só a cada 10 min.
  const { results: sumidos = [] } = dezEmDez ? await env.MONITOR_DB.prepare(`SELECT chave,loja,codigo,mensagem_canal,cupom_id,visto_em,mensagem_principal,principal_em,grupo FROM radar_cupons
    WHERE status='publicado' AND COALESCE(ultimo_visto,visto_em)<? LIMIT 20`).bind(agora - VALIDADE_S).all() : { results: [] };
  for (const linha of sumidos) {
    await encerrar(env, linha, agora, fetchImpl, listas);
    encerrados += 1;
  }
  for (const mensagem of listas) await refazerLista(env, mensagem, agora, fetchImpl);
  if (publicados || encerrados) console.log(JSON.stringify({ event: "radar_cupons", publicados, encerrados }));
  return { publicados, encerrados };
}

// Botão "🗑 Apagar" do aviso no admin: tira do canal de cupons e do site.
export async function apagarCupomDoRadar(env, chave, fetchImpl = fetch) {
  if (/^lista:\d+$/.test(chave)) return apagarLista(env, Number(chave.slice(6)), fetchImpl);
  const linha = await env.MONITOR_DB.prepare("SELECT chave,mensagem_canal,cupom_id,mensagem_principal FROM radar_cupons WHERE chave=?").bind(chave).first();
  if (!linha) return false;
  if (linha.mensagem_canal) {
    await telegram(env, "deleteMessage", { chat_id: env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO, message_id: linha.mensagem_canal }, fetchImpl).catch(() => {});
  }
  if (linha.mensagem_principal) {
    await telegram(env, "deleteMessage", { chat_id: principalDe(env), message_id: linha.mensagem_principal }, fetchImpl).catch(() => {});
  }
  if (linha.cupom_id) await env.MONITOR_DB.prepare("DELETE FROM coupons WHERE id=?").bind(linha.cupom_id).run();
  await env.MONITOR_DB.prepare("UPDATE radar_cupons SET status='apagado' WHERE chave=?").bind(chave).run();
  return true;
}

async function apagarLista(env, mensagem, fetchImpl) {
  const { results = [] } = await env.MONITOR_DB.prepare("SELECT chave,cupom_id FROM radar_cupons WHERE mensagem_canal=? AND grupo=1").bind(mensagem).all();
  if (!results.length) return false;
  await telegram(env, "deleteMessage", { chat_id: env.TELEGRAM_CANAL_CUPONS || CANAL_CUPONS_PADRAO, message_id: mensagem }, fetchImpl).catch(() => {});
  for (const { chave, cupom_id: cupomId } of results) {
    if (cupomId) await env.MONITOR_DB.prepare("DELETE FROM coupons WHERE id=?").bind(cupomId).run();
    await env.MONITOR_DB.prepare("UPDATE radar_cupons SET status='apagado' WHERE chave=?").bind(chave).run();
  }
  return true;
}
