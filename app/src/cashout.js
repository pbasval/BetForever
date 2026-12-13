/**
 * Consejo de cashout: heurística por marcador/stats + EV vs cuota live.
 * signal: "mantener" | "cashout" | "borderline"
 */

export function adviseCashout({
  pickId,
  market,
  selection,
  entryOdds,
  stakeClp,
  homeScore,
  awayScore,
  minute,
  status,
  stats,
  liveOdds,
}) {
  const odds = Number(entryOdds) || 0;
  const stake = Number(stakeClp) || 0;
  const hs = homeScore == null ? null : Number(homeScore);
  const as_ = awayScore == null ? null : Number(awayScore);
  const min = minute == null ? null : Number(minute);
  const finished = isFinished(status);

  const heuristic = heuristicAdvice({
    pickId,
    market,
    selection,
    hs,
    as_,
    min,
    finished,
    stats,
  });

  const live = liveOdds != null && Number(liveOdds) > 1 ? Number(liveOdds) : null;
  const value = liveOddsAdvice({ odds, stake, liveOdds: live, pHold: heuristic.pHold });

  const signal = combineSignals(heuristic.signal, value.signal);
  const reasons = [...heuristic.reasons];
  if (value.reason) reasons.push(value.reason);

  return {
    signal,
    label: signalLabel(signal),
    reasons,
    estimatedCashoutClp: value.estimatedCashoutClp,
    holdEvClp: value.holdEvClp,
    liveOdds: live,
    pHold: heuristic.pHold,
    score: hs != null && as_ != null ? `${hs}-${as_}` : null,
    minute: min,
  };
}

function isFinished(status) {
  const s = String(status || "").toLowerCase();
  return ["finished", "ft", "aet", "pen", "ended"].includes(s);
}

function heuristicAdvice({ pickId, market, selection, hs, as_, min, finished, stats }) {
  const reasons = [];
  if (hs == null || as_ == null) {
    return { signal: "borderline", pHold: 0.5, reasons: ["Sin marcador aún."] };
  }
  if (finished) {
    const won = selectionWinning({ pickId, market, selection, hs, as_ });
    return {
      signal: won === true ? "mantener" : won === false ? "cashout" : "borderline",
      pHold: won === true ? 1 : won === false ? 0 : 0.5,
      reasons: [won === true ? "Partido terminado: pick ganada." : won === false ? "Partido terminado: pick perdida." : "Partido terminado."],
    };
  }

  const total = hs + as_;
  const mid = min ?? 45;
  const xgH = num(stats?.xg?.[0]);
  const xgA = num(stats?.xg?.[1]);
  const shotsOnH = num(stats?.shotsOn?.[0]);
  const shotsOnA = num(stats?.shotsOn?.[1]);
  const pressureAway = (xgA ?? 0) + (shotsOnA ?? 0) * 0.15;
  const pressureHome = (xgH ?? 0) + (shotsOnH ?? 0) * 0.15;

  const id = String(pickId || "");
  let signal = "borderline";
  let pHold = 0.5;

  if (id === "ou_under_2_5" || /under\s*2\.5/i.test(`${market} ${selection}`)) {
    if (total >= 3) {
      signal = "cashout";
      pHold = 0;
      reasons.push("Ya van 3+ goles: Under 2.5 perdido.");
    } else if (total === 2 && mid >= 55) {
      signal = "cashout";
      pHold = 0.18;
      reasons.push("2-0/1-1/0-2 pasado el minuto 55: riesgo alto de un tercero.");
    } else if (total <= 1 && mid >= 70) {
      signal = "mantener";
      pHold = total === 0 ? 0.82 : 0.68;
      reasons.push("Pocos goles y poco tiempo: conviene mantener el Under.");
    } else if (total === 0 && mid >= 55) {
      signal = "mantener";
      pHold = 0.72;
      reasons.push("0-0 avanzado favorece el Under.");
    } else {
      signal = "borderline";
      pHold = total === 0 ? 0.55 : total === 1 ? 0.45 : 0.3;
      reasons.push("Under aún vivo; el partido está abierto.");
    }
  } else if (id === "ou_over_2_5" || /over\s*2\.5/i.test(`${market} ${selection}`)) {
    if (total >= 3) {
      signal = "mantener";
      pHold = 1;
      reasons.push("Over 2.5 ya asegurado.");
    } else if (total <= 1 && mid >= 75) {
      signal = "cashout";
      pHold = 0.15;
      reasons.push("Poco tiempo y pocos goles para el Over.");
    } else if (total === 2 && mid >= 60) {
      signal = "mantener";
      pHold = 0.62;
      reasons.push("2 goles con tiempo: Over razonable de mantener.");
    } else {
      signal = "borderline";
      pHold = 0.4 + Math.min(0.25, total * 0.12);
      reasons.push("Over aún no decidido.");
    }
  } else if (id.startsWith("dc_") || /doble oportunidad/i.test(market || "")) {
    const side = id === "dc_1x" || /local o empate/i.test(selection || "") ? "1x" : id === "dc_x2" || /visita o empate/i.test(selection || "") ? "x2" : "12";
    const ok = dcOk(side, hs, as_);
    if (ok) {
      signal = mid >= 70 ? "mantener" : "borderline";
      pHold = mid >= 70 ? 0.78 : 0.6;
      reasons.push("Doble oportunidad va ganando el camino.");
      if (side === "1x" && pressureAway > pressureHome + 0.6) {
        signal = "borderline";
        pHold = 0.48;
        reasons.push("La visita genera más peligro (xG/tiros).");
      }
    } else {
      signal = mid >= 60 ? "cashout" : "borderline";
      pHold = mid >= 60 ? 0.22 : 0.35;
      reasons.push("Doble oportunidad va perdiendo el camino.");
    }
  } else if (id.startsWith("1x2_") || /1x2|ganador/i.test(market || "")) {
    const want = id === "1x2_home" || /local/i.test(selection || "") ? "H" : id === "1x2_away" || /visita|away/i.test(selection || "") ? "A" : "D";
    const lead = hs === as_ ? "D" : hs > as_ ? "H" : "A";
    if (want === lead) {
      const margin = Math.abs(hs - as_);
      signal = margin >= 2 || mid >= 75 ? "mantener" : "borderline";
      pHold = margin >= 2 ? 0.85 : mid >= 75 ? 0.72 : 0.58;
      reasons.push("Tu selección va adelante o empatada según el pick.");
    } else {
      signal = mid >= 55 ? "cashout" : "borderline";
      pHold = mid >= 70 ? 0.18 : 0.32;
      reasons.push("El marcador no favorece tu 1X2.");
    }
  } else if (id.startsWith("btts_")) {
    const both = hs > 0 && as_ > 0;
    if (id === "btts_yes" || /ambos.*sí|yes/i.test(`${selection}`)) {
      if (both) {
        signal = "mantener";
        pHold = 1;
        reasons.push("BTTS Sí ya cumplido.");
      } else if (mid >= 70 && total === 0) {
        signal = "cashout";
        pHold = 0.2;
        reasons.push("0-0 tarde: BTTS Sí muy difícil.");
      } else {
        signal = "borderline";
        pHold = 0.42;
        reasons.push("BTTS Sí pendiente.");
      }
    } else {
      if (both) {
        signal = "cashout";
        pHold = 0;
        reasons.push("BTTS No perdido.");
      } else if (mid >= 70 && (hs === 0 || as_ === 0)) {
        signal = "mantener";
        pHold = 0.7;
        reasons.push("Un equipo sigue en 0: BTTS No razonable.");
      } else {
        signal = "borderline";
        pHold = 0.5;
        reasons.push("BTTS No aún vivo.");
      }
    }
  } else {
    reasons.push("Mercado sin regla específica; usa cuotas live si hay.");
    pHold = 0.5;
    signal = "borderline";
  }

  return { signal, pHold, reasons };
}

