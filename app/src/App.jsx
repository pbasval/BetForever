import { NavLink, Route, Routes } from "react-router-dom";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  advantagePct,
  boardLabel,
  buildCopyText,
  chileDate,
  chileDateOffset,
  dataBase,
  describePick,
  detectRepo,
  formatKickoff,
  getJson,
  githubBranch,
  marketLabel,
  moneyCLP,
  moneyUSD,
  statusLabel,
} from "./lib.js";
import { dispatchWorkflow, putJsonFile, waitForWorkflow } from "./github.js";
import { adviseCashout } from "./cashout.js";
import {
  fetchLiveBundle,
  getBsdToken,
  livePriceForPick,
  resolveBsdEventId,
  setBsdToken,
} from "./bsd.js";
import { SCOPE_LEAGUES } from "./scope.js";

const BOARD_OFFSETS = [0, 1, 2];
const WF_ANALYZE = "daily-analyze.yml";
const WF_SETTLE = "settle.yml";
const WF_LEARN = "weekly-learn.yml";
const WF_LIVE = "live-sample.yml";

function useStore() {
  const [repo, setRepo] = useState(detectRepo);
  const [token, setToken] = useState(() => localStorage.getItem("bf_pat") || "");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [config, setConfig] = useState(null);
  const [boards, setBoards] = useState({});
  const [ledger, setLedger] = useState({ entries: [] });
  const [bets, setBets] = useState({ entries: [] });
  const [teams, setTeams] = useState({ teams: {} });
  const [playbook, setPlaybook] = useState({ rules: [], biases: [] });
  const [calibration, setCalibration] = useState({ by_market: {} });
  const [usage, setUsage] = useState({ by_day: {}, by_month: {}, calls: [] });
  const [coupons, setCoupons] = useState([]);
  const [liveSample, setLiveSample] = useState(null);
  const [job, setJob] = useState(null);
  const base = dataBase(repo);
  const today = chileDate();
  const boardDates = BOARD_OFFSETS.map((n) => chileDateOffset(n));

  const load = useCallback(async () => {
    setLoading(true);
    setErr("");
    try {
      const [cfg, man, led, pb, cal, usg, betsFile, teamsFile, liveFile] = await Promise.all([
        getJson(`${base}/config.json`),
        getJson(`${base}/manifest.json`).catch(() => ({ coupons: [] })),
        getJson(`${base}/learning/ledger.json`).catch(() => ({ entries: [] })),
        getJson(`${base}/learning/playbook.json`).catch(() => ({ rules: [] })),
        getJson(`${base}/learning/calibration.json`).catch(() => ({ by_market: {} })),
        getJson(`${base}/usage/summary.json`).catch(() => ({ by_day: {}, by_month: {}, calls: [] })),
        getJson(`${base}/learning/bets.json`).catch(() => ({ entries: [] })),
        getJson(`${base}/learning/teams.json`).catch(() => ({ teams: {} })),
        getJson(`${base}/coupons/live_sample.json`).catch(() => null),
      ]);
      setConfig(cfg);
      setLedger(led);
      setPlaybook(pb);
      setCalibration(cal);
      setUsage(usg);
      setBets(betsFile);
      setTeams(teamsFile);
      setLiveSample(liveFile);

      const nextBoards = {};
      await Promise.all(
        boardDates.map(async (d) => {
          try {
            nextBoards[d] = await getJson(`${base}/coupons/${d}.json`);
          } catch {
            nextBoards[d] = null;
          }
        })
      );
      setBoards(nextBoards);

      const dates = [...(man.coupons || [])].reverse();
      const hist = [];
      for (const d of dates.slice(0, 40)) {
        try {
          hist.push(await getJson(`${base}/coupons/${d}.json`));
        } catch {
          /* skip */
        }
      }
      setCoupons(hist);
    } catch (e) {
      setErr(e.message || String(e));
    } finally {
      setLoading(false);
    }
  }, [base, today]);

  useEffect(() => {
    load();
  }, [load]);

  const saveConfig = async (next, message = "admin: actualizar config") => {
    if (!token || !repo) throw new Error("Configura repo y PAT en Sistema.");
    await putJsonFile({ repo, token, path: "data/config.json", content: next, message, branch: githubBranch() });
    setConfig(next);
  };

  const saveBets = async (next, message = "admin: historial de apuestas") => {
    if (!token || !repo) throw new Error("Configura repo y PAT en Sistema.");
    const payload = { ...next, updated_at: new Date().toISOString() };
    await putJsonFile({
      repo,
      token,
      path: "data/learning/bets.json",
      content: payload,
      message,
      branch: githubBranch(),
    });
    setBets(payload);
  };

  const saveCoupon = async (next, message = "admin: actualizar cupón") => {
    if (!token || !repo) throw new Error("Configura repo y PAT en Sistema.");
    await putJsonFile({
      repo,
      token,
      path: `data/coupons/${next.date}.json`,
      content: next,
      message,
      branch: githubBranch(),
    });
    setBoards((prev) => ({ ...prev, [next.date]: next }));
    setCoupons((prev) => {
      const idx = prev.findIndex((c) => c.date === next.date);
      if (idx < 0) return [next, ...prev];
      return prev.map((c) => (c.date === next.date ? next : c));
    });
  };

  const recordBet = async (pick, couponDate) => {
    const entry = {
      id: `${couponDate}-${pick.match_id || pick.id}-${pick.id}`,
      date: couponDate,
      recorded_at: new Date().toISOString(),
      home: pick.home,
      away: pick.away,
      league: pick.league,
      kickoff_chile: pick.kickoff_chile,
      match_id: pick.match_id,
      bsd_event_id: pick.bsd_event_id || null,
      market: pick.market,
      selection: pick.selection,
      pick_id: pick.id,
      odds: pick.odds,
      stake_clp: pick.stake_clp,
      status: "colocada",
      outcome: null,
    };
    const entries = [...(bets.entries || [])];
    if (entries.some((e) => e.id === entry.id)) return;
    entries.unshift(entry);
    await saveBets({ entries: entries.slice(0, 500) }, `admin: apuesta ${pick.home} vs ${pick.away}`);
  };

  const runWorkflow = async (workflow, label, inputs) => {
    if (!token || !repo) throw new Error("Configura repo y PAT en Sistema (Contents + Actions).");
    const sinceIso = new Date().toISOString();
    setJob({ label, status: "queued", detail: "Disparando GitHub Actions…" });
    await dispatchWorkflow({
      repo,
      token,
      workflow,
      ref: githubBranch(),
      inputs,
    });
    setJob({ label, status: "in_progress", detail: "Workflow en curso… (puede tardar varios minutos)" });
    const run = await waitForWorkflow({ repo, token, workflow, sinceIso });
    if (!run) {
      setJob({
        label,
        status: "unknown",
        detail: "No se confirmó el run. Revisa Actions en GitHub y pulsa Actualizar vista.",
      });
      return null;
    }
    const ok = run.conclusion === "success";
    setJob({
      label,
      status: ok ? "success" : "failure",
      detail: ok ? "Listo. Recargando datos…" : `Terminó con: ${run.conclusion || run.status}`,
      url: run.html_url,
    });
    if (ok) await load();
    return run;
  };

  return {
    repo,
    setRepo,
    token,
    setToken,
    err,
    loading,
    config,
    boards,
    boardDates,
    ledger,
    bets,
    teams,
    playbook,
    calibration,
    usage,
    coupons,
    liveSample,
    today,
    job,
    setJob,
    load,
    saveConfig,
    saveCoupon,
    recordBet,
    runWorkflow,
  };
}

