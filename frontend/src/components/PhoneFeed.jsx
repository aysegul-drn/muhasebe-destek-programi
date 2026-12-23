import { useEffect, useRef, useState } from "react";

const COLORS = {
  otp: "bg-blue-50 border-blue-200 dark:bg-blue-950 dark:border-blue-900",
  success: "bg-emerald-50 border-emerald-200 dark:bg-emerald-950 dark:border-emerald-900",
  danger: "bg-red-50 border-red-200 dark:bg-red-950 dark:border-red-900",
  info: "bg-slate-50 border-slate-200 dark:bg-slate-800 dark:border-slate-700",
};
const ICONS = { otp: "🔑", success: "✅", danger: "🚨", info: "🔔" };

export default function PhoneFeed({ notes }) {
  const end = useRef(null);
  const [copiedId, setCopiedId] = useState(null);

  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [notes.length]);

  const copyCode = async (id, code) => {
    try {
      await navigator.clipboard?.writeText(code);
      setCopiedId(id);
      setTimeout(() => setCopiedId((c) => (c === id ? null : c)), 1500);
    } catch {}
  };

  return (
    <div className="mx-auto w-full max-w-[300px] rounded-[2rem] border-4 border-slate-800 bg-white p-3 shadow-xl dark:border-slate-600 dark:bg-slate-900">
      <div className="mx-auto mb-2 h-1.5 w-16 rounded-full bg-slate-300 dark:bg-slate-700" />
      <div className="mb-2.5 flex items-center justify-between px-1">
        <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">📱 Telefon Önizleme</span>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
          Canlı{notes.length ? ` (${notes.length})` : ""}
        </span>
      </div>

      <div className="max-h-72 space-y-2 overflow-y-auto pr-1 lg:max-h-[420px]" aria-live="polite">
        {!notes.length ? (
          <div className="rounded-2xl border border-dashed border-slate-200 px-3 py-8 text-center dark:border-slate-800">
            <div className="text-xl">📲</div>
            <p className="mt-1 text-xs font-medium text-slate-500">Henüz bildirim yok</p>
            <p className="mt-0.5 text-[11px] text-slate-400">OTP kodları ve güvenlik uyarıları 2 sn aralıkla burada görünür.</p>
          </div>
        ) : (
          notes.map((n) => {
            const otpMatch = n.level === "otp" ? String(n.body || "").match(/\b\d{6}\b/) : null;
            return (
              <div key={n.id} className={`animate-pop rounded-xl border p-2.5 text-xs ${COLORS[n.level] || COLORS.info}`}>
                <div className="flex items-center justify-between gap-1 font-semibold">
                  <span className="truncate">{ICONS[n.level] || ICONS.info} {n.title}</span>
                  <span className="shrink-0 font-normal tabular-nums text-[10px] text-slate-400">
                    {new Date(n.ts + "Z").toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
                  </span>
                </div>
                <p className="mt-1 break-words leading-relaxed text-slate-700 dark:text-slate-200">{n.body}</p>
                {otpMatch && (
                  <button
                    type="button"
                    onClick={() => copyCode(n.id, otpMatch[0])}
                    className="mt-1.5 inline-flex items-center gap-1 rounded-md bg-white/80 px-2 py-0.5 text-[11px] font-semibold text-brand-700 ring-1 ring-blue-200 hover:bg-white dark:bg-slate-900/70 dark:text-blue-300 dark:ring-blue-800"
                  >
                    {copiedId === n.id ? "✓ Kopyalandı" : `📋 Kodu kopyala (${otpMatch[0]})`}
                  </button>
                )}
              </div>
            );
          })
        )}
        <div ref={end} />
      </div>
    </div>
  );
}
