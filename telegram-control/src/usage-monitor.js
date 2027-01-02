import { githubFetch } from "./github-retry.js";

const PRIVATE_SINCE = Date.parse("2026-10-03T12:27:08Z");
const OCTOBER_PUBLIC_BASELINE = 236;
const FREE_MINUTES = 2000;
const PUBLIC_AT_MINUTES = Math.ceil(FREE_MINUTES * 0.99);
const STATE_VARIABLE = "ACTIONS_PRIVATE_USAGE_STATE";
// Cada invocação no plano gratuito tem apenas 10 ms de CPU. O histórico é
// percorrido em partes, mantendo o acumulado entre invocações.
const MAX_JOBS_PER_CHECK = 5;

function monthKey(date) {
  return date.toISOString().slice(0, 7);
}

function monthStart(date) {
  return Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), 1);
}

function githubUrl(owner, repo, suffix) {
  return `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}${suffix}`;
}

async function githubJson(fetchImpl, url, token, options = {}) {
  const response = await githubFetch(fetchImpl, url, {
    ...options,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      "User-Agent": "deal-signal-usage-monitor",
      "X-GitHub-Api-Version": "2026-03-10",
    },
  });
  if (!response.ok) throw new Error(`github_usage_http_${response.status}`);
  return response.status === 204 ? null : response.json();
}

export function billedPrivateMinutes(summary, period) {
  if (!Array.isArray(summary?.usageItems)) throw new Error("github_usage_invalid_summary");
  const gross = summary.usageItems
    .filter((item) => item.product === "Actions" && item.unitType === "minutes")
    .reduce((total, item) => total + Number(item.grossQuantity || 0), 0);
  if (!Number.isFinite(gross)) throw new Error("github_usage_invalid_quantity");
  const baseline = period === "2026-10" ? OCTOBER_PUBLIC_BASELINE : 0;
  return Math.max(0, Math.ceil(gross - baseline));
}

export function jobMinutes(jobs) {
  if (!Array.isArray(jobs)) throw new Error("github_usage_invalid_jobs");
  return jobs.reduce((total, job) => {
    if (job.conclusion === "skipped" || !job.started_at) return total;
    const start = Date.parse(job.started_at);
    const end = Date.parse(job.completed_at);
    if (!Number.isFinite(start) || !Number.isFinite(end) || end < start) {
      throw new Error("github_usage_invalid_job_time");
    }
    return total + Math.ceil((end - start) / 60000);
  }, 0);
}

function unsettledJobMinutes(jobs, now) {
  return jobs.reduce((total, job) => {
    if (job.conclusion === "skipped" || !job.started_at) return total;
    const start = Date.parse(job.started_at);
    const end = job.completed_at ? Date.parse(job.completed_at) : now;
    if (!Number.isFinite(start) || !Number.isFinite(end)
        || (job.completed_at && end < start)) {
      throw new Error("github_usage_invalid_job_time");
    }
    // O agendamento pode carregar um horário alguns segundos anterior ao
    // início de um job recém-criado. Ele será contabilizado no próximo ciclo.
    return total + Math.ceil(Math.max(0, end - start) / 60000);
  }, 0);
}

async function otherPrivateMinutes(fetchImpl, owner, repo, token, now) {
  const url = `https://api.github.com/users/${encodeURIComponent(owner)}`
    + `/settings/billing/usage?year=${now.getUTCFullYear()}`
    + `&month=${now.getUTCMonth() + 1}`;
  const report = await githubJson(fetchImpl, url, token);
  if (!Array.isArray(report?.usageItems)) throw new Error("github_usage_invalid_account_report");
  const amounts = new Map();
  for (const item of report.usageItems) {
    if (item.product !== "Actions" || item.unitType !== "minutes") continue;
    const name = String(item.repositoryName || "");
    const quantity = Number(item.quantity);
    if (!name || !Number.isFinite(quantity) || quantity < 0) {
      throw new Error("github_usage_invalid_account_item");
    }
    if (name.toLowerCase() === `${owner}/${repo}`.toLowerCase()) continue;
    amounts.set(name, (amounts.get(name) || 0) + quantity);
  }
  let total = 0;
  for (const [name, minutes] of amounts) {
    const parts = name.split("/");
    if (parts.length !== 2 || parts[0].toLowerCase() !== owner.toLowerCase()) {
      throw new Error("github_usage_unexpected_repository");
    }
    let metadata;
    try {
      metadata = await githubJson(fetchImpl, githubUrl(parts[0], parts[1], ""), token);
    } catch (error) {
      // O token restrito a este bot recebe 404 para outros repositórios
      // privados. Contá-los é conservador; outras falhas impedem a medição.
      if (error.message !== "github_usage_http_404") throw error;
      total += minutes;
      continue;
    }
    if (metadata.private === true) total += minutes;
    else if (metadata.private !== false) throw new Error("github_usage_invalid_visibility");
  }
  return Math.ceil(total);
}

function parseState(raw, period) {
  try {
    const state = JSON.parse(raw || "null");
    if (state?.period === period && Number.isSafeInteger(state.minutes)
        && state.minutes >= 0 && Array.isArray(state.accounted)
        && state.accounted.every(Number.isSafeInteger)) {
      return {
        ...state,
        scanPage: Number.isSafeInteger(state.scanPage) && state.scanPage >= 1
          && state.scanPage <= 50 ? state.scanPage : 1,
        complete: state.complete === true,
      };
    }
  } catch {
    // Reconstitui o estado pelas execuções do mês.
  }
  return { period, minutes: 0, accounted: [], scanPage: 1, complete: false };
}

