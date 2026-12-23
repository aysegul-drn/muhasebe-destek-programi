import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import OtpModal from "./OtpModal";

const STEPS = ["Delta + Mizan + Paket", "SFTP yükleme", "OTP-1", "OTP-2", "Excel aktarımı"];
const HALTED = new Set(["FAILED", "LOCKED", "REJECTED", "EXPIRED"]);
const stepIdx = (s) => ({ OTP1_PENDING: 2, OTP2_PENDING: 3, COMPLETED: 5, FAILED: 4, LOCKED: 2, REJECTED: 2, EXPIRED: 2 }[s] ?? -1);
const BADGE = { COMPLETED: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300", FAILED: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300", LOCKED: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300", REJECTED: "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300", EXPIRED: "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-300", OTP1_PENDING: "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300", OTP2_PENDING: "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300" };

function Stat({ label, value, icon, loading }) {
  return (
    <div className="card flex items-center gap-3">
      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-xl dark:bg-slate-800">{icon}</div>
      <div className="min-w-0 flex-1">
        {loading ? <div className="mb-1 h-7 w-14 animate-pulse rounded-md bg-slate-200 dark:bg-slate-800" /> : <div className="truncate text-2xl font-bold tabular-nums">{value ?? "–"}</div>}
        <div className="truncate text-xs text-slate-500">{label}</div>
      </div>
    </div>
  );
}

export default function Dashboard({ cfg, onUnauth }) {
  const [stats, setStats] = useState(null), [hist, setHist] = useState(null), [tr, setTr] = useState(null);
  const [loading, setLoading] = useState(true), [loadErr, setLoadErr] = useState(null);
  const [busy, setBusy] = useState(false), [msg, setMsg] = useState(null), [modal, setModal] = useState(false);

  const load = useCallback(async () => {
    try {
      const [s, h] = await Promise.all([api.stats(), api.list()]);
      setStats(s); setHist(h); setLoadErr(null);
    } catch (e) {
      if (e.status === 401) onUnauth();
      else setLoadErr(e.message || "Panel verileri yüklenemedi.");
    } finally { setLoading(false); }
  }, [onUnauth]);
  useEffect(() => { load(); }, [load]);

  const start = async () => {
    setBusy(true); setMsg(null);
    try {
      const t = await api.start();
      if (t.status === "NO_DATA") setMsg({ t: "info", m: "Aktarılacak yeni kayıt yok." });
      else { setTr(t); setModal(true); }
    } catch (e) { setMsg({ t: "err", m: e.message + (e.detail?.errors ? " — " + e.detail.errors[0] : "") }); }
    finally { setBusy(false); load(); }
  };
  const update = (t) => {
    setTr(t); load();
    if (t.status === "COMPLETED") { setModal(false); setMsg({ t: "ok", m: `${t.record_count} kayıt Excel'e aktarıldı.` }); }
    else if (HALTED.has(t.status)) { setModal(false); setMsg({ t: "err", m: t.error || `Aktarım durduruldu (${t.status}).` }); }
  };
  const downloadExcel = async (id) => {
    try { await api.excel(id); }
    catch (e) { setMsg({ t: "err", m: e.message || "Excel dosyası indirilemedi." }); }
  };
  const dev = async (a) => { try { await api.dev(a, tr?.id); setMsg({ t: "info", m: `Simülasyon: ${a}` }); load(); } catch (e) { setMsg({ t: "err", m: e.message }); } };

  const halted = tr && HALTED.has(tr.status);
  const idx = busy ? 0 : tr ? stepIdx(tr.status) : -1;
  const statsLoading = loading && !stats;
  const isPending = tr && (tr.status === "OTP1_PENDING" || tr.status === "OTP2_PENDING");

  return (
    <div className="space-y-4">
      {loadErr && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
          <span>⚠ {loadErr}</span>
          <button onClick={() => { setLoading(true); load(); }} className="rounded-lg bg-red-100 px-3 py-1 text-xs font-semibold hover:bg-red-200 dark:bg-red-900">Tekrar dene</button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat icon="👥" label="Bekleyen cari" value={stats?.pending.cari} loading={statsLoading} />
        <Stat icon="🧾" label="Bekleyen fatura" value={stats?.pending.fatura} loading={statsLoading} />
        <Stat icon="📒" label="Bekleyen fiş" value={stats?.pending.fis} loading={statsLoading} />
        <Stat icon="🕒" label="Son aktarım" loading={statsLoading} value={stats?.last_sync ? new Date(stats.last_sync + "Z").toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }) : "—"} />
      </div>

      <div className="card space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><h2 className="font-bold">Verileri İçe Aktar</h2><p className="text-sm text-slate-500">Yalnızca yeni/değişen kayıtlar • gzip + SHA-256 • dosya {cfg?.file_ttl_min ?? 10} dk sonra imha</p></div>
          <button className="btn-primary w-full sm:w-auto" onClick={start} disabled={busy || statsLoading || !stats?.total}>{busy ? "Hazırlanıyor…" : `İçe aktar (${stats?.total ?? 0})`}</button>
        </div>

        <ol className="grid grid-cols-1 gap-1.5 text-xs sm:grid-cols-5 sm:text-center">
          {STEPS.map((s, i) => {
            const done = i < idx && !(halted && i === idx);
            const active = i === idx && !halted;
            const fail = halted && i === idx;
            return (
              <li key={s} className={`flex items-center gap-2 rounded-lg px-2.5 py-2 sm:justify-center sm:px-2 ${done ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300" : fail ? "bg-red-100 font-semibold text-red-700 dark:bg-red-950 dark:text-red-300" : active ? "animate-pulse bg-brand-50 font-semibold text-brand-700 ring-1 ring-brand-200 dark:bg-brand-900 dark:text-white" : "bg-slate-100 text-slate-400 dark:bg-slate-800"}`}>
                <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/70 text-[10px] font-bold dark:bg-black/20">{done ? "✓" : fail ? "✕" : i + 1}</span>
                <span className="truncate">{s}</span>
              </li>
            );
          })}
        </ol>

        {!statsLoading && stats && stats.total === 0 && !isPending && !msg && (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 px-3 py-2.5 text-center text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900/50 dark:text-slate-400">
            Aktarılacak bekleyen kayıt bulunmuyor — tüm muhasebe kayıtları güncel.
          </div>
        )}

        {msg && (
          <p role={msg.t === "err" ? "alert" : "status"} className={`rounded-lg p-3 text-sm ${msg.t === "ok" ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300" : msg.t === "err" ? "bg-red-50 text-red-700 dark:bg-red-950/60 dark:text-red-300" : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"}`}>{msg.m}</p>
        )}

        <div className="flex flex-wrap gap-2">
          {tr?.status === "COMPLETED" && <button className="btn-ghost" onClick={() => downloadExcel(tr.id)}>⬇ Excel'i indir (.xlsx)</button>}
          {isPending && !modal && <button className="btn-ghost" onClick={() => setModal(true)}>Doğrulamaya devam et</button>}
        </div>
      </div>

      <div className="card">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="font-bold">Son aktarımlar</h2>
          <button onClick={load} disabled={loading} className="text-xs text-slate-500 hover:text-brand-600 disabled:opacity-50">↻ Yenile</button>
        </div>
        {loading && !hist ? (
          <div className="space-y-2 py-1" aria-label="Yükleniyor">
            {[0, 1, 2].map((k) => <div key={k} className="h-11 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800" />)}
          </div>
        ) : !hist?.length ? (
          <div className="rounded-xl border border-dashed border-slate-200 py-6 text-center dark:border-slate-800">
            <div className="text-xl">📭</div>
            <p className="mt-1 text-sm font-medium text-slate-500">Henüz aktarım kaydı yok</p>
            <p className="text-xs text-slate-400">İlk aktarımı başlattığınızda işlem geçmişi burada listelenir.</p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {hist.slice(0, 20).map((h) => (
              <li key={h.id} className="flex items-center justify-between gap-2 py-2.5 text-sm">
                <div className="min-w-0">
                  <div className="truncate font-mono text-xs text-slate-500">{h.id.slice(0, 8)} • {h.record_count} kayıt</div>
                  {h.error && <div className="truncate text-xs text-red-600 dark:text-red-400">{h.error}</div>}
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {h.excel_ready && <button className="text-xs font-medium text-brand-600 underline" onClick={() => downloadExcel(h.id)}>Excel</button>}
                  <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${BADGE[h.status] || "bg-slate-100 text-slate-600"}`}>{h.status}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {cfg?.env === "dev" && (
        <details className="card text-sm"><summary className="cursor-pointer font-semibold">🧪 Güvenlik simülasyonları (dev)</summary>
          <div className="mt-3 flex flex-wrap gap-2">
            <button className="btn-ghost" onClick={() => dev("new-data")}>+ Yeni kayıt ekle</button>
            <button className="btn-ghost" onClick={() => dev("unbalanced")}>Dengesiz fiş ekle</button>
            <button className="btn-ghost" onClick={() => dev("fail-excel")}>Excel hatası simüle et</button>
            <button className="btn-ghost" disabled={!tr} onClick={() => dev("tamper")}>Dosyayı boz (hash)</button>
          </div></details>)}

      {modal && tr && <OtpModal transfer={tr} onUpdate={update} onClose={() => setModal(false)} />}
    </div>
  );
}