export default function App() {
  const store = useStore();
  return (
    <div className="shell">
      <aside className="side">
        <div className="brand">
          <strong>BETFOREVER</strong>
          <span>Sugerencias Chile</span>
        </div>
        <nav>
          <NavLink to="/" end>
            Sugerencias
          </NavLink>
          <NavLink to="/en-vivo">En vivo</NavLink>
          <NavLink to="/apuestas">Mis apuestas</NavLink>
          <NavLink to="/historial">Historial</NavLink>
          <NavLink to="/mas">Más</NavLink>
        </nav>
      </aside>
      <main>
        {store.loading && <p className="lead">Cargando datos…</p>}
        {store.err && <p className="warn">{store.err}</p>}
        <Routes>
          <Route path="/" element={<Sugerencias store={store} />} />
          <Route path="/en-vivo" element={<EnVivo store={store} />} />
          <Route path="/apuestas" element={<MisApuestas store={store} />} />
          <Route path="/historial" element={<Historial store={store} />} />
          <Route path="/mas" element={<Mas />} />
          <Route path="/rendimiento" element={<Rendimiento store={store} />} />
          <Route path="/aprendizaje" element={<Aprendizaje store={store} />} />
          <Route path="/costos" element={<Costos store={store} />} />
          <Route path="/sistema" element={<Sistema store={store} />} />
        </Routes>
      </main>
    </div>
  );
}

function Mas() {
  return (
    <>
      <div className="page-head">
        <h1>Más</h1>
        <p className="lead">Métricas y operación. Para el día a día basta con Sugerencias.</p>
      </div>
      <div className="more-grid">
        <NavLink className="card more-link" to="/rendimiento">
          <strong>Rendimiento</strong>
          <span>Capital, yield y liquidaciones</span>
        </NavLink>
        <NavLink className="card more-link" to="/aprendizaje">
          <strong>Aprendizaje</strong>
          <span>Playbook y stats de equipos</span>
        </NavLink>
        <NavLink className="card more-link" to="/costos">
          <strong>Costos</strong>
          <span>Uso de IA en USD</span>
        </NavLink>
        <NavLink className="card more-link" to="/sistema">
          <strong>Sistema</strong>
          <span>PAT, pausa, forzar análisis</span>
        </NavLink>
      </div>
    </>
  );
}

