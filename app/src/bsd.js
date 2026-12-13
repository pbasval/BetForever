const BSD_BASE = import.meta.env.DEV ? "/bsd-api" : "https://sports.bzzoiro.com/api/v2";

export function getBsdToken() {
  return localStorage.getItem("bf_bsd_token") || "";
}

export function setBsdToken(token) {
  if (token) localStorage.setItem("bf_bsd_token", token);
  else localStorage.removeItem("bf_bsd_token");
}

async function bsdFetch(path, token, params) {
  if (!token) throw new Error("Configura el token BSD en Sistema.");
  const url = new URL(path.startsWith("http") ? path : `${BSD_BASE}${path}`);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
    }
  }
  const res = await fetch(url.toString(), {
    headers: {
      Accept: "application/json",
      Authorization: `Token ${token}`,
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`BSD ${res.status}: ${text.slice(0, 180) || res.statusText}`);
  }
  return res.json();
}

function results(payload) {
  if (Array.isArray(payload)) return payload;
  if (payload?.results && Array.isArray(payload.results)) return payload.results;
  return [];
}

/** Resuelve event id BSD: usa bsd_event_id o busca por equipos + fecha. */
export async function resolveBsdEventId(token, bet) {
  if (bet?.bsd_event_id) return Number(bet.bsd_event_id);
  const home = bet?.home;
  const away = bet?.away;
  if (!home || !away) return null;

  let dateFrom;
  let dateTo;
  if (bet.kickoff_chile || bet.date) {
    const d = (bet.kickoff_chile || `${bet.date}T12:00:00`).slice(0, 10);
    dateFrom = d;
    dateTo = d;
  }

  const payload = await bsdFetch("/events/", token, {
    team_name: home,
    date_from: dateFrom,
    date_to: dateTo,
    limit: 30,
  });
  const rows = results(payload);
  const hit = rows.find((ev) => namesMatch(ev.home_team || ev.home, home) && namesMatch(ev.away_team || ev.away, away));
  if (hit) return Number(hit.id);
  // fallback: live list
  const live = await bsdFetch("/events/live/", token, { limit: 100 }).catch(() => null);
  const liveRows = results(live);
  const liveHit = liveRows.find(
    (ev) => namesMatch(ev.home_team || ev.home, home) && namesMatch(ev.away_team || ev.away, away)
  );
  return liveHit ? Number(liveHit.id) : null;
}

function namesMatch(a, b) {
  const na = norm(a);
  const nb = norm(b);
  if (!na || !nb) return false;
  return na === nb || na.includes(nb) || nb.includes(na);
}

function norm(s) {
  return String(s || "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[^a-z0-9 ]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export async function fetchLiveBundle(token, eventId) {
  const id = Number(eventId);
  const [detail, stats, oddsLive, oddsShortcut] = await Promise.all([
    bsdFetch(`/events/${id}/`, token).catch(() => null),
    bsdFetch(`/events/${id}/stats/`, token).catch(() => null),
    bsdFetch("/odds/", token, {
      event_id: id,
      bookmaker_slug: "consensus",
      is_live: "true",
      limit: 100,
    }).catch(() => ({ results: [] })),
    bsdFetch(`/events/${id}/odds/`, token).catch(() => null),
  ]);

  const liveRow = detail || {};
  const homeStats = stats?.stats?.home || {};
  const awayStats = stats?.stats?.away || {};

  return {
    eventId: id,
    status: liveRow.status || liveRow.state || null,
    minute: liveRow.current_minute ?? liveRow.minute ?? null,
    period: liveRow.period || liveRow.period_name || null,
    home: liveRow.home_team || liveRow.home || null,
    away: liveRow.away_team || liveRow.away || null,
    homeScore: numOrNull(liveRow.home_score ?? liveRow.score?.home),
    awayScore: numOrNull(liveRow.away_score ?? liveRow.score?.away),
    stats: {
      possession: [homeStats.ball_possession ?? null, awayStats.ball_possession ?? null],
      shots: [homeStats.total_shots ?? null, awayStats.total_shots ?? null],
      shotsOn: [homeStats.shots_on_target ?? null, awayStats.shots_on_target ?? null],
      corners: [homeStats.corner_kicks ?? null, awayStats.corner_kicks ?? null],
      xg: [homeStats.xg?.actual ?? homeStats.xg ?? null, awayStats.xg?.actual ?? awayStats.xg ?? null],
    },
    liveOddsRows: results(oddsLive),
    shortcutOdds: oddsShortcut?.odds || null,
    raw: { detail, stats },
  };
}

function numOrNull(v) {
  return typeof v === "number" && Number.isFinite(v) ? v : v == null ? null : Number(v);
}

/** Mapea filas BSD live → precio de la selección del pick. */
export function livePriceForPick(pickId, liveOddsRows, shortcutOdds) {
  const rows = liveOddsRows || [];
  const by = {};
  for (const row of rows) {
    const market = String(row.market || "").toLowerCase();
    const outcome = String(row.outcome || "");
    const price = row.decimal_odds;
    if (!(typeof price === "number") || price <= 1) continue;
    by[`${market}|${outcome.toUpperCase()}`] = price;
    by[`${market}|${outcome.toLowerCase()}`] = price;
  }

  const fromRows = pickIdToLivePrice(pickId, by);
  if (fromRows) return fromRows;

  const sc = shortcutOdds || {};
  const map = {
    "1x2_home": sc.home_win,
    "1x2_draw": sc.draw,
    "1x2_away": sc.away_win,
    ou_over_2_5: sc.over_25_goals,
    ou_under_2_5: sc.under_25_goals,
    btts_yes: sc.btts_yes,
    btts_no: sc.btts_no,
  };
  if (pickId && map[pickId] > 1) return Number(map[pickId]);
  // double chance from 1x2 if needed
  if (pickId === "dc_1x" && sc.home_win > 1 && sc.draw > 1) {
    return round3(1 / (1 / sc.home_win + 1 / sc.draw));
  }
  if (pickId === "dc_12" && sc.home_win > 1 && sc.away_win > 1) {
    return round3(1 / (1 / sc.home_win + 1 / sc.away_win));
  }
  if (pickId === "dc_x2" && sc.draw > 1 && sc.away_win > 1) {
    return round3(1 / (1 / sc.draw + 1 / sc.away_win));
  }
  return null;
}

function pickIdToLivePrice(pickId, by) {
  if (!pickId) return null;
  const table = {
    "1x2_home": ["1x2|HOME", "1x2|home"],
    "1x2_draw": ["1x2|DRAW", "1x2|draw"],
    "1x2_away": ["1x2|AWAY", "1x2|away"],
    ou_over_2_5: ["over_under_25|OVER", "over_under_25|over"],
    ou_under_2_5: ["over_under_25|UNDER", "over_under_25|under"],
    btts_yes: ["btts|YES", "btts|yes"],
    btts_no: ["btts|NO", "btts|no"],
    dc_1x: ["double_chance|1X"],
    dc_12: ["double_chance|12"],
    dc_x2: ["double_chance|X2"],
  };
  const keys = table[pickId] || [];
  for (const k of keys) {
    if (by[k] > 1) return by[k];
  }
  if (pickId.startsWith("ah_home_") || pickId.startsWith("ah_away_")) {
    // sin línea exacta en live short-circuit
    return null;
  }
  return null;
}

function round3(n) {
  return Math.round(n * 1000) / 1000;
}
