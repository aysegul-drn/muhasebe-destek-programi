import { useEffect, useRef, useState } from "react";
import { api } from "../api";

const EMPTY = ["", "", "", "", "", ""];
const TERM_INFO = {
  LOCKED: { icon: "🔒", title: "Hesap 15 Dakika Kilitlendi", desc: "3 hatalı OTP denemesi tespit edildi. Güvenlik protokolü gereği aktarım iptal edildi ve SFTP üzerindeki geçici paket imha edildi." },
  EXPIRED: { icon: "⏱", title: "Doğrulama Süresi Doldu", desc: "120 saniyelik tek kullanımlık kod süresi tamamlandı. Lütfen panelden yeni bir aktarım başlatın." },
  FAILED: { icon: "⚠", title: "Aktarım Durduruldu", desc: "Doğrulama veya bütünlük kontrolü başarısız olduğu için işlem geri alındı." },
};

export default function OtpModal({ transfer, onUpdate, onClose }) {
  const [digits, setDigits] = useState(EMPTY);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [left, setLeft] = useState(transfer.otp_seconds_left ?? 120);
  const [tries, setTries] = useState(transfer.remaining_attempts ?? 3);
  const [term, setTerm] = useState(null);
  const refs = useRef([]);

  const stage = transfer.stage;
  const code = digits.join("");
  const propDead = ["LOCKED", "EXPIRED", "FAILED", "COMPLETED"].includes(transfer.status);
  const activeStatus = term?.status || (propDead ? transfer.status : left <= 0 ? "EXPIRED" : null);
  const dead = Boolean(activeStatus);

  useEffect(() => {
    setLeft(transfer.otp_seconds_left ?? 120);
    setTries(transfer.remaining_attempts ?? 3);
    setDigits(EMPTY);
    setErr("");
    setTerm(null);
    setTimeout(() => refs.current[0]?.focus(), 20);
  }, [transfer.id, transfer.stage, transfer.otp_seconds_left, transfer.remaining_attempts]);

  useEffect(() => {
    if (dead) return;
    const t = setInterval(() => setLeft((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(t);
  }, [dead]);

  const handleClose = () => {
    if (term) onUpdate(term);
    else if (left <= 0 && !propDead) onUpdate({ ...transfer, status: "EXPIRED", error: "OTP doğrulama süresi (120 sn) doldu." });
    onClose();
  };

  const fillFrom = (raw, startIdx = 0) => {
    const clean = raw.replace(/\D/g, "");
    if (!clean) return;
    const base = clean.length >= 6 ? 0 : startIdx;
    const next = clean.length >= 6 ? [...EMPTY] : [...digits];
    for (let i = 0; i < clean.length && base + i < 6; i++) next[base + i] = clean[i];
    setDigits(next);
    refs.current[Math.min(5, clean.length >= 6 ? 5 : base + clean.length)]?.focus();
  };

  const onChangeBox = (idx, val) => {
    const clean = val.replace(/\D/g, "");
    if (!clean) {
      const next = [...digits];
      next[idx] = "";
      setDigits(next);
      return;
    }
    if (clean.length > 1) {
      fillFrom(clean, idx);
      return;
    }
    const next = [...digits];
    next[idx] = clean;
    setDigits(next);
    if (idx < 5) refs.current[idx + 1]?.focus();
  };

  const onKeyDownBox = (idx, e) => {
    if (e.key === "Backspace") {
      if (digits[idx]) {
        const next = [...digits];
        next[idx] = "";
        setDigits(next);
      } else if (idx > 0) {
        const next = [...digits];
        next[idx - 1] = "";
        setDigits(next);
        refs.current[idx - 1]?.focus();
      }
      e.preventDefault();
    } else if (e.key === "ArrowLeft" && idx > 0) {
      refs.current[idx - 1]?.focus();
    } else if (e.key === "ArrowRight" && idx < 5) {
      refs.current[idx + 1]?.focus();
    } else if (e.key === "Escape") {
      handleClose();
    }
  };

  const onPaste = (e) => {
    e.preventDefault();
    fillFrom(e.clipboardData.getData("text") || "", 0);
  };

  const submit = async (e) => {
    e?.preventDefault();
    if (code.length !== 6 || busy || dead) return;
    setBusy(true);
    setErr("");
    try {
      onUpdate(await api.verify(transfer.id, code));
    } catch (x) {
      const d = x.detail || {};
      if (d.remaining_attempts !== undefined) setTries(d.remaining_attempts);
      setErr(x.message + (d.remaining_attempts !== undefined ? ` (Kalan hak: ${d.remaining_attempts})` : ""));
      if ([409, 410, 423, 500].includes(x.status)) {
        const st = d.code === "LOCKED" || x.status === 423 ? "LOCKED" : d.code === "OTP_EXPIRED" || x.status === 410 ? "EXPIRED" : "FAILED";
        setTerm({ ...transfer, status: st, error: x.message });
      } else {
        setDigits(EMPTY);
        setTimeout(() => refs.current[0]?.focus(), 20);
      }
    } finally {
      setBusy(false);
    }
  };

  const pct = Math.max(0, Math.min(100, Math.round((left / 120) * 100)));
  const low = left <= 20;
  const info = activeStatus ? TERM_INFO[activeStatus] || TERM_INFO.FAILED : null;

  return (
    <div className="fixed inset-0 z-30 grid place-items-end bg-black/50 p-0 backdrop-blur-[1px] sm:place-items-center sm:p-4" role="dialog" aria-modal="true" aria-labelledby="otp-modal-title">
      <form onSubmit={submit} className="card w-full max-w-sm animate-pop space-y-4 rounded-b-none p-5 sm:rounded-b-2xl">
        <div className="flex items-center justify-between">
          <div>
            <h2 id="otp-modal-title" className="text-lg font-bold">Güvenlik doğrulaması {stage}/2</h2>
            <p className="text-xs text-slate-400">Çift aşamalı SFTP aktarım onayı</p>
          </div>
          <button type="button" onClick={handleClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800" aria-label="Kapat">✕</button>
        </div>

        <div className="flex gap-2">
          {[1, 2].map((s) => (
            <div key={s} className={`h-1.5 flex-1 rounded-full transition-colors ${s < stage ? "bg-emerald-500" : s === stage ? "bg-brand-600" : "bg-slate-200 dark:bg-slate-700"}`} />
          ))}
        </div>

        {!dead ? (
          <>
            <p className="text-sm text-slate-500">Telefon önizlemesine gelen 6 haneli <b>OTP-{stage}</b> kodunu girin veya yapıştırın.</p>

            <div className="grid grid-cols-6 gap-2" onPaste={onPaste}>
              {digits.map((d, i) => (
                <input
                  key={i}
                  ref={(el) => { refs.current[i] = el; }}
                  type="text"
                  inputMode="numeric"
                  autoComplete={i === 0 ? "one-time-code" : "off"}
                  aria-label={`OTP hane ${i + 1}`}
                  value={d}
                  disabled={busy}
                  onChange={(e) => onChangeBox(i, e.target.value)}
                  onKeyDown={(e) => onKeyDownBox(i, e)}
                  onFocus={(e) => e.target.select()}
                  className={`input px-0 py-3 text-center font-mono text-2xl font-bold transition ${low ? "border-red-300 focus:ring-red-500 dark:border-red-800" : ""}`}
                />
              ))}
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className={low ? "animate-pulse font-bold text-red-600 dark:text-red-400" : "font-medium text-slate-500"}>
                  ⏱ {String(Math.floor(left / 60)).padStart(2, "0")}:{String(left % 60).padStart(2, "0")}
                </span>
                <span className="flex items-center gap-1.5 text-slate-500">
                  <span>Kalan hak: <b className={tries <= 1 ? "text-red-600 dark:text-red-400" : "text-slate-700 dark:text-slate-200"}>{tries}</b></span>
                  <span className="inline-flex gap-0.5" aria-hidden="true">
                    {[1, 2, 3].map((n) => (
                      <span key={n} className={`h-2 w-2 rounded-full ${n <= tries ? (tries === 1 ? "bg-red-500" : "bg-emerald-500") : "bg-slate-200 dark:bg-slate-700"}`} />
                    ))}
                  </span>
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                <div className={`h-full rounded-full transition-all duration-500 ${low ? "bg-red-500" : "bg-brand-500"}`} style={{ width: pct + "%" }} />
              </div>
            </div>

            {err && <p role="alert" className="rounded-lg bg-red-50 p-2.5 text-xs font-medium text-red-700 dark:bg-red-950 dark:text-red-300">{err}</p>}

            <button className="btn-primary w-full" disabled={code.length !== 6 || busy || left === 0}>
              {busy ? "Doğrulanıyor…" : `OTP-${stage} Doğrula`}
            </button>
          </>
        ) : (
          <div className="space-y-3">
            <div role="alert" className={`rounded-xl border p-3.5 text-sm ${activeStatus === "EXPIRED" ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900 dark:bg-amber-950/60 dark:text-amber-200" : "border-red-200 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"}`}>
              <div className="flex items-center gap-2 font-bold">
                <span className="text-lg">{info?.icon}</span>
                <span>{info?.title}</span>
              </div>
              <p className="mt-1 text-xs leading-relaxed opacity-90">{term?.error || transfer.error || info?.desc}</p>
              {activeStatus === "LOCKED" && <p className="mt-1.5 text-[11px] opacity-80">{info?.desc}</p>}
            </div>
            <button type="button" className="btn-ghost w-full" onClick={handleClose}>Kapat</button>
          </div>
        )}
      </form>
    </div>
  );
}