function PickCard({ pick, onPlaced, onSkip }) {
  const slip = buildCopyText(pick);
  const adv = advantagePct(pick);
  const kickoff = formatKickoff(pick.kickoff_chile);
  const conservadora = pick.relaxed || pick.conservadora;
  const isParlay = pick.type === "parlay" || Boolean(pick.legs?.length);
  const canAct = Boolean(onPlaced || onSkip);
  const matchTitle = isParlay
    ? pick.parlay_kind === "same_match"
      ? `${pick.home} vs ${pick.away}`
      : `Combinada · ${(pick.legs || []).length} partidos`
    : `${pick.home} vs ${pick.away}`;
  return (
    <article className={`card pick${isParlay ? " pick-parlay" : ""}`}>
      <div className="pick-top">
        <div>
          <div className="pick-match">{matchTitle}</div>
          <div className="pick-meta">
            {isParlay && (
              <span className="badge accent">
                {pick.parlay_kind === "same_match" ? "Combinada mismo partido" : "Combinada multi"}
              </span>
            )}
            {pick.live && <span className="badge accent">En vivo</span>}
            {pick.league && !isParlay && <span className="badge">{pick.league}</span>}
            {isParlay && pick.parlay_kind === "same_match" && pick.league && (
              <span className="badge">{pick.league}</span>
            )}
            {kickoff && <span className="badge">{kickoff}</span>}
            {conservadora && <span className="badge accent">Conservadora</span>}
          </div>
        </div>
        <span className={`badge ${pick.status === "colocada" || pick.status === "ganada" ? "ok" : "accent"}`}>
          {statusLabel(pick.status)}
        </span>
      </div>

      <p className="pick-instruction">{describePick(pick)}</p>
      {!isParlay && (
        <p className="hint" style={{ marginTop: "-0.35rem" }}>
          Mercado: {marketLabel(pick)}
        </p>
      )}

      {isParlay && (
        <ul className="parlay-legs">
          {(pick.legs || []).map((leg, i) => (
            <li key={`${leg.match_id}-${leg.id}-${i}`}>
              <strong>
                {leg.home} vs {leg.away}
              </strong>
              <span>
                {marketLabel(leg) || `${leg.market}: ${leg.selection}`} · cuota {leg.odds}
              </span>
            </li>
          ))}
        </ul>
      )}

      <div className="pick-strip">
        <div className="cell">
          <span className="lbl">Cuota</span>
          <span className="val">{pick.odds}</span>
        </div>
        <div className="cell">
          <span className="lbl">Apostar</span>
          <span className="val">{moneyCLP(pick.stake_clp)}</span>
        </div>
        <div className="cell">
          <span className="lbl">Ventaja estimada</span>
          <span className="val">{adv != null ? `${adv}%` : "—"}</span>
        </div>
      </div>
      {conservadora && (
        <p className="advantage-note">
          Sugerencia conservadora: el edge es bajo o está bajo el umbral estricto. Usala con más cautela.
        </p>
      )}
      {adv != null && !conservadora && (
        <p className="advantage-note">El modelo ve más probabilidad de acierto de la que implica la cuota.</p>
      )}

      {pick.rationale && <p className="pick-why">{pick.rationale}</p>}

      <div className="slip">
        <span className="lbl">Para buscar en la casa</span>
        <div className="text">{slip}</div>
      </div>

      <div className="actions">
        <button className="ghost" type="button" onClick={() => navigator.clipboard.writeText(slip)}>
          Copiar
        </button>
        {canAct && onPlaced && (
          <button type="button" onClick={onPlaced}>
            Ya la aposté
          </button>
        )}
        {canAct && onSkip && (
          <button className="ghost" type="button" onClick={onSkip}>
            Omitir
          </button>
        )}
      </div>
    </article>
  );
}

