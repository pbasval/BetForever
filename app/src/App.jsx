import { NavLink, Route, Routes } from "react-router-dom";
import { useCallback, useEffect, useState } from "react";
import {
  advantagePct,
  buildCopyText,
  chileDate,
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
import { putJsonFile } from "./github.js";

function useStore() {
  const [repo, setRepo] = useState(detectRepo);
  const [token, setToken] = useState(() => localStorage.getItem("bf_pat") || "");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);
  const [config, setConfig] = useState(null);
  const [manifest, setManifest] = useState({ coupons: [] });
  const [coupon, setCoupon] = useState(null);
  const [ledger, setLedger] = useState({ entries: [] });
  const [playbook, setPlaybook] = useState({ rules: [], biases: [] });
  const [calibration, setCalibration] = useState({ by_market: {} });
  const [usage, setUsage] = useState({ by_day: {}, by_month: {}, calls: [] });
  const [coupons, setCoupons] = useState([]);
  const base = dataBase(repo);
  const today = chileDate();

  const load = useCallback(async () => {
    setLoading(true);
    setErr("");
    try {
      const [cfg, man, led, pb, cal, usg] = await Promise.all([
        getJson(`${base}/config.json`),
        getJson(`${base}/manifest.json`).catch(() => ({ coupons: [] })),
        getJson(`${base}/learning/ledger.json`).catch(() => ({ entries: [] })),
        getJson(`${base}/learning/playbook.json`).catch(() => ({ rules: [] })),
        getJson(`${base}/learning/calibration.json`).catch(() => ({ by_market: {} })),
        getJson(`${base}/usage/summary.json`).catch(() => ({ by_day: {}, by_month: {}, calls: [] })),
      ]);
      setConfig(cfg);
      setManifest(man);
      setLedger(led);
      setPlaybook(pb);
      setCalibration(cal);
      setUsage(usg);
      const dates = [...(man.coupons || [])].reverse();
      const day = dates.includes(today) ? today : dates[0];
      if (day) {
        const c = await getJson(`${base}/coupons/${day}.json`);
        setCoupon(c);
      } else {
        setCoupon(null);
      }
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
    setCoupon(next);
    setCoupons((prev) => prev.map((c) => (c.date === next.date ? next : c)));
  };

  return {
    repo,
    setRepo,
    token,
    setToken,
    err,
    loading,
    config,
    coupon,
    ledger,
    playbook,
    calibration,
    usage,
    coupons,
    today,
    load,
    saveConfig,
    saveCoupon,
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
            Hoy
          </NavLink>
          <NavLink to="/rendimiento">Rendimiento</NavLink>
          <NavLink to="/historial">Historial</NavLink>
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
          <Route path="/aprendizaje" element={<Aprendizaje store={store} />} />
          <Route path="/costos" element={<Costos store={store} />} />
          <Route path="/ajustes" element={<Ajustes store={store} />} />
        </Routes>
      </main>
    </div>
  );
}

function Hoy({ store }) {
  const { coupon, config, saveCoupon, saveConfig } = store;
  const [msg, setMsg] = useState("");
  if (!coupon) {
    return (
      <div className="page-head">
        <h1>Cupón de hoy</h1>
        <p className="lead">Aún no hay cupón. Se genera cada mañana alrededor de las 07:00 (Chile).</p>
      </div>
    );
  }

  const setPick = async (i, patch) => {
    const next = { ...coupon, picks: coupon.picks.map((p, idx) => (idx === i ? { ...p, ...patch } : p)) };
    try {
      await saveCoupon(next, `admin: pick ${patch.status || "update"}`);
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

  return (
    <>
      <div className="page-head">
        <h1>Cupón {coupon.date}</h1>
        <div className="meta">
          <span className={`badge ${coupon.status === "ok" ? "ok" : "accent"}`}>
            {statusLabel(coupon.status)}
          </span>
          {coupon.kill_switch && <span className="badge">Pausado</span>}
        </div>
        <p className="lead">
          Revisa cada propuesta, coloca la apuesta en tu casa favorita y márcala como apostada aquí.
        </p>
      </div>
      {coupon.kill_switch_reason && <p className="warn">{coupon.kill_switch_reason}</p>}
      {(coupon.warnings || []).map((w) => (
        <p key={w} className="warn">
          {w}
        </p>
      ))}
      <div className="actions" style={{ marginBottom: "1.1rem" }}>
        <button className="ghost" onClick={() => pause(true)}>
          Pausar propuestas
        </button>
        <button className="ghost" onClick={() => pause(false)}>
          Reactivar
        </button>
      </div>
      {msg && <p className="lead">{msg}</p>}
      {(!coupon.picks || coupon.picks.length === 0) && (
        <div className="card empty-card">Hoy no hay propuestas. No apostar también es una decisión válida.</div>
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
            Costo del análisis de hoy: {moneyUSD(coupon.usage_usd)} (detalle en Costos).
          </>
        ) : null}
      </p>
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

function Historial({ store }) {
  const rows = store.coupons.flatMap((c) =>
    (c.picks || []).map((p) => ({ ...p, date: c.date }))
  );
  return (
    <>
      <div className="page-head">
        <h1>Historial</h1>
        <p className="lead">Todas las propuestas recientes y qué debías apostar.</p>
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
  const { playbook, calibration } = store;
  const markets = Object.entries(calibration.by_market || {});
  return (
    <>
      <div className="page-head">
        <h1>Aprendizaje</h1>
        <p className="lead">Reglas que el sistema va afinando con el tiempo.</p>
      </div>
      <div className="row">
        <div className="card kpi">
          <div className="lbl">Precisión del modelo</div>
          <div className="val">{calibration.brier ?? "—"}</div>
          <p className="hint">Número bajo = predicciones más acertadas (puntuación Brier).</p>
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
          El token no se sube al repositorio. Usa un token fine-grained con Contents: Read and write solo
          para este repo.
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
