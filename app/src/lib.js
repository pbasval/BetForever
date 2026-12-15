export function chileDate(d = new Date()) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Santiago",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(d);
}

/** Fecha Chile YYYY-MM-DD desplazada `offsetDays` desde hoy Chile. */
export function chileDateOffset(offsetDays = 0) {
  const n = Number(offsetDays) || 0;
  // Anclar al mediodía UTC evita ambigüedad de medianoche al sumar días.
  const base = new Date(`${chileDate()}T12:00:00Z`);
  base.setUTCDate(base.getUTCDate() + n);
  return chileDate(base);
}

export function boardLabel(offsetDays) {
  if (offsetDays === 0) return "Hoy";
  if (offsetDays === 1) return "Mañana";
  if (offsetDays === 2) return "Pasado mañana";
  return chileDateOffset(offsetDays);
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
  return "";
}

export function dataBase(repo) {
  if (import.meta.env.DEV) return "/data";
  if (repo) return `https://raw.githubusercontent.com/${repo}/${githubBranch()}/data`;
  const base = import.meta.env.BASE_URL || "./";
  return `${base}data`.replace(/([^:]\/)\/+/g, "$1");
}

export async function getJson(url) {
  const sep = url.includes("?") ? "&" : "?";
  const bust = `${url}${sep}t=${Date.now()}`;
  const res = await fetch(bust, { cache: "no-store" });
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

/** Huella liviana para detectar cambios publicados sin recargar todo. */
export function dataFingerprint(manifest, liveSample, liveBoard) {
  return JSON.stringify({
    m: manifest?.updated_at || null,
    coupons: manifest?.coupons || [],
    live: Boolean(manifest?.live_sample),
    liveAt: liveSample?.updated_at || liveSample?.date || null,
    liveN: (liveSample?.picks || []).length,
    boardAt: liveBoard?.updated_at || manifest?.live_board_updated_at || null,
    boardN: (liveBoard?.entries || []).length,
  });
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
    propuesta: "Pendiente",
    colocada: "Ya apostada",
    omitida: "Omitida",
    no_colocada: "No apostada",
    ganada: "Ganada",
    perdida: "Perdida",
    nula: "Nula",
    ok: "Listo",
    empty: "Sin propuestas",
    paused: "Pausado",
    datos_incompletos: "Datos incompletos",
  };
  return map[s] || s || "—";
}

function baseId(id) {
  if (!id) return "";
  if (id.startsWith("ah_home")) return "ah_home";
  if (id.startsWith("ah_away")) return "ah_away";
  return id;
}

/** Frase clara: qué debe pasar para ganar la apuesta. */
export function describePick(p) {
  if (p?.type === "parlay" || (p?.legs && p.legs.length)) {
    const kind = p.parlay_kind === "same_match" ? "mismo partido" : "varios partidos";
    const n = (p.legs || []).length;
    return `Combinada (${kind}, ${n} selecciones): ganás solo si aciertan todas las legs.`;
  }
  const home = p.home || "el local";
  const away = p.away || "la visita";
  const id = baseId(p.id);
  const sel = String(p.selection || "").toLowerCase();
  const market = String(p.market || "").toLowerCase();

  const byId = {
    "1x2_home": `Ganas si gana ${home}`,
    "1x2_draw": "Ganas si empatan",
    "1x2_away": `Ganas si gana ${away}`,
    dc_1x: `Ganas si gana ${home} o empatan`,
    dc_12: "Ganas si hay un ganador (no empate)",
    dc_x2: `Ganas si gana ${away} o empatan`,
    ou_over_2_5: "Ganas si hay 3 goles o más en total",
    ou_under_2_5: "Ganas si hay 2 goles o menos en total",
    btts_yes: "Ganas si ambos equipos marcan al menos un gol",
    btts_no: "Ganas si al menos un equipo no marca",
  };

  if (byId[id]) return byId[id];

  if (id === "ah_home" || (market.includes("hándicap") && sel.includes("local"))) {
    const line = p.line != null ? String(p.line) : (String(p.selection || "").match(/-?\d+(?:\.\d+)?/) || [])[0];
    return line
      ? `Ganas con hándicap: ${home} (${line})`
      : `Ganas con hándicap a favor de ${home}`;
  }
  if (id === "ah_away" || (market.includes("hándicap") && sel.includes("visita"))) {
    const line = p.line != null ? String(p.line) : (String(p.selection || "").match(/-?\d+(?:\.\d+)?/) || [])[0];
    return line
      ? `Ganas con hándicap: ${away} (${line})`
      : `Ganas con hándicap a favor de ${away}`;
  }

  // Fallback por market/selection históricos (cupones viejos sin id útil)
  if (market.includes("doble") || sel === "1x" || sel.includes("local o empate")) {
    if (sel === "1x" || sel.includes("local o empate")) return `Ganas si gana ${home} o empatan`;
    if (sel === "x2" || sel.includes("visita o empate")) return `Ganas si gana ${away} o empatan`;
    if (sel === "12" || sel.includes("local o visita")) return "Ganas si hay un ganador (no empate)";
  }
  if (market.includes("1x2") || market === "resultado") {
    if (sel.includes("local") || sel === "1") return `Ganas si gana ${home}`;
    if (sel.includes("empate") || sel === "x") return "Ganas si empatan";
    if (sel.includes("visita") || sel === "2") return `Ganas si gana ${away}`;
  }
  if (sel.includes("más 2.5") || sel.includes("mas 2.5")) return "Ganas si hay 3 goles o más en total";
  if (sel.includes("menos 2.5")) return "Ganas si hay 2 goles o menos en total";
  if (market.includes("ambos")) {
    if (sel.startsWith("sí") || sel === "si" || sel === "yes") return "Ganas si ambos equipos marcan al menos un gol";
    if (sel.startsWith("no")) return "Ganas si al menos un equipo no marca";
  }

  const label = marketLabel(p);
  return label ? `Apuesta: ${label}` : "Revisa el mercado en la casa de apuestas";
}