function ScopePicker({ config, saveConfig, disabled }) {
  const selected = new Set(config?.scope_leagues || []);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const toggle = async (id) => {
    if (!config || busy || disabled) return;
    const nextIds = selected.has(id)
      ? (config.scope_leagues || []).filter((x) => x !== id)
      : [...(config.scope_leagues || []), id];
    setBusy(true);
    setMsg("");
    try {
      await saveConfig({ ...config, scope_leagues: nextIds }, "admin: actualizar alcance de ligas");
      setMsg(nextIds.length ? `Alcance: ${nextIds.length} ligas` : "Alcance: todas las ligas curadas");
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card scope-card">
      <h2>Alcance de ligas</h2>
      <p className="hint">
        Elegí ligas para acotar la búsqueda (menos tiempo y costo). Vacío = todas las curadas. Guardá y después
        forzá análisis o esperá el job automático.
      </p>
      <div className="scope-grid">
        {SCOPE_LEAGUES.map((lg) => {
          const on = selected.has(lg.id);
          return (
            <button
              key={lg.id}
              type="button"
              className={`scope-chip${on ? " on" : ""}`}
              disabled={busy || disabled}
              aria-pressed={on}
              onClick={() => toggle(lg.id)}
            >
              {lg.label}
            </button>
          );
        })}
      </div>
      {msg && <p className="hint">{msg}</p>}
    </div>
  );
}

function Sugerencias({ store }) {
  const { boards, boardDates, saveCoupon, recordBet, load, loading, config, saveConfig, liveSample, token } =
    store;
  const [activeDate, setActiveDate] = useState(boardDates[0]);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!boardDates.includes(activeDate)) {
      setActiveDate(boardDates[0]);
    }
  }, [activeDate, boardDates]);

  const coupon = boards[activeDate] || null;
  const activeOffset = boardDates.indexOf(activeDate);

  const nextPick = (() => {
    for (let i = 1; i < boardDates.length; i++) {
      const c = boards[boardDates[i]];
      const p = (c?.picks || [])[0];
      if (p) return { date: boardDates[i], offset: i, pick: p, coupon: c };
    }
    return null;
  })();

  const setPick = async (i, patch) => {
    if (!coupon) return;
    const nextPickRow = { ...coupon.picks[i], ...patch };
    const next = { ...coupon, picks: coupon.picks.map((p, idx) => (idx === i ? nextPickRow : p)) };
    try {
      await saveCoupon(next, `admin: pick ${patch.status || "update"}`);
      if (patch.status === "colocada" || patch.placed) {
        await recordBet(nextPickRow, coupon.date);
      }
      setMsg("Guardado.");
    } catch (e) {
      setMsg(e.message);
    }
  };

  const refreshView = async () => {
    try {
      await load();
      setMsg("Vista actualizada.");
    } catch (e) {
      setMsg(e.message || "No se pudo actualizar.");
    }
  };

  const emptyToday =
    coupon && (!coupon.picks || coupon.picks.length === 0) && activeOffset === 0;
  const showAnticipated = Boolean(emptyToday && nextPick);

  return (
    <>
      <div className="page-head">
        <h1>Sugerencias</h1>
        <p className="lead">
          Elegí el alcance de ligas, mirá simples y combinadas, apostá a mano y marcá aquí si querés.
        </p>
        <div className="actions" style={{ marginTop: "0.65rem" }}>
          <button className="ghost" type="button" disabled={loading} onClick={refreshView}>
            {loading ? "Recargando…" : "Actualizar vista"}
          </button>
        </div>
        <p className="hint">Recarga datos publicados (no genera cupones nuevos).</p>
      </div>
      {msg && <p className="lead">{msg}</p>}

      <ScopePicker config={config} saveConfig={saveConfig} disabled={!token} />

      {liveSample?.live && (
        <div className="card live-sample-card">
          <h2>Muestra en vivo</h2>
          {(liveSample.warnings || []).slice(0, 2).map((w) => (
            <p key={w} className="hint">
              {w}
            </p>
          ))}
          {liveSample.candidate && (
            <p className="lead">
              {liveSample.candidate.home} vs {liveSample.candidate.away}
              {liveSample.candidate.minute != null ? ` · min ${liveSample.candidate.minute}` : ""}
              {liveSample.candidate.home_score != null
                ? ` · ${liveSample.candidate.home_score}-${liveSample.candidate.away_score}`
                : ""}
            </p>
          )}
          {(liveSample.picks || []).map((p, i) => (
            <PickCard key={`live-${p.id}-${i}`} pick={p} />
          ))}
          {(!liveSample.picks || liveSample.picks.length === 0) && (
            <p className="hint">Sin picks en la muestra aún. Dispará «Muestra en vivo» en Sistema.</p>
          )}
        </div>
      )}

      <div className="day-tabs" role="tablist" aria-label="Día del cupón">
        {BOARD_OFFSETS.map((offset) => {
          const d = boardDates[offset];
          const board = boards[d];
          let n = board?.picks?.length || 0;
          if (offset === 0 && n === 0 && nextPick) n = 1;
          const active = d === activeDate;
          return (
            <button
              key={d}
              type="button"
              role="tab"
              aria-selected={active}
              className={`day-tab${active ? " active" : ""}`}
              onClick={() => {
                setActiveDate(d);
                setMsg("");
              }}
            >
              <span className="day-tab-label">{boardLabel(offset)}</span>
              <span className="day-tab-date">{d}</span>
              <span className="day-tab-count">{n ? `${n} pick${n === 1 ? "" : "s"}` : "sin picks"}</span>
            </button>
          );
        })}
      </div>

      {!coupon ? (
        <div className="card empty-card">
          Aún no hay cupón para {boardLabel(activeOffset)} ({activeDate}). Se genera automáticamente; si tarda, revisá{" "}
          <NavLink to="/sistema">Sistema</NavLink>.
        </div>
      ) : (
        <>
          <div className="meta" style={{ marginBottom: "0.85rem" }}>
            <span className={`badge ${coupon.status === "ok" || showAnticipated ? "ok" : "accent"}`}>
              {showAnticipated ? "Anticipada" : statusLabel(coupon.status)}
            </span>
            {coupon.kill_switch && <span className="badge">Pausado</span>}
          </div>
          {coupon.kill_switch_reason && <p className="warn">{coupon.kill_switch_reason}</p>}
          {(coupon.warnings || [])
            .filter((w) => !String(w).includes("conservadora"))
            .filter((w) => !(showAnticipated && String(w).includes("Cupón vacío")))
            .slice(0, 3)
            .map((w) => (
              <p key={w} className="warn">
                {w}
              </p>
            ))}

          {(!coupon.picks || coupon.picks.length === 0) && !showAnticipated && (
            <div className="card empty-card">
              {boardLabel(activeOffset)} no tiene propuestas
              {emptyToday ? " por ahora." : "."} No apostar también es válido.
            </div>
          )}

          {showAnticipated && (
            <div className="next-up">
              <div className="page-head" style={{ marginBottom: "0.6rem" }}>
                <h2>Anticipada · {boardLabel(nextPick.offset)}</h2>
                <p className="lead">
                  Sin propuestas con kickoff futuro hoy; mostramos 1 pick de {nextPick.date}.
                </p>
              </div>
              <PickCard pick={nextPick.pick} />
              <button type="button" className="ghost" onClick={() => setActiveDate(nextPick.date)}>
                Ver cupón de {boardLabel(nextPick.offset)}
              </button>
            </div>
          )}

          {(coupon.picks || []).map((p, i) => (
            <PickCard
              key={`${p.match_id}-${i}`}
              pick={p}
              onPlaced={() => setPick(i, { status: "colocada", placed: true })}
              onSkip={() => setPick(i, { status: "omitida" })}
            />
          ))}

          <p className="footnote">
            {coupon.note ||
              "Cupón de referencia para casas chilenas. Coloca la apuesta a mano y márcala aquí cuando la hayas puesto."}
          </p>
        </>
      )}
    </>
  );
}