function dcOk(side, hs, as_) {
  if (side === "1x") return hs >= as_;
  if (side === "x2") return as_ >= hs;
  return hs !== as_; // 12
}

function selectionWinning({ pickId, hs, as_ }) {
  const id = String(pickId || "");
  const total = hs + as_;
  if (id === "ou_under_2_5") return total <= 2;
  if (id === "ou_over_2_5") return total >= 3;
  if (id === "1x2_home") return hs > as_;
  if (id === "1x2_draw") return hs === as_;
  if (id === "1x2_away") return as_ > hs;
  if (id === "dc_1x") return hs >= as_;
  if (id === "dc_x2") return as_ >= hs;
  if (id === "dc_12") return hs !== as_;
  if (id === "btts_yes") return hs > 0 && as_ > 0;
  if (id === "btts_no") return hs === 0 || as_ === 0;
  return null;
}

function liveOddsAdvice({ odds, stake, liveOdds, pHold }) {
  if (!odds || odds <= 1 || !stake) {
    return { signal: "borderline", estimatedCashoutClp: null, holdEvClp: null, reason: null };
  }
  if (!liveOdds || liveOdds <= 1) {
    const holdEv = Math.round(stake * pHold * odds - stake);
    return {
      signal: "borderline",
      estimatedCashoutClp: null,
      holdEvClp: holdEv,
      reason: "Sin cuota live de la selección; solo heurística.",
    };
  }

  // Cashout estimado ≈ stake * (entry / live) acotado a [0, stake*(odds-1)+stake]
  const rawCash = stake * (odds / liveOdds);
  const maxPayout = stake * odds;
  const estimatedCashoutClp = Math.round(Math.max(0, Math.min(maxPayout, rawCash)));
  const holdEvClp = Math.round(stake * pHold * odds - stake);
  const cashProfit = estimatedCashoutClp - stake;

  let signal = "borderline";
  let reason = `Cashout est. ${estimatedCashoutClp} CLP vs EV mantener ${holdEvClp} CLP (cuota live ${liveOdds}).`;
  if (holdEvClp > cashProfit + Math.max(30, stake * 0.08)) {
    signal = "mantener";
    reason = `Mantener: EV (${holdEvClp}) supera cashout est. (${estimatedCashoutClp - stake} neto).`;
  } else if (cashProfit > holdEvClp + Math.max(30, stake * 0.08)) {
    signal = "cashout";
    reason = `Cashout: oferta est. (${estimatedCashoutClp}) mejora el EV de mantener (${holdEvClp}).`;
  } else {
    reason = `Borderline: cashout est. ${estimatedCashoutClp} ≈ EV mantener ${holdEvClp}.`;
  }
  return { signal, estimatedCashoutClp, holdEvClp, reason };
}

function combineSignals(a, b) {
  if (a === "cashout" && b === "cashout") return "cashout";
  if (a === "mantener" && b === "mantener") return "mantener";
  if (a === "cashout" || b === "cashout") {
    // si uno dice cashout y el otro no es mantener fuerte → cashout
    if (a === "mantener" || b === "mantener") return "borderline";
    return "cashout";
  }
  if (a === "mantener" || b === "mantener") return "mantener";
  return "borderline";
}

function signalLabel(signal) {
  if (signal === "cashout") return "Cashout";
  if (signal === "mantener") return "Mantener";
  return "Borderline";
}

function num(v) {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}
