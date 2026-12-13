export function chileDate(d = new Date()) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Santiago",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(d);
}

export function githubBranch() {
  return import.meta.env.VITE_GITHUB_BRANCH || localStorage.getItem("bf_branch") || "main";
}

export function detectRepo() {
  const env = import.meta.env.VITE_GITHUB_REPO;
  if (env) return env;
  const host = window.location.hostname;
  if (host.endsWith("github.io")) {
    const owner = host.split(".")[0];
    const repo = window.location.pathname.split("/").filter(Boolean)[0];
    if (owner && repo) return `${owner}/${repo}`;
  }
  return localStorage.getItem("bf_repo") || "";
}

export function dataBase(repo) {
  if (import.meta.env.DEV) return "/data";
  if (repo) return `https://raw.githubusercontent.com/${repo}/${githubBranch()}/data`;
  const base = import.meta.env.BASE_URL || "./";
  return `${base}data`.replace(/([^:]\/)\/+/g, "$1");
}

export async function getJson(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

export function moneyCLP(n) {
  return new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    maximumFractionDigits: 0,
  }).format(n || 0);
}

export function moneyUSD(n) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  }).format(n || 0);
}

export function statusLabel(s) {
  const map = {
    propuesta: "Propuesta",
    colocada: "Colocada",
    omitida: "Omitida",
    no_colocada: "No colocada",
    ganada: "Ganada",
    perdida: "Perdida",
    nula: "Nula",
    ok: "Listo",
    empty: "Sin picks",
    paused: "Pausado",
    datos_incompletos: "Datos incompletos",
  };
  return map[s] || s || "—";
}
