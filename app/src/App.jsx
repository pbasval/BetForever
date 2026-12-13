import { NavLink, Route, Routes } from "react-router-dom";
import { useCallback, useEffect, useState } from "react";
import { chileDate, dataBase, detectRepo, getJson, githubBranch, moneyCLP, moneyUSD, statusLabel } from "./lib.js";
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
          <span>Cupón Chile · IA</span>
        </div>
        <nav>
          <NavLink to="/" end>
            Hoy
          </NavLink>
          <NavLink to="/rendimiento">Rendimiento</NavLink>
          <NavLink to="/historial">Historial</NavLink>
          <NavLink to="/aprendizaje">Aprendizaje</NavLink>
          <NavLink to="/costos">Costos IA</NavLink>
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
      <>
        <h1>Cupón de hoy</h1>
        <p className="lead">Aún no hay cupón. El workflow Daily analyze lo genera ~07:00 Chile.</p>
      </>
    );
  }

  const setPick = async (i, patch) => {
    const next = { ...coupon, picks: coupon.picks.map((p, idx) => (idx === i ? { ...p, ...patch } : p)) };
    try {
      await saveCoupon(next, `admin: pick ${patch.status || "update"}`);
      setMsg("Guardado en GitHub.");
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
      setMsg(on ? "Sistema en pausa." : "Sistema reactivado.");
    } catch (e) {
      setMsg(e.message);
    }
  };

  return (
    <>
      <h1>Cupón {coupon.date}</h1>
      <p className="lead">
        Estado: <span className="badge">{statusLabel(coupon.status)}</span>
        {coupon.kill_switch ? " · pausado" : ""} · {moneyUSD(coupon.usage_usd)} en tokens de este análisis
      </p>
      {coupon.kill_switch_reason && <p className="warn">{coupon.kill_switch_reason}</p>}
      {(coupon.warnings || []).map((w) => (
        <p key={w} className="warn">
          {w}
        </p>
      ))}
      <div className="actions" style={{ marginBottom: "1rem" }}>
        <button className="ghost" onClick={() => pause(true)}>
          Pausar sistema
        </button>
        <button className="ghost" onClick={() => pause(false)}>
          Reactivar
        </button>
      </div>
      {msg && <p className="lead">{msg}</p>}
      {(!coupon.picks || coupon.picks.length === 0) && (
        <div className="card">Sin picks de valor. No apostar es una decisión válida.</div>
      )}
      {(coupon.picks || []).map((p, i) => (
        <article className="card pick" key={`${p.match_id}-${i}`}>
          <div>
            <div>
              <strong>
                {p.home} vs {p.away}
              </strong>{" "}
              <span className="badge">{p.league}</span>
            </div>
            <div>
              {p.market} · {p.selection} · cuota {p.odds} · {moneyCLP(p.stake_clp)} · edge{" "}
              {(p.edge * 100).toFixed(1)}%
            </div>
            <p className="lead">{p.rationale}</p>
            <div className="copy mono">{p.copy_text}</div>
            <div className="actions" style={{ marginTop: "0.6rem" }}>
              <button
                className="ghost"
                onClick={() => navigator.clipboard.writeText(p.copy_text || "")}
              >
                Copiar
              </button>
              <button onClick={() => setPick(i, { status: "colocada", placed: true })}>Colocada</button>
              <button className="ghost" onClick={() => setPick(i, { status: "omitida" })}>
                Omitir
              </button>
            </div>
          </div>
          <div>
            <span className="badge">{statusLabel(p.status)}</span>
          </div>
        </article>
      ))}
      <p className="lead">{coupon.note}</p>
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
      <h1>Rendimiento</h1>
      <div className="row">
        <div className="card kpi">
          <div className="lbl">Bankroll</div>
          <div className="val">{moneyCLP(config?.bankroll_clp)}</div>
        </div>
        <div className="card kpi">
          <div className="lbl">PnL histórico</div>
          <div className={`val ${pnl >= 0 ? "pos" : "neg"}`}>{moneyCLP(pnl)}</div>
        </div>
        <div className="card kpi">
          <div className="lbl">Yield 30d</div>
          <div className="val">
            {calibration.last_yield_30d == null
              ? "—"
              : `${(calibration.last_yield_30d * 100).toFixed(1)}%`}
          </div>
        </div>
        <div className="card kpi">
          <div className="lbl">Aciertos (colocadas)</div>
          <div className="val">
            {won}/{placed.length || 0}
          </div>
        </div>
      </div>
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Curva de capital</h2>
        {entries.length === 0 ? (
          <p className="lead">Todavía no hay apuestas liquidadas.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Partido</th>
                <th>Resultado</th>
                <th>Δ</th>
                <th>Bankroll</th>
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
      <h1>Historial</h1>
      <div className="card">
        {rows.length === 0 ? (
          <p className="lead">Sin picks todavía.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Partido</th>
                <th>Mercado</th>
                <th>Cuota</th>
                <th>Stake</th>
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
                  <td>
                    {p.market} {p.selection}
                  </td>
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
      <h1>Aprendizaje</h1>
      <div className="row">
        <div className="card kpi">
          <div className="lbl">Brier</div>
          <div className="val">{calibration.brier ?? "—"}</div>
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
            <h2>Sesgos</h2>
            <ul>
              {playbook.biases.map((b, i) => (
                <li key={i}>{typeof b === "string" ? b : `${b.name}: ${b.note}`}</li>
              ))}
            </ul>
          </>
        )}
      </div>
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Calibración por mercado</h2>
        {markets.length === 0 ? (
          <p className="lead">Sin liquidaciones aún.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Mercado</th>
                <th>N</th>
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
      <h1>Costos de IA (USD)</h1>
      <p className="lead">Estimación según precios en pipeline/gemini_orch/pricing.py.</p>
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
          <div className="lbl">Llamadas hoy</div>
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
                <td className="mono">{m}</td>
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
    setMsg("PAT y repo guardados solo en este navegador.");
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
      setMsg("Configuración enviada a GitHub (data/config.json).");
    } catch (err) {
      setMsg(err.message);
    }
  };

  const field = (key, label) => (
    <label style={{ display: "block", marginBottom: "0.7rem" }}>
      {label}
      <input
        value={form[key] ?? ""}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </label>
  );

  return (
    <>
      <h1>Ajustes</h1>
      <div className="card">
        <p className="lead">
          El PAT no se sube al repositorio. Usa un token fine-grained con Contents: Read and write
          solo para este repo.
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
        {field("bankroll_clp", "Bankroll (CLP)")}
        {field("kelly_fraction", "Fracción Kelly (0.25 = quarter)")}
        {field("max_stake_pct", "Tope por apuesta (0.03 = 3%)")}
        {field("max_daily_exposure_pct", "Tope exposición diaria")}
        {field("edge_threshold", "Umbral de edge")}
        {field("min_stake_clp", "Stake mínimo CLP")}
        {field("daily_budget_usd", "Presupuesto diario IA USD")}
        <div className="actions">
          <button type="submit">Guardar en GitHub</button>
        </div>
        {msg && <p className="lead">{msg}</p>}
      </form>
    </>
  );
}