/** Nombre de mercado + selección en español claro. */
export function marketLabel(p) {
  const id = baseId(p.id);
  const map = {
    "1x2_home": "Resultado final: local",
    "1x2_draw": "Resultado final: empate",
    "1x2_away": "Resultado final: visita",
    dc_1x: "Doble oportunidad: local o empate",
    dc_12: "Doble oportunidad: local o visita",
    dc_x2: "Doble oportunidad: visita o empate",
    ou_over_2_5: "Más/Menos: más de 2.5 goles",
    ou_under_2_5: "Más/Menos: menos de 2.5 goles",
    btts_yes: "Ambos marcan: sí",
    btts_no: "Ambos marcan: no",
  };
  if (map[id]) return map[id];
  if (id === "ah_home" || id === "ah_away") {
    return `Hándicap: ${p.selection || ""}`.trim();
  }

  const market = p.market || "";
  const selection = p.selection || "";
  const selMap = {
    "1X": "local o empate",
    "12": "local o visita",
    X2: "visita o empate",
    Local: "local",
    Empate: "empate",
    Visita: "visita",
    "Más 2.5": "más de 2.5 goles",
    "Menos 2.5": "menos de 2.5 goles",
    Sí: "sí",
    No: "no",
  };
  const niceSel = selMap[selection] || selection;
  if (!market && !niceSel) return "";
  if (market.toLowerCase().includes("doble")) return `Doble oportunidad: ${niceSel}`;
  if (market === "1X2") return `Resultado final: ${niceSel}`;
  return niceSel ? `${market}: ${niceSel}` : market;
}

export function advantagePct(p) {
  if (p?.edge == null || Number.isNaN(Number(p.edge))) return null;
  return (Number(p.edge) * 100).toFixed(1);
}

export function buildCopyText(p) {
  if (p?.copy_text) return p.copy_text;
  if (p?.type === "parlay" || (p?.legs && p.legs.length)) {
    const legs = p.legs || [];
    const parts = legs.map((leg) => {
      const label = marketLabel(leg) || `${leg.market || ""} ${leg.selection || ""}`.trim();
      return `${leg.home || "?"} vs ${leg.away || "?"} — ${label} @ ${leg.odds}`;
    });
    const kind = p.parlay_kind === "same_match" ? "mismo partido" : "multi";
    return `COMBINADA (${kind}) | ${parts.join(" || ")} | Cuota total ${p.odds} | Apostar $${p.stake_clp}`;
  }
  const home = p.home || "Local";
  const away = p.away || "Visita";
  const label = marketLabel(p) || `${p.market || ""} ${p.selection || ""}`.trim();
  const odds = p.odds;
  const stake = p.stake_clp;
  return `${home} vs ${away} | ${label} | Cuota ${odds} | Apostar $${stake}`;
}

export function formatKickoff(isoOrText) {
  if (!isoOrText) return "";
  const d = new Date(isoOrText);
  if (Number.isNaN(d.getTime())) return String(isoOrText);
  return new Intl.DateTimeFormat("es-CL", {
    timeZone: "America/Santiago",
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}
