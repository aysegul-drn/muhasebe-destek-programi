import { useCallback, useEffect, useRef, useState } from "react";
import { api, hasToken, setToken } from "./api";
import Login from "./components/Login";
import Dashboard from "./components/Dashboard";
import PhoneFeed from "./components/PhoneFeed";
import PhaseBoard from "./components/PhaseBoard";
import AuditLog from "./components/AuditLog";

const TABS = [["panel", "Panel", "▦"], ["fazlar", "Fazlar", "✓"], ["audit", "Denetim", "🛡"]];

export default function App() {
  const [authed, setAuthed] = useState(hasToken());
  const [tab, setTab] = useState("panel");
  const [cfg, setCfg] = useState(null);
  const [notes, setNotes] = useState([]);
  const [online, setOnline] = useState(true);
  const lastNoteId = useRef(0);

  useEffect(() => { api.config().then(setCfg).catch(() => {}); }, []);

  const poll = useCallback(async () => {
    try {
      const n = await api.notes(lastNoteId.current);
      setOnline(true);
      if (n.length) {
        lastNoteId.current = n[n.length - 1].id;
        setNotes((o) => [...o, ...n].slice(-30));
      }
    } catch (e) {
      if (e.status === 401) setAuthed(false);
      else setOnline(false);
    }
  }, []);
  useEffect(() => { if (!authed) return; poll(); const t = setInterval(poll, 2000); return () => clearInterval(t); }, [authed, poll]);

  if (!authed) return <Login onDone={() => setAuthed(true)} />;
  const logout = () => { setToken(""); setAuthed(false); setNotes([]); lastNoteId.current = 0; };

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col px-3 pb-24 pt-3 sm:px-4 md:px-6 md:pb-8">
      <header className="mb-4 flex items-center justify-between gap-3 rounded-2xl bg-brand-900 px-4 py-3 text-white shadow-sm">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="truncate text-base font-bold md:text-lg">Muhasebe Veri Aktarım</h1>
            <span title={online ? "Canlı akış aktif" : "Sunucu bağlantısı bekleniyor"} className={`inline-block h-2 w-2 shrink-0 rounded-full ${online ? "bg-emerald-400" : "bg-amber-400 animate-pulse"}`} />
          </div>
          <p className="truncate text-xs text-white/70">SFTP • çift aşamalı OTP • denetim izi</p>
        </div>
        <nav className="hidden items-center gap-1 md:flex">
          {TABS.map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`rounded-lg px-3 py-1.5 text-sm transition ${tab === k ? "bg-white/20 font-semibold" : "text-white/70 hover:bg-white/10"}`}>{l}</button>)}
          <button onClick={logout} className="rounded-lg px-3 py-1.5 text-sm text-white/70 hover:bg-white/10">Çıkış</button>
        </nav>
        <button onClick={logout} className="min-h-[40px] shrink-0 rounded-lg bg-white/10 px-3 py-2 text-xs font-medium text-white/90 active:bg-white/20 md:hidden">Çıkış</button>
      </header>

      <main className="grid flex-1 gap-4 lg:grid-cols-[1fr_300px]">
        <section className="min-w-0">
          {tab === "panel" && <Dashboard cfg={cfg} onUnauth={logout} />}
          {tab === "fazlar" && <PhaseBoard />}
          {tab === "audit" && <AuditLog />}
        </section>
        <aside className="lg:sticky lg:top-4 lg:self-start"><PhoneFeed notes={notes} /></aside>
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-3 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur dark:border-slate-800 dark:bg-slate-900/95 md:hidden">
        {TABS.map(([k, l, i]) => <button key={k} onClick={() => setTab(k)} className={`min-h-[52px] py-2.5 text-xs active:bg-slate-100 dark:active:bg-slate-800 ${tab === k ? "font-bold text-brand-600" : "text-slate-500"}`}><div className="text-lg leading-none">{i}</div><span className="mt-0.5 block">{l}</span></button>)}
      </nav>
    </div>
  );
}
