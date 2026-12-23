import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

const PAGE_SIZE = 50;
const isAlertAction = (a) => /FAIL|LOCK|WRONG|REJECT|TAMPER|EXPIRE|ERR/.test(a);
const isOkAction = (a) => /COMPLETE|OK|SUCCESS|VERIFIED/.test(a);

export default function AuditLog() {
  const [d, setD] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const [filter, setFilter] = useState("all");
  const [limit, setLimit] = useState(PAGE_SIZE);

  const load = useCallback(async () => {
    setBusy(true);
    setErr(null);
    try {
      setD(await api.audit());
    } catch (e) {
      setErr(e.message || "Denetim kayıtları yüklenemedi.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (!d && !err) return <div className="card h-48 animate-pulse" aria-label="Yükleniyor" />;

  if (err && !d) {
    return (
      <div role="alert" className="card flex items-center justify-between gap-3 border-red-200 bg-red-50 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
        <span>⚠ {err}</span>
        <button onClick={load} className="btn-ghost px-3 py-1.5 text-xs">Tekrar dene</button>
      </div>
    );
  }

  const rows = (d?.rows || []).filter((r) => (filter === "alerts" ? isAlertAction(r.action) : true));
  const visible = rows.slice(0, limit);

  return (
    <div className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-bold">Denetim izi (değiştirilemez)</h2>
          <p className="text-xs text-slate-500">SHA-256 hash zinciri • UPDATE / DELETE korumalı</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${d.chain.ok ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300" : "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300"}`}>
            <span>{d.chain.ok ? "🛡✓" : "⚠"}</span>
            <span>{d.chain.ok ? `Zincir sağlam (${d.chain.checked} kayıt)` : `Bozulma tespit edildi: #${d.chain.broken_at}`}</span>
          </span>
          <button className="btn-ghost px-3 py-1.5 text-xs" onClick={load} disabled={busy}>
            {busy ? "Yenileniyor…" : "↻ Yenile"}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-y border-slate-100 py-2 text-xs dark:border-slate-800">
        <div className="flex gap-1.5">
          <button type="button" onClick={() => { setFilter("all"); setLimit(PAGE_SIZE); }} className={`rounded-lg px-2.5 py-1 font-semibold ${filter === "all" ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"}`}>
            Tümü ({d.rows.length})
          </button>
          <button type="button" onClick={() => { setFilter("alerts"); setLimit(PAGE_SIZE); }} className={`rounded-lg px-2.5 py-1 font-semibold ${filter === "alerts" ? "bg-red-600 text-white" : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"}`}>
            Güvenlik uyarıları ({d.rows.filter((r) => isAlertAction(r.action)).length})
          </button>
        </div>
        <span className="text-slate-400">{visible.length}/{rows.length} gösteriliyor</span>
      </div>

      {err && <p role="alert" className="rounded-lg bg-red-50 p-2 text-xs text-red-700 dark:bg-red-950 dark:text-red-300">⚠ {err}</p>}

      {!visible.length ? (
        <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-sm text-slate-400 dark:border-slate-800">
          Gösterilecek denetim kaydı bulunmuyor.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-xs">
            <thead className="text-slate-500">
              <tr>
                <th className="p-2">Zaman (UTC)</th>
                <th className="p-2">Kullanıcı</th>
                <th className="p-2">IP</th>
                <th className="p-2">Eylem</th>
                <th className="p-2">Detay</th>
                <th className="p-2">Hash</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => (
                <tr key={r.id} className="border-t border-slate-100 align-top hover:bg-slate-50/60 dark:border-slate-800 dark:hover:bg-slate-800/40">
                  <td className="whitespace-nowrap p-2 tabular-nums text-slate-500">{r.ts.replace("T", " ")}</td>
                  <td className="p-2 font-medium">{r.user}</td>
                  <td className="p-2 font-mono text-slate-500">{r.ip}</td>
                  <td className="p-2">
                    <span className={`inline-block rounded px-1.5 py-0.5 font-semibold ${isAlertAction(r.action) ? "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300" : isOkAction(r.action) ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200"}`}>
                      {r.action}
                    </span>
                  </td>
                  <td className="max-w-xs break-words p-2">{r.detail}</td>
                  <td className="p-2 font-mono text-slate-400" title={r.hash}>{String(r.hash || "").slice(0, 12)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {rows.length > limit && (
        <button type="button" className="btn-ghost w-full text-xs" onClick={() => setLimit((l) => l + PAGE_SIZE)}>
          Daha fazla göster ({rows.length - limit} kayıt kaldı)
        </button>
      )}
    </div>
  );
}
