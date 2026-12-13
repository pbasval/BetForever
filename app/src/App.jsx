import { NavLink, Route, Routes } from "react-router-dom";
import { useCallback, useEffect, useState } from "react";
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

const BOARD_OFFSETS = [0, 1, 2];
const WF_ANALYZE = "daily-analyze.yml";
const WF_SETTLE = "settle.yml";
const WF_LEARN = "weekly-learn.yml";

function useStore() {
  const [repo, setRepo] = useState(detectRepo);
  const [token, setToken] = useState(() => localStorage.getItem("bf_pat") || "");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [config, setConfig] = useState(null);
  const [manifest, setManifest] = useState({ coupons: [] });
  const [boards, setBoards] = useState({});
  const [ledger, setLedger] = useState({ entries: [] });
  const [bets, setBets] = useState({ entries: [] });
  const [teams, setTeams] = useState({ teams: {} });
  const [playbook, setPlaybook] = useState({ rules: [], biases: [] });
  const [calibration, setCalibration] = useState({ by_market: {} });
  const [usage, setUsage] = useState({ by_day: {}, by_month: {}, calls: [] });
  const [coupons, setCoupons] = useState([]);
  const [job, setJob] = useState(null);
  const base = dataBase(repo);
  const today = chileDate();
  const boardDates = BOARD_OFFSETS.map((n) => chileDateOffset(n));

  const load = useCallback(async () => {
    setLoading(true);
    setErr("");
    try {
      const [cfg, man, led, pb, cal, usg, betsFile, teamsFile] = await Promise.all([
        getJson(`${base}/config.json`),
        getJson(`${base}/manifest.json`).catch(() => ({ coupons: [] })),
        getJson(`${base}/learning/ledger.json`).catch(() => ({ entries: [] })),
        getJson(`${base}/learning/playbook.json`).catch(() => ({ rules: [] })),
        getJson(`${base}/learning/calibration.json`).catch(() => ({ by_market: {} })),
        getJson(`${base}/usage/summary.json`).catch(() => ({ by_day: {}, by_month: {}, calls: [] })),
        getJson(`${base}/learning/bets.json`).catch(() => ({ entries: [] })),
        getJson(`${base}/learning/teams.json`).catch(() => ({ teams: {} })),
      ]);
      setConfig(cfg);
      setManifest(man);
      setLedger(led);
      setPlaybook(pb);
      setCalibration(cal);
      setUsage(usg);
      setBets(betsFile);
      setTeams(teamsFile);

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
    if (!token || !repo) throw new Error("Configura repo y PAT en Ajustes.");
    await putJsonFile({ repo, token, path: "data/config.json", content: next, message, branch: githubBranch() });
    setConfig(next);
  };

  const saveBets = async (next, message = "admin: historial de apuestas") => {
    if (!token || !repo) throw new Error("Configura repo y PAT en Ajustes.");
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
    if (!token || !repo) throw new Error("Configura repo y PAT en Ajustes.");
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
    if (!token || !repo) throw new Error("Configura repo y PAT en Ajustes (Contents + Actions).");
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
      setJob({ label, status: "unknown", detail: "No se confirmó el run. Revisa Actions en GitHub y pulsa Actualizar." });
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
          <span>Cupón Chile</span>
        </div>
        <nav>
          <NavLink to="/" end>
            Cupones
          </NavLink>
          <NavLink to="/rendimiento">Rendimiento</NavLink>
          <NavLink to="/historial">Historial</NavLink>
          <NavLink to="/apuestas">Mis apuestas</NavLink>
          <NavLink to="/aprendizaje">Aprendizaje</NavLink>
          <NavLink to="/costos">Costos</NavLink>
          <NavLink to="/ajustes">Ajustes</NavLink>
        </nav>
      </aside>
      <main>
        {store.loading && <p className="lead">Cargando datos…</p>}
        {store.err && <p className="warn">{store.err}</p>}
        <Routes>
          <Route path="/" element={<Hoy store={store} />} />
          <Route path="/rendimiento" element={<Rendimiento store={store} />} />
          <Route path="/historial" element={<Historial store={store} />} />
          <Route path="/apuestas" element={<MisApuestas store={store} />} />
          <Route path="/aprendizaje" element={<Aprendizaje store={store} />} />
          <Route path="/costos" element={<Costos store={store} />} />
          <Route path="/ajustes" element={<Ajustes store={store} />} />
        </Routes>
      </main>
    </div>
  );
}

function Hoy({ store }) {
  const {
    boards,
    boardDates,
    today,
    config,
    saveCoupon,
    saveConfig,
    recordBet,
    runWorkflow,
    load,
    job,
    setJob,
  } = store;
  const [activeDate, setActiveDate] = useState(boardDates[0]);
  const [msg, setMsg] = useState("");
  const busy = job && (job.status === "queued" || job.status === "in_progress");

  useEffect(() => {
    if (!boardDates.includes(activeDate)) {
      setActiveDate(boardDates[0]);
    }
  }, [activeDate, boardDates, today]);

  const coupon = boards[activeDate] || null;
  const activeOffset = boardDates.indexOf(activeDate);

  const setPick = async (i, patch) => {
    if (!coupon) return;
    const nextPick = { ...coupon.picks[i], ...patch };
    const next = { ...coupon, picks: coupon.picks.map((p, idx) => (idx === i ? nextPick : p)) };
    try {
      await saveCoupon(next, `admin: pick ${patch.status || "update"}`);
      if (patch.status === "colocada" || patch.placed) {
        await recordBet(nextPick, coupon.date);
      }
      setMsg("Guardado.");
    } catch (e) {
      setMsg(e.message);
    }
  };

  const pause = async (on) => {
    try {
      await saveConfig(
        {
          ...config,
          kill_switch: on,
          kill_switch_reason: on ? "Pausa manual desde el admin." : "",
        },
        on ? "admin: activar kill switch" : "admin: reactivar sistema"
      );
      setMsg(on ? "Propuestas en pausa." : "Sistema reactivado.");
    } catch (e) {
      setMsg(e.message);
    }
  };

  const requestCoupons = async () => {
    try {
      setMsg("");
      await runWorkflow(WF_ANALYZE, "Pedir cupones", {});
      setMsg("Cupones actualizados.");
    } catch (e) {
      setMsg(e.message);
      setJob({ label: "Pedir cupones", status: "failure", detail: e.message });
    }
  };

  const requestSettle = async () => {
    try {
      setMsg("");
      await runWorkflow(WF_SETTLE, "Liquidar", {});
      setMsg("Liquidación lista.");
    } catch (e) {
      setMsg(e.message);
      setJob({ label: "Liquidar", status: "failure", detail: e.message });
    }
  };

  const requestTrain = async () => {
    try {
      setMsg("");
      await runWorkflow(WF_LEARN, "Entrenar semana", {});
      setMsg("Entrenamiento semanal listo.");
    } catch (e) {
      setMsg(e.message);
      setJob({ label: "Entrenar semana", status: "failure", detail: e.message });
    }
  };

  return (
    <>
      <div className="page-head">
        <h1>Cupones</h1>
        <p className="lead">
          Solo se generan cuando tú lo pides. Tres tableros Chile: hoy y los dos días siguientes.
        </p>
      </div>

      <div className="actions" style={{ marginBottom: "1.1rem" }}>
        <button disabled={busy} onClick={requestCoupons}>
          Pedir cupones
        </button>
        <button className="ghost" disabled={busy} onClick={requestSettle}>
          Liquidar resultados
        </button>
        <button className="ghost" disabled={busy} onClick={requestTrain}>
          Entrenar semana
        </button>
        <button className="ghost" disabled={busy} onClick={() => load()}>
          Actualizar datos
        </button>
        <button className="ghost" onClick={() => pause(true)}>
          Pausar
        </button>
        <button className="ghost" onClick={() => pause(false)}>
          Reactivar
        </button>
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

      <div className="day-tabs" role="tablist" aria-label="Día del cupón">
        {BOARD_OFFSETS.map((offset) => {
          const d = boardDates[offset];
          const board = boards[d];
          const n = board?.picks?.length || 0;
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
          Aún no hay cupón para {boardLabel(activeOffset)} ({activeDate}). Pulsa <strong>Pedir cupones</strong> para
          lanzar el análisis en GitHub (hoy + 2 días).
        </div>
      ) : (
        <>
          <div className="meta" style={{ marginBottom: "0.85rem" }}>
            <span className={`badge ${coupon.status === "ok" ? "ok" : "accent"}`}>
              {statusLabel(coupon.status)}
            </span>
            {coupon.kill_switch && <span className="badge">Pausado</span>}
          </div>
          {coupon.kill_switch_reason && <p className="warn">{coupon.kill_switch_reason}</p>}
          {(coupon.warnings || []).map((w) => (
            <p key={w} className="warn">
              {w}
            </p>
          ))}
          {(!coupon.picks || coupon.picks.length === 0) && (
            <div className="card empty-card">
              {boardLabel(activeOffset)} no tiene propuestas. No apostar también es una decisión válida.
            </div>
          )}
          {(coupon.picks || []).map((p, i) => {
            const slip = buildCopyText(p);
            const adv = advantagePct(p);
            const kickoff = formatKickoff(p.kickoff_chile);
            return (
              <article className="card pick" key={`${p.match_id}-${i}`}>
                <div className="pick-top">
                  <div>
                    <div className="pick-match">
                      {p.home} vs {p.away}
                    </div>
                    <div className="pick-meta">
                      {p.league && <span className="badge">{p.league}</span>}
                      {kickoff && <span className="badge">{kickoff}</span>}
                    </div>
                  </div>
                  <span className={`badge ${p.status === "colocada" || p.status === "ganada" ? "ok" : "accent"}`}>
                    {statusLabel(p.status)}
                  </span>
                </div>

                <p className="pick-instruction">{describePick(p)}</p>
                <p className="hint" style={{ marginTop: "-0.35rem" }}>
                  Mercado: {marketLabel(p)}
                </p>

                <div className="pick-strip">
                  <div className="cell">
                    <span className="lbl">Cuota</span>
                    <span className="val">{p.odds}</span>
                  </div>
                  <div className="cell">
                    <span className="lbl">Apostar</span>
                    <span className="val">{moneyCLP(p.stake_clp)}</span>
                  </div>
                  <div className="cell">
                    <span className="lbl">Ventaja estimada</span>
                    <span className="val">{adv != null ? `${adv}%` : "—"}</span>
                  </div>
                </div>
                {adv != null && (
                  <p className="advantage-note">
                    El modelo ve más probabilidad de acierto de la que implica la cuota.
                  </p>
                )}

                {p.rationale && <p className="pick-why">{p.rationale}</p>}

                <div className="slip">
                  <span className="lbl">Para buscar en la casa</span>
                  <div className="text">{slip}</div>
                </div>

                <div className="actions">
                  <button className="ghost" onClick={() => navigator.clipboard.writeText(slip)}>
                    Copiar
                  </button>
                  <button onClick={() => setPick(i, { status: "colocada", placed: true })}>Ya la aposté</button>
                  <button className="ghost" onClick={() => setPick(i, { status: "omitida" })}>
                    Omitir
                  </button>
                </div>
              </article>
            );
          })}
          <p className="footnote">
            {coupon.note ||
              "Cupón de referencia para casas chilenas (Betano, Superbet, Coolbet, Latamwin, etc.). Coloca la apuesta a mano y márcala aquí cuando la hayas puesto."}
            {coupon.usage_usd != null && coupon.usage_usd > 0 ? (
              <>
                {" "}
                Costo del análisis de este día: {moneyUSD(coupon.usage_usd)} (detalle en Costos).
              </>
            ) : null}
          </p>
        </>
      )}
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
            {calibration.last_yield_30d == null
              ? "—"
              : `${(calibration.last_yield_30d * 100).toFixed(1)}%`}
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

function MisApuestas({ store }) {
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
  const rows = [...byId.values()].sort((a, b) => String(b.date).localeCompare(String(a.date)));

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
  const rows = store.coupons.flatMap((c) =>
    (c.picks || []).map((p) => ({ ...p, date: c.date }))
  );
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
        <p className="lead">
          Playbook y propiedades estadísticas por equipo (se actualizan con «Entrenar semana», sin filtrar resultados al
          sugerir).
        </p>
      </div>
      <div className="row">
        <div className="card kpi">
          <div className="lbl">Precisión del modelo</div>
          <div className="val">{calibration.brier ?? "—"}</div>
          <p className="hint">Número bajo = predicciones más acertadas (puntuación Brier).</p>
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
          <p className="lead">Sin estadísticas aún. Pulsa «Entrenar semana» en Cupones.</p>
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

function Ajustes({ store }) {
  const { config, repo, setRepo, token, setToken, saveConfig } = store;
  const [form, setForm] = useState(config || {});
  const [msg, setMsg] = useState("");
  useEffect(() => setForm(config || {}), [config]);

  const persistLocal = () => {
    localStorage.setItem("bf_pat", token);
    localStorage.setItem("bf_repo", repo);
    setMsg("Credenciales guardadas solo en este navegador.");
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
      {hint && <span className="hint" style={{ display: "block" }}>{hint}</span>}
      <input
        value={form[key] ?? ""}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </label>
  );

  return (
    <>
      <div className="page-head">
        <h1>Ajustes</h1>
        <p className="lead">Conexión a GitHub y parámetros del cupón.</p>
      </div>
      <div className="card">
        <p className="lead">
          El token no se sube al repositorio. Usa un PAT fine-grained para este repo con:{" "}
          <strong>Contents: Read and write</strong> y <strong>Actions: Read and write</strong> (para Pedir
          cupones / Liquidar / Entrenar).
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
        <div className="actions" style={{ marginTop: "0.8rem" }}>
          <button type="button" onClick={persistLocal}>
            Guardar credenciales locales
          </button>
        </div>
      </div>
      <form className="card" style={{ marginTop: "1rem" }} onSubmit={save}>
        {field("bankroll_clp", "Capital (CLP)", "Dinero total con el que calculamos los montos.")}
        {field(
          "kelly_fraction",
          "Fracción de apuesta (0.25 = cuarto)",
          "Qué tan agresivo es el tamaño de cada apuesta."
        )}
        {field("max_stake_pct", "Tope por apuesta (0.03 = 3%)", "Máximo del capital en una sola apuesta.")}
        {field("max_daily_exposure_pct", "Tope de exposición diaria", "Máximo del capital en todas las apuestas del día.")}
        {field(
          "edge_threshold",
          "Umbral mínimo de ventaja (0.02 = 2%)",
          "Solo propone apuestas con al menos esta ventaja estimada."
        )}
        {field("min_stake_clp", "Monto mínimo (CLP)")}
        {field("daily_budget_usd", "Presupuesto diario de análisis (USD)")}
        <div className="actions">
          <button type="submit">Guardar</button>
        </div>
        {msg && <p className="lead">{msg}</p>}
      </form>
    </>
  );
}