function Sistema({ store }) {
  const {
    config,
    repo,
    setRepo,
    token,
    setToken,
    saveConfig,
    runWorkflow,
    load,
    loading,
    job,
    setJob,
  } = store;
  const [form, setForm] = useState(config || {});
  const [msg, setMsg] = useState("");
  const [bsdToken, setBsdTokenState] = useState(() => getBsdToken());
  const busy = job && (job.status === "queued" || job.status === "in_progress");

  useEffect(() => setForm(config || {}), [config]);

  const persistLocal = () => {
    localStorage.setItem("bf_pat", token);
    localStorage.setItem("bf_repo", repo);
    setBsdToken(bsdToken.trim());
    setMsg("Credenciales guardadas solo en este navegador.");
  };

  const pause = async (on) => {
    try {
      await saveConfig(
        {
          ...config,
          kill_switch: on,
          kill_switch_reason: on ? "Pausa manual desde Sistema." : "",
        },
        on ? "admin: activar kill switch" : "admin: reactivar sistema"
      );
      setMsg(on ? "Nuevas sugerencias en pausa." : "Sistema reactivado.");
    } catch (e) {
      setMsg(e.message);
    }
  };

  const run = async (fn, label) => {
    try {
      setMsg("");
      const result = await fn();
      if (result == null) {
        setMsg(`${label}: no confirmado. Revisá Actions y pulsá Actualizar vista.`);
        return;
      }
      if (result?.conclusion && result.conclusion !== "success") {
        setMsg(`${label}: falló (${result.conclusion}).`);
        return;
      }
      setMsg(`${label}: listo.`);
    } catch (e) {
      setMsg(e.message);
      setJob({ label, status: "failure", detail: e.message });
    }
  };

  const save = async (e) => {
    e.preventDefault();
    try {
      const next = {
        ...config,
        ...form,
        bankroll_clp: Number(form.bankroll_clp),
        kelly_fraction: Number(form.kelly_fraction),
        max_stake_pct: Number(form.max_stake_pct),
        max_daily_exposure_pct: Number(form.max_daily_exposure_pct),
        edge_threshold: Number(form.edge_threshold),
        min_stake_clp: Number(form.min_stake_clp),
        daily_budget_usd: Number(form.daily_budget_usd),
      };
      await saveConfig(next, "admin: actualizar bankroll y parámetros");
      setMsg("Configuración guardada.");
    } catch (err) {
      setMsg(err.message);
    }
  };

  const field = (key, label, hint) => (
    <label style={{ display: "block", marginBottom: "0.85rem" }}>
      {label}
      {hint && (
        <span className="hint" style={{ display: "block" }}>
          {hint}
        </span>
      )}
      <input value={form[key] ?? ""} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </label>
  );

  return (
    <>
      <div className="page-head">
        <h1>Sistema</h1>
        <p className="lead">
          Operación y credenciales. En el día a día no hace falta tocar nada: los jobs corren solos.
        </p>
        <p>
          <NavLink to="/mas">← Volver a Más</NavLink>
        </p>
      </div>

      {config?.kill_switch && (
        <p className="warn">Pausado: {config.kill_switch_reason || "kill switch activo"}</p>
      )}

      <div className="card" style={{ marginBottom: "1rem" }}>
        <h2>Operación</h2>
        <div className="ops-list">
          <div className="ops-item">
            <div>
              <strong>Forzar análisis ahora</strong>
              <p className="hint">Solo si los cupones están viejos. Usa el alcance de ligas guardado. Normalmente ~7:00 y ~12:00 Chile.</p>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => run(() => runWorkflow(WF_ANALYZE, "Análisis", {}), "Análisis")}
            >
              Ejecutar
            </button>
          </div>
          <div className="ops-item">
            <div>
              <strong>Muestra en vivo</strong>
              <p className="hint">
                Elige un partido en curso de tus ligas y genera oportunidades (simple + combinada mismo partido).
              </p>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => run(() => runWorkflow(WF_LIVE, "Muestra en vivo", {}), "Muestra en vivo")}
            >
              Ejecutar
            </button>
          </div>
          <div className="ops-item">
            <div>
              <strong>Liquidar ahora</strong>
              <p className="hint">Cierra apuestas terminadas. Normalmente corre de noche (~23:30 Chile).</p>
            </div>
            <button
              type="button"
              className="ghost"
              disabled={busy}
              onClick={() => run(() => runWorkflow(WF_SETTLE, "Liquidar", {}), "Liquidar")}
            >
              Ejecutar
            </button>
          </div>
          <div className="ops-item">
            <div>
              <strong>Entrenar / aprender</strong>
              <p className="hint">Mejora el modelo con la semana pasada. Corre los domingos ~8:00 Chile.</p>
            </div>
            <button
              type="button"
              className="ghost"
              disabled={busy}
              onClick={() => run(() => runWorkflow(WF_LEARN, "Entrenar", {}), "Entrenar")}
            >
              Ejecutar
            </button>
          </div>
          <div className="ops-item">
            <div>
              <strong>Pausar / Reactivar</strong>
              <p className="hint">Deja de generar nuevas sugerencias (emergencia).</p>
            </div>
            <div className="actions">
              <button type="button" className="ghost" onClick={() => pause(true)}>
                Pausar
              </button>
              <button type="button" className="ghost" onClick={() => pause(false)}>
                Reactivar
              </button>
            </div>
          </div>
          <div className="ops-item">
            <div>
              <strong>Actualizar vista</strong>
              <p className="hint">Recarga los JSON publicados sin lanzar Actions.</p>
            </div>
            <button
              type="button"
              className="ghost"
              disabled={busy || loading}
              onClick={async () => {
                await load();
                setMsg("Vista actualizada.");
              }}
            >
              {loading ? "Recargando…" : "Recargar"}
            </button>
          </div>
        </div>
        {job && (
          <p className={job.status === "failure" ? "warn" : "lead"}>
            {job.label}: {job.detail}
            {job.url ? (
              <>
                {" "}
                <a href={job.url} target="_blank" rel="noreferrer">
                  ver run
                </a>
              </>
            ) : null}
          </p>
        )}
        {msg && <p className="lead">{msg}</p>}
      </div>

      <div className="card">
        <h2>Conexión GitHub</h2>
        <p className="lead">
          El token no se sube al repositorio. PAT fine-grained con <strong>Contents</strong> y{" "}
          <strong>Actions</strong> (lectura/escritura) para marcar apuestas y forzar jobs.
        </p>
        <label>
          GitHub owner/repo
          <input value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="usuario/BetForever" />
        </label>
        <label style={{ display: "block", marginTop: "0.7rem" }}>
          Personal Access Token
          <input
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="github_pat_…"
          />
        </label>
        <label style={{ display: "block", marginTop: "0.7rem" }}>
          Token BSD (En vivo + cuotas)
          <span className="hint" style={{ display: "block" }}>
            Gratis en sports.bzzoiro.com — se usa en el navegador para marcador, stats y cashout.
          </span>
          <input
            type="password"
            value={bsdToken}
            onChange={(e) => setBsdTokenState(e.target.value)}
            placeholder="Token BSD…"
          />
        </label>
        <div className="actions" style={{ marginTop: "0.8rem" }}>
          <button type="button" onClick={persistLocal}>
            Guardar credenciales locales
          </button>
        </div>
      </div>

      <form className="card" style={{ marginTop: "1rem" }} onSubmit={save}>
        <h2>Parámetros</h2>
        {field("bankroll_clp", "Capital (CLP)", "Dinero total con el que calculamos los montos.")}
        {field("kelly_fraction", "Fracción de apuesta (0.25 = cuarto)", "Qué tan agresivo es el tamaño.")}
        {field("max_stake_pct", "Tope por apuesta (0.03 = 3%)")}
        {field("max_daily_exposure_pct", "Tope de exposición diaria")}
        {field(
          "edge_threshold",
          "Umbral mínimo de ventaja (0.015 = 1.5%)",
          "Debajo de esto las sugerencias salen marcadas como conservadoras."
        )}
        {field("min_stake_clp", "Monto mínimo (CLP)")}
        {field("daily_budget_usd", "Presupuesto diario de análisis (USD)")}
        <div className="actions">
          <button type="submit">Guardar</button>
        </div>
      </form>
    </>
  );
}