export async function checkUsageLimit({ env, scheduledTime, fetchImpl, getVariables, setVariable, notify }) {
  const now = new Date(scheduledTime);
  if (!Number.isFinite(now.getTime())) throw new Error("github_usage_invalid_time");

  const token = String(env.GITHUB_BILLING_TOKEN || "").trim();
  const owner = String(env.GITHUB_OWNER || "").trim();
  const repo = String(env.GITHUB_REPO || "").trim();
  // Repositório público não tem limite de minutos: a visibilidade é lida com a
  // chave de uso geral (sem validade), e a de faturamento só importa se for privado.
  const visibilityToken = String(env.GITHUB_TOKEN || "").trim() || token;
  if (!visibilityToken || !owner || !repo) throw new Error("github_usage_not_configured");
  const repoUrl = githubUrl(owner, repo, "");
  const metadata = await githubJson(fetchImpl, repoUrl, visibilityToken);
  if (metadata.private === false) return false;
  if (metadata.private !== true) throw new Error("github_usage_invalid_visibility");
  if (!token) throw new Error("github_usage_not_configured");

  const period = monthKey(now);
  const start = Math.max(monthStart(now), PRIVATE_SINCE);
  const summaryUrl = `https://api.github.com/users/${encodeURIComponent(owner)}`
    + `/settings/billing/usage/summary?year=${now.getUTCFullYear()}`
    + `&month=${now.getUTCMonth() + 1}&repository=${encodeURIComponent(`${owner}/${repo}`)}`;
  const summary = await githubJson(fetchImpl, summaryUrl, token);
  const billed = billedPrivateMinutes(summary, period);
  const otherPrivate = await otherPrivateMinutes(fetchImpl, owner, repo, token, now);

  const variables = await getVariables();
  const state = parseState(variables[STATE_VARIABLE], period);
  const wasComplete = state.complete;
  const accounted = new Set(state.accounted);
  let changed = false;
  let runningMinutes = 0;
  const page = state.scanPage;
  const data = await githubJson(fetchImpl,
    githubUrl(owner, repo, `/actions/runs?per_page=100&page=${page}`), token);
  if (!Array.isArray(data.workflow_runs)) throw new Error("github_usage_invalid_runs");
  let scannedToStart = data.workflow_runs.length < 100;
  let pending = false;
  let more = false;
  let inspected = 0;
  for (const run of data.workflow_runs) {
    const created = Date.parse(run.created_at);
    if (!Number.isFinite(created)) throw new Error("github_usage_invalid_run_time");
    if (created < start) { scannedToStart = true; break; }
    if (accounted.has(run.id)) continue;
    if (inspected >= MAX_JOBS_PER_CHECK) { more = true; break; }
    inspected += 1;
    const jobs = await githubJson(fetchImpl,
      githubUrl(owner, repo, `/actions/runs/${run.id}/jobs?per_page=100`), token);
    if (!Array.isArray(jobs.jobs) || jobs.total_count > 100) {
      throw new Error("github_usage_invalid_jobs_page");
    }
    const pendingJob = jobs.jobs.some((job) =>
      job.started_at && !job.completed_at && job.conclusion !== "skipped");
    if (run.status === "completed" && !pendingJob) {
      state.minutes += jobMinutes(jobs.jobs);
      accounted.add(run.id);
      changed = true;
    } else {
      pending = true;
      // A API pode anunciar a execução como concluída antes de preencher o
      // completed_at de todos os jobs. Não persista esse total ainda.
      runningMinutes += unsettledJobMinutes(jobs.jobs, now.getTime());
    }
  }
  if (more) {
    state.complete = false;
  } else if (scannedToStart) {
    state.scanPage = 1;
    state.complete = true;
  } else if (pending) {
    state.complete = false;
  } else if (!state.complete) {
    if (page >= 50) throw new Error("github_usage_runs_pagination_limit");
    state.scanPage = page + 1;
  }
  if (changed || state.scanPage !== page || state.complete !== wasComplete) {
    state.accounted = [...accounted];
    await setVariable(STATE_VARIABLE, JSON.stringify(state));
  }

  // O relatório do repositório pode estar atrasado em relação aos jobs deste bot.
  // Soma somente a parte dos jobs concluídos que ainda falta no relatório do
  // repositório, mais os jobs em andamento (ainda não consolidados).
  const minutes = billed + Math.max(0, state.minutes - billed) + runningMinutes + otherPrivate;
  if (!state.complete && minutes < PUBLIC_AT_MINUTES) {
    throw new Error("github_usage_backlog_not_fully_counted");
  }
  if (minutes < PUBLIC_AT_MINUTES) return false;
  await githubJson(fetchImpl, repoUrl, token, {
    method: "PATCH", body: JSON.stringify({ visibility: "public" }),
  });
  const confirmed = await githubJson(fetchImpl, repoUrl, token);
  if (confirmed.private !== false) throw new Error("github_usage_visibility_unconfirmed");
  await notify(`⚠️ GitHub Actions chegou a ${minutes}/${FREE_MINUTES} minutos estimados `
    + `(${(minutes / FREE_MINUTES * 100).toFixed(1)}%). O repositório ${owner}/${repo} `
    + "foi alterado para público automaticamente.");
  return true;
}
