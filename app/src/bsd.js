/** Mapea filas BSD live → precio de la selección del pick (puro; sin llamadas de red). */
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
  return null;
}

function round3(n) {
  return Math.round(n * 1000) / 1000;
}
