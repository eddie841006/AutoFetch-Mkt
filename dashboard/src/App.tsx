import React, { useEffect, useState } from "react";
import { AlertCircle, Loader2 } from "lucide-react";
import type {
  DailyDashboardBundle,
  DashboardIndex,
  IdeasCollection,
  NavTab,
} from "./types/dashboard";
import { dataUrl, formatShortTaipeiTime } from "./utils/format";
import { TopNav } from "./components/TopNav";
import { SourceHealthModal } from "./components/SourceHealthModal";
import { OverviewPage } from "./pages/OverviewPage";
import { CryptoPage } from "./pages/CryptoPage";
import { MacroPage } from "./pages/MacroPage";
import { TaiwanPage } from "./pages/TaiwanPage";
import { IdeasPage } from "./pages/IdeasPage";

export const App: React.FC = () => {
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    const saved = localStorage.getItem("af_theme");
    return saved ? saved === "dark" : true;
  });
  const [activeTab, setActiveTab] = useState<NavTab>("all");
  const [indexData, setIndexData] = useState<DashboardIndex | null>(null);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [bundle, setBundle] = useState<DailyDashboardBundle | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [ideasData, setIdeasData] = useState<IdeasCollection | null>(null);
  const [ideasLoading, setIdeasLoading] = useState<boolean>(true);
  const [ideasError, setIdeasError] = useState<string | null>(null);
  const [healthOpen, setHealthOpen] = useState<boolean>(false);

  // Sync theme class on <html>
  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) root.classList.add("dark");
    else root.classList.remove("dark");
    localStorage.setItem("af_theme", darkMode ? "dark" : "light");
  }, [darkMode]);

  // 1. Load index.json on startup
  useEffect(() => {
    let cancelled = false;
    async function loadIndex() {
      try {
        setLoading(true);
        const resp = await fetch(dataUrl("data/index.json"), { cache: "no-store" });
        if (!resp.ok) throw new Error(`無法讀取 index.json (HTTP ${resp.status})`);
        const idx: DashboardIndex = await resp.json();
        if (cancelled) return;
        setIndexData(idx);
        const initialDate = idx.latest_date || idx.dates[0]?.date || "";
        setSelectedDate(initialDate);
        if (!initialDate) {
          setError("目前尚未同步任何日期的排程資料，請先執行 sync_dashboard_data.py。");
          setLoading(false);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "載入索引失敗");
          setLoading(false);
        }
      }
    }
    loadIndex();
    return () => {
      cancelled = true;
    };
  }, []);

  // 2. Load selected date bundle
  useEffect(() => {
    if (!selectedDate) return;
    let cancelled = false;
    async function loadDay() {
      try {
        setLoading(true);
        setError(null);
        const resp = await fetch(dataUrl(`data/dates/${selectedDate}.json`), {
          cache: "no-store",
        });
        if (!resp.ok) throw new Error(`無法讀取 ${selectedDate}.json (HTTP ${resp.status})`);
        const dayBundle: DailyDashboardBundle = await resp.json();
        if (!cancelled) {
          setBundle(dayBundle);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "載入當日資料失敗");
          setLoading(false);
        }
      }
    }
    loadDay();
    return () => {
      cancelled = true;
    };
  }, [selectedDate]);

  // 3. Load ideas.json (independent cross-day money ideas archive)
  useEffect(() => {
    let cancelled = false;
    async function loadIdeas() {
      try {
        setIdeasLoading(true);
        const resp = await fetch(dataUrl("data/ideas.json"), { cache: "no-store" });
        if (!resp.ok) {
          if (!cancelled) {
            setIdeasData(null);
            setIdeasLoading(false);
          }
          return;
        }
        const payload: IdeasCollection = await resp.json();
        if (!cancelled) {
          setIdeasData(payload);
          setIdeasError(null);
          setIdeasLoading(false);
        }
      } catch (err) {
        if (!cancelled) {
          setIdeasError(err instanceof Error ? err.message : "載入商機點子失敗");
          setIdeasLoading(false);
        }
      }
    }
    loadIdeas();
    return () => {
      cancelled = true;
    };
  }, []);

  const currentSummary =
    bundle?.summary ?? indexData?.dates.find((d) => d.date === selectedDate);

  const handleTabChange = (tab: NavTab) => {
    setActiveTab(tab);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div className="min-h-screen flex flex-col">
      <TopNav
        activeTab={activeTab}
        onTabChange={handleTabChange}
        dates={indexData?.dates ?? []}
        selectedDate={selectedDate}
        onDateChange={setSelectedDate}
        currentSummary={currentSummary}
        ideasCount={ideasData?.total_ideas}
        onOpenHealth={() => setHealthOpen(true)}
        darkMode={darkMode}
        onToggleTheme={() => setDarkMode((d) => !d)}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-3.5 sm:px-6 py-5 sm:py-6">
        {activeTab === "ideas" ? (
          <IdeasPage
            collection={ideasData}
            loading={ideasLoading}
            error={ideasError}
          />
        ) : (
          <>
            {loading && (
              <div className="flex flex-col items-center justify-center py-24 gap-3 text-slate-500 dark:text-slate-400">
                <Loader2 className="h-7 w-7 animate-spin text-sky-500" />
                <span className="text-sm">正在載入 {selectedDate || "最新"} 市場情報數據…</span>
              </div>
            )}

            {!loading && error && (
              <div className="rounded-2xl border border-rose-500/35 bg-rose-500/10 p-6 flex items-start gap-3 text-rose-700 dark:text-rose-300">
                <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
                <div>
                  <h2 className="font-bold text-sm">資料載入失敗</h2>
                  <p className="mt-1 text-xs">{error}</p>
                </div>
              </div>
            )}

            {!loading && !error && bundle && (
              <>
                {activeTab === "all" && (
                  <OverviewPage
                    bundle={bundle}
                    history={indexData?.history_series ?? []}
                    darkMode={darkMode}
                    onNavigateTab={handleTabChange}
                  />
                )}
                {activeTab === "crypto_onchain" && (
                  <CryptoPage bundle={bundle} darkMode={darkMode} />
                )}
                {activeTab === "macro_us_fx" && (
                  <MacroPage bundle={bundle} darkMode={darkMode} />
                )}
                {activeTab === "equities_tw" && (
                  <TaiwanPage bundle={bundle} darkMode={darkMode} />
                )}
              </>
            )}
          </>
        )}
      </main>

      <footer className="border-t border-slate-200/80 dark:border-slate-800/80 py-4 px-4 text-center text-[11px] text-slate-500 dark:text-slate-400">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2">
          <span>
            AutoFetch-Mkt 唯讀市場情報儀表板（僅供研究復盤，非投資建議）
          </span>
          <span className="font-num">
            資料編譯時間：{formatShortTaipeiTime(bundle?.built_at_taipei)}
          </span>
        </div>
      </footer>

      <SourceHealthModal
        open={healthOpen}
        onClose={() => setHealthOpen(false)}
        manifest={bundle?.manifest ?? null}
        summary={
          currentSummary?.source_health_summary ?? {
            total: 0,
            success: 0,
            partial: 0,
            failed: 0,
          }
        }
      />
    </div>
  );
};

export default App;