function Rendimiento({ store }) {
  const { config, ledger, calibration, coupons } = store;
  const entries = ledger.entries || [];
  const pnl = entries.reduce((a, e) => a + (e.delta_clp || 0), 0);
  const placed = coupons.flatMap((c) =>
    (c.picks || []).filter((p) => p.placed || ["ganada", "perdida", "nula"].includes(p.status))
  );
  const won = placed.filter((p) => p.outcome === "ganada" || p.status === "ganada").length;
  return (
    <>
      <div className="page-head">
        <h1>Rendimiento</h1>
        <p className="lead">Cómo va el capital y las apuestas que ya se liquidaron.</p>
        <p>
          <NavLink to="/mas">← Volver a Más</NavLink>
        </p>
      </div>
      <div className="row">
        <div className="card kpi">
          <div className="lbl">Capital actual</div>
          <div className="val">{moneyCLP(config?.bankroll_clp)}</div>
        </div>
        <div className="card kpi">
          <div className="lbl">Ganancia histórica</div>
          <div className={`val ${pnl >= 0 ? "pos" : "neg"}`}>{moneyCLP(pnl)}</div>
        </div>
        <div className="card kpi">
          <div className="lbl">Rendimiento 30 días</div>
          <div className="val">
            {calibration.last_yield_30d == null ? "—" : `${(calibration.last_yield_30d * 100).toFixed(1)}%`}
          </div>
        </div>
        <div className="card kpi">
          <div className="lbl">Aciertos (apostadas)</div>
          <div className="val">
            {won}/{placed.length || 0}
          </div>
        </div>
      </div>
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Historial de capital</h2>
        {entries.length === 0 ? (
          <p className="lead">Todavía no hay apuestas liquidadas.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Partido</th>
                <th>Resultado</th>
                <th>Cambio</th>
                <th>Capital</th>
              </tr>
            </thead>
            <tbody>
              {entries
                .slice()
                .reverse()
                .map((e, i) => (
                  <tr key={i}>
                    <td>{e.date}</td>
                    <td>{e.match}</td>
                    <td>{statusLabel(e.outcome)}</td>
                    <td className={e.delta_clp >= 0 ? "pos" : "neg"}>{moneyCLP(e.delta_clp)}</td>
                    <td>{moneyCLP(e.bankroll_after)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}

function EnVivo({ store }) {
  const placed = useMemo(() => collectPlacedBets(store), [store.bets, store.coupons]);
  const openBets = useMemo(
    () =>
      placed.filter((b) => {
        const st = b.outcome || b.status;
        return !["ganada", "perdida", "nula"].includes(st);
      }),
    [placed]
  );
  const token = getBsdToken();
  const [tick, setTick] = useState(0);
  const [bundles, setBundles] = useState({});
  const [errs, setErrs] = useState({});
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 35000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function refresh() {
      if (!token || openBets.length === 0) {
        setBundles({});
        return;
      }
      setLoading(true);
      const next = {};
      const nextErr = {};
      await Promise.all(
        openBets.slice(0, 8).map(async (bet) => {
          try {
            const eventId = await resolveBsdEventId(token, bet);
            if (!eventId) {
              nextErr[bet.id] = "No se encontró el partido en BSD.";
              return;
            }
            const bundle = await fetchLiveBundle(token, eventId);
            next[bet.id] = { ...bundle, bet };
          } catch (e) {
            nextErr[bet.id] = e.message || String(e);
          }
        })
      );
      if (!cancelled) {
        setBundles(next);
        setErrs(nextErr);
        setLoading(false);
      }
    }
    refresh();
    return () => {
      cancelled = true;
    };
  }, [token, openBets, tick]);

  return (
    <>
      <div className="page-head">
        <h1>En vivo</h1>
        <p className="lead">
          Marcador, estadísticas y consejo de cashout para apuestas colocadas. Se actualiza cada ~35 s.
        </p>
      </div>
      {!token && (
        <p className="warn">
          Falta el token BSD. Pégalo en <NavLink to="/sistema">Sistema</NavLink> (gratis en sports.bzzoiro.com).
        </p>
      )}
      {token && openBets.length === 0 && (
        <p className="lead">No hay apuestas abiertas. Marcá «Ya la aposté» en una sugerencia.</p>
      )}
      {loading && <p className="lead">Actualizando partidos…</p>}
      <div className="live-grid">
        {openBets.slice(0, 8).map((bet) => {
          const bundle = bundles[bet.id];
          const err = errs[bet.id];
          const liveOdds = bundle
            ? livePriceForPick(bet.pick_id, bundle.liveOddsRows, bundle.shortcutOdds)
            : null;
          const advice =
            bundle &&
            adviseCashout({
              pickId: bet.pick_id,
              market: bet.market,
              selection: bet.selection,
              entryOdds: bet.odds,
              stakeClp: bet.stake_clp,
              homeScore: bundle.homeScore,
              awayScore: bundle.awayScore,
              minute: bundle.minute,
              status: bundle.status,
              stats: bundle.stats,
              liveOdds,
            });
          return (
            <article key={bet.id} className="card live-card">
              <header className="live-head">
                <div>
                  <strong>
                    {bet.home} vs {bet.away}
                  </strong>
                  <div className="hint">{bet.league}</div>
                </div>
                <div className="live-score">
                  {bundle ? (
                    <>
                      <span className="score">
                        {bundle.homeScore ?? "–"}:{bundle.awayScore ?? "–"}
                      </span>
                      <span className="hint">
                        {bundle.minute != null ? `${bundle.minute}'` : ""} {bundle.status || ""}
                      </span>
                    </>
                  ) : (
                    <span className="hint">{err || "…"}</span>
                  )}
                </div>
              </header>
              <p className="live-pick">
                {describePick(bet)} · cuota {bet.odds} · {moneyCLP(bet.stake_clp)}
              </p>
              {bundle?.stats && (
                <div className="live-stats">
                  <StatBar label="Posesión" a={bundle.stats.possession[0]} b={bundle.stats.possession[1]} suffix="%" />
                  <StatBar label="Tiros" a={bundle.stats.shots[0]} b={bundle.stats.shots[1]} />
                  <StatBar label="A puerta" a={bundle.stats.shotsOn[0]} b={bundle.stats.shotsOn[1]} />
                  <StatBar label="Corners" a={bundle.stats.corners[0]} b={bundle.stats.corners[1]} />
                  <StatBar label="xG" a={bundle.stats.xg[0]} b={bundle.stats.xg[1]} digits={2} />
                </div>
              )}
              {advice && (
                <div className={`cashout-box signal-${advice.signal}`}>
                  <div className="cashout-title">{advice.label}</div>
                  <ul>
                    {advice.reasons.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                  <div className="cashout-meta">
                    {advice.liveOdds != null && <span>Cuota live: {advice.liveOdds}</span>}
                    {advice.estimatedCashoutClp != null && (
                      <span>Cashout est.: {moneyCLP(advice.estimatedCashoutClp)}</span>
                    )}
                    {advice.holdEvClp != null && <span>EV mantener: {moneyCLP(advice.holdEvClp)}</span>}
                  </div>
                </div>
              )}
              {err && !bundle && <p className="warn">{err}</p>}
            </article>
          );
        })}
      </div>
    </>
  );
}

function StatBar({ label, a, b, suffix = "", digits = 0 }) {
  const left = a == null ? "–" : Number(a).toFixed(digits);
  const right = b == null ? "–" : Number(b).toFixed(digits);
  const na = a == null ? 0 : Number(a);
  const nb = b == null ? 0 : Number(b);
  const sum = na + nb;
  const pct = sum > 0 ? (na / sum) * 100 : 50;
  return (
    <div className="stat-bar">
      <div className="stat-vals">
        <span>
          {left}
          {a != null ? suffix : ""}
        </span>
        <span className="hint">{label}</span>
        <span>
          {right}
          {b != null ? suffix : ""}
        </span>
      </div>
      <div className="stat-track">
        <div className="stat-fill" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function collectPlacedBets(store) {
  const { bets, coupons } = store;
  const fromFile = bets.entries || [];
  const fromCoupons = coupons.flatMap((c) =>
    (c.picks || [])
      .filter((p) => p.placed || p.status === "colocada" || ["ganada", "perdida", "nula"].includes(p.status))
      .map((p) => ({
        id: `${c.date}-${p.match_id || p.id}-${p.id}`,
        date: c.date,
        home: p.home,
        away: p.away,
        league: p.league,
        kickoff_chile: p.kickoff_chile,
        match_id: p.match_id,
        bsd_event_id: p.bsd_event_id || null,
        market: p.market,
        selection: p.selection,
        pick_id: p.id,
        odds: p.odds,
        stake_clp: p.stake_clp,
        status: p.status,
        outcome: p.outcome || null,
      }))
  );
  const byId = new Map();
  for (const row of [...fromCoupons, ...fromFile]) {
    byId.set(row.id, { ...byId.get(row.id), ...row });
  }
  return [...byId.values()].sort((a, b) => String(b.date).localeCompare(String(a.date)));
}

function MisApuestas({ store }) {
  const rows = collectPlacedBets(store);

  return (
    <>
      <div className="page-head">
        <h1>Mis apuestas</h1>
        <p className="lead">
          Historial de lo que marcaste como apostado. Se guarda al pulsar «Ya la aposté» y se actualiza al liquidar.
        </p>
      </div>
      <div className="card">
        {rows.length === 0 ? (
          <p className="lead">Todavía no registraste apuestas.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Partido</th>
                <th>Apuesta</th>
                <th>Cuota</th>
                <th>Monto</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id}>
                  <td>{p.date}</td>
                  <td>
                    {p.home} vs {p.away}
                  </td>
                  <td>{describePick(p)}</td>
                  <td>{p.odds}</td>
                  <td>{moneyCLP(p.stake_clp)}</td>
                  <td>{statusLabel(p.outcome || p.status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}

function Historial({ store }) {
  const rows = store.coupons.flatMap((c) => (c.picks || []).map((p) => ({ ...p, date: c.date })));
  return (
    <>
      <div className="page-head">
        <h1>Historial</h1>
        <p className="lead">Todas las propuestas recientes (apostadas o no).</p>
      </div>
      <div className="card">
        {rows.length === 0 ? (
          <p className="lead">Todavía no hay propuestas.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Partido</th>
                <th>Qué apostar</th>
                <th>Cuota</th>
                <th>Monto</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p, i) => (
                <tr key={i}>
                  <td>{p.date}</td>
                  <td>
                    {p.home} vs {p.away}
                  </td>
                  <td>{describePick(p)}</td>
                  <td>{p.odds}</td>
                  <td>{moneyCLP(p.stake_clp)}</td>
                  <td>{statusLabel(p.status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}

function Aprendizaje({ store }) {
  const { playbook, calibration, teams } = store;
  const markets = Object.entries(calibration.by_market || {});
  const teamRows = Object.values(teams.teams || {})
    .filter((t) => (t.matches || 0) > 0)
    .sort((a, b) => (b.matches || 0) - (a.matches || 0))
    .slice(0, 40);
  return (
    <>
      <div className="page-head">
        <h1>Aprendizaje</h1>
        <p className="lead">Playbook y stats por equipo (entrenamiento semanal automático los domingos).</p>
        <p>
          <NavLink to="/mas">← Volver a Más</NavLink>
        </p>
      </div>
      <div className="row">
        <div className="card kpi">
          <div className="lbl">Precisión del modelo</div>
          <div className="val">{calibration.brier ?? "—"}</div>
          <p className="hint">Número bajo = predicciones más acertadas (Brier).</p>
        </div>
        <div className="card kpi">
          <div className="lbl">Equipos con stats</div>
          <div className="val">{Object.keys(teams.teams || {}).length}</div>
          <p className="hint">Actualizado: {teams.updated_at || "nunca"}</p>
        </div>
      </div>
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Playbook</h2>
        <p className="lead">Actualizado: {playbook.updated_at || "nunca"}</p>
        <ul>
          {(playbook.rules || []).map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
        {(playbook.biases || []).length > 0 && (
          <>
            <h2>Sesgos detectados</h2>
            <ul>
              {playbook.biases.map((b, i) => (
                <li key={i}>{typeof b === "string" ? b : `${b.name}: ${b.note}`}</li>
              ))}
            </ul>
          </>
        )}
      </div>
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Resultados por tipo de mercado</h2>
        {markets.length === 0 ? (
          <p className="lead">Sin liquidaciones aún.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Mercado</th>
                <th>Apuestas</th>
                <th>Ganadas</th>
              </tr>
            </thead>
            <tbody>
              {markets.map(([k, v]) => (
                <tr key={k}>
                  <td>{k}</td>
                  <td>{v.n}</td>
                  <td>{v.won}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Propiedades por equipo</h2>
        {teamRows.length === 0 ? (
          <p className="lead">Sin estadísticas aún. El entrenamiento semanal las llena.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Equipo</th>
                <th>PJ</th>
                <th>GF</th>
                <th>GC</th>
                <th>Forma</th>
              </tr>
            </thead>
            <tbody>
              {teamRows.map((t) => (
                <tr key={t.name}>
                  <td>{t.name}</td>
                  <td>{t.matches}</td>
                  <td>{t.gf}</td>
                  <td>{t.ga}</td>
                  <td>{(t.form || []).slice(-5).join(" ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}

function Costos({ store }) {
  const { usage } = store;
  const today = chileDate();
  const month = today.slice(0, 7);
  const day = usage.by_day?.[today] || { usd: 0, calls: 0 };
  const mon = usage.by_month?.[month] || { usd: 0, calls: 0 };
  const byModel = {};
  for (const c of usage.calls || []) {
    byModel[c.model] = (byModel[c.model] || 0) + (c.usd || 0);
  }
  return (
    <>
      <div className="page-head">
        <h1>Costos de análisis</h1>
        <p className="lead">Cuánto cuesta generar el cupón con IA (en dólares).</p>
        <p>
          <NavLink to="/mas">← Volver a Más</NavLink>
        </p>
      </div>
      <div className="row">
        <div className="card kpi">
          <div className="lbl">Hoy</div>
          <div className="val">{moneyUSD(day.usd)}</div>
        </div>
        <div className="card kpi">
          <div className="lbl">Mes {month}</div>
          <div className="val">{moneyUSD(mon.usd)}</div>
        </div>
        <div className="card kpi">
          <div className="lbl">Análisis hoy</div>
          <div className="val">{day.calls || 0}</div>
        </div>
      </div>
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Por modelo (últimas llamadas)</h2>
        <table>
          <thead>
            <tr>
              <th>Modelo</th>
              <th>USD</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(byModel).map(([m, usd]) => (
              <tr key={m}>
                <td>{m}</td>
                <td>{moneyUSD(usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
