import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

const WEEKS = [0, 1, 2, 3];

export default function PhaseBoard() {
  const [ph, setPh] = useState(null);
  const [week, setWeek] = useState(0);
  const [onlyPending, setOnlyPending] = useState(false);
  const [err, setErr] = useState(null);
  const [pendingIds, setPendingIds] = useState({});

  const load = useCallback(async () => {
    try {
      setErr(null);
      setPh(await api.phases());
    } catch (e) {
      setErr(e.message || "Faz listesi yüklenemedi.");
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (!ph && !err) {
    return (
      <div className="space-y-4" aria-label="Yükleniyor">
        <div className="card h-24 animate-pulse" />
        <div className="card h-48 animate-pulse" />
      </div>
    );
  }

  if (err && !ph) {
    return (
      <div role="alert" className="card flex items-center justify-between gap-3 border-red-200 bg-red-50 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
        <span>⚠ {err}</span>
        <button onClick={load} className="btn-ghost px-3 py-1.5 text-xs">Tekrar dene</button>
      </div>
    );
  }

  const total = ph.length || 18;
  const done = ph.filter((p) => p.done).length;
  const pct = Math.round((done / total) * 100);

  const toggle = async (n) => {
    if (pendingIds[n]) return;
    setPendingIds((s) => ({ ...s, [n]: true }));
    setErr(null);
    setPh((o) => o.map((p) => (p.n === n ? { ...p, done: !p.done } : p)));
    try {
      await api.togglePhase(n);
    } catch (e) {
      setErr(e.message || "Faz durumu kaydedilemedi.");
      load();
    } finally {
      setPendingIds((s) => { const c = { ...s }; delete c[n]; return c; });
    }
  };

  const filtered = ph.filter((p) => (week === 0 || p.hafta === week) && (!onlyPending || !p.done));
  const groups = {};
  filtered.forEach((p) => (groups[`${p.hafta}. Hafta – ${p.gun}`] ||= []).push(p));

  return (
    <div className="space-y-4">
      <div className="card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-semibold">
          <span>Proje ilerlemesi</span>
          <span className="tabular-nums text-emerald-600 dark:text-emerald-400">{done}/{total} faz • %{pct}</span>
        </div>
        <div className="h-2.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
          <div className="h-full rounded-full bg-emerald-500 transition-all duration-300" style={{ width: pct + "%" }} />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Haftaya göre filtrele">
            {WEEKS.map((w) => {
              const wItems = w === 0 ? ph : ph.filter((p) => p.hafta === w);
              const wDone = wItems.filter((p) => p.done).length;
              const active = week === w;
              return (
                <button
                  key={w}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setWeek(w)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${active ? "bg-brand-600 text-white shadow-sm" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"}`}
                >
                  {w === 0 ? `Tümü (${done}/${total})` : `${w}. Hafta (${wDone}/${wItems.length})`}
                </button>
              );
            })}
          </div>
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-slate-500 select-none">
            <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={onlyPending} onChange={(e) => setOnlyPending(e.target.checked)} />
            <span>Yalnızca kalanlar</span>
          </label>
        </div>
      </div>

      {err && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
          ⚠ {err}
        </div>
      )}

      {!Object.keys(groups).length ? (
        <div className="card py-8 text-center text-sm text-slate-500">
          🎉 Seçili filtrede bekleyen faz kalmadı.
        </div>
      ) : (
        Object.entries(groups).map(([g, items]) => {
          const gDone = items.filter((p) => p.done).length;
          return (
            <div key={g} className="card">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-bold text-brand-600 dark:text-brand-400">{g}</h3>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                  {gDone}/{items.length}
                </span>
              </div>
              <ul className="space-y-1">
                {items.map((p) => (
                  <li key={p.n}>
                    <label className="flex cursor-pointer items-start gap-3 rounded-xl p-2 transition hover:bg-slate-50 dark:hover:bg-slate-800/70">
                      <input
                        type="checkbox"
                        className="mt-1 h-5 w-5 shrink-0 accent-emerald-600"
                        checked={p.done}
                        disabled={Boolean(pendingIds[p.n])}
                        onChange={() => toggle(p.n)}
                      />
                      <span className="min-w-0 flex-1">
                        <span className={`block text-sm ${p.done ? "text-slate-400 line-through" : ""}`}>
                          <b>Faz {p.n}:</b> {p.baslik}
                        </span>
                        <span className="mt-0.5 block text-xs text-slate-500">{p.kabul}</span>
                        {p.test && <span className="mt-1 inline-block rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-500 dark:bg-slate-800 dark:text-slate-400">{p.test}</span>}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          );
        })
      )}
    </div>
  );
}
