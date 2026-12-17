import React, { useEffect, useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ArrowRight,
  Calendar,
  DollarSign,
  ExternalLink,
  Lightbulb,
  Minimize2,
  Search,
  Star,
  Type,
  X,
} from "lucide-react";
import type { IdeaCategory, IdeasCollection, MoneyIdeaItem } from "../types/dashboard";
import { formatShortTaipeiTime } from "../utils/format";

interface IdeasPageProps {
  collection: IdeasCollection | null;
  loading: boolean;
  error: string | null;
}

type CategoryFilter = "all" | "starred" | IdeaCategory;
type SortMode = "latest" | "feasibility";
type FontScale = "sm" | "md" | "lg";

const CATEGORY_STYLE: Record<IdeaCategory, string> = {
  airdrop:
    "bg-violet-500/15 text-violet-700 dark:text-violet-300 border border-violet-500/30",
  bounty:
    "bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30",
  arbitrage:
    "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30",
  other:
    "bg-slate-500/15 text-slate-700 dark:text-slate-300 border border-slate-500/30",
};

const FONT_LABELS: Record<FontScale, string> = {
  sm: "標準",
  md: "舒適",
  lg: "大字",
};

const FONT_CLASS: Record<FontScale, string> = {
  sm: "brief-scale-sm",
  md: "brief-scale-md",
  lg: "brief-scale-lg",
};

function scoreBadgeClass(score: number | null): string {
  if (score === null) {
    return "bg-slate-200/70 dark:bg-slate-800 text-slate-600 dark:text-slate-300";
  }
  if (score >= 4.0) {
    return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30";
  }
  if (score >= 3.5) {
    return "bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30";
  }
  return "bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30";
}

export const IdeasPage: React.FC<IdeasPageProps> = ({
  collection,
  loading,
  error,
}) => {
  const [query, setQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>("all");
  const [dateFilter, setDateFilter] = useState<string>("all");
  const [sortMode, setSortMode] = useState<SortMode>("latest");
  const [selectedIdea, setSelectedIdea] = useState<MoneyIdeaItem | null>(null);
  const [starredIds, setStarredIds] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem("af_starred_ideas");
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  });
  const [fontScale, setFontScale] = useState<FontScale>(() => {
    const saved = localStorage.getItem("af_brief_font_scale") as FontScale | null;
    return saved === "sm" || saved === "md" || saved === "lg" ? saved : "md";
  });

  useEffect(() => {
    localStorage.setItem("af_starred_ideas", JSON.stringify(starredIds));
  }, [starredIds]);

  useEffect(() => {
    localStorage.setItem("af_brief_font_scale", fontScale);
  }, [fontScale]);

  useEffect(() => {
    if (!selectedIdea) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelectedIdea(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [selectedIdea]);

  const toggleStar = (id: string, e?: React.MouseEvent) => {
    e?.stopPropagation();
    setStarredIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const cycleFontScale = () => {
    setFontScale((cur) => (cur === "sm" ? "md" : cur === "md" ? "lg" : "sm"));
  };

  const filteredIdeas = useMemo(() => {
    const list = collection?.ideas ?? [];
    const q = query.trim().toLowerCase();

    const filtered = list.filter((item) => {
      if (categoryFilter === "starred" && !starredIds.includes(item.id)) {
        return false;
      }
      if (
        categoryFilter !== "all" &&
        categoryFilter !== "starred" &&
        item.category !== categoryFilter
      ) {
        return false;
      }
      if (dateFilter !== "all" && item.date !== dateFilter) {
        return false;
      }
      if (q) {
        const hay =
          `${item.title} ${item.category_raw} ${item.summary} ${item.value_summary} ${item.markdown}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sortMode === "feasibility") {
      return [...filtered].sort((a, b) => {
        const sa = a.feasibility_score ?? -1;
        const sb = b.feasibility_score ?? -1;
        if (sb !== sa) return sb - sa;
        return b.date.localeCompare(a.date);
      });
    }
    return filtered;
  }, [collection, query, categoryFilter, dateFilter, sortMode, starredIds]);

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-12 text-center text-sm text-slate-500">
        正在載入商機與變現點子庫…
      </div>
    );
  }

  if (error || !collection || collection.total_ideas === 0) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-8 text-center space-y-2">
        <Lightbulb className="h-7 w-7 text-amber-500 mx-auto" />
        <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
          尚未載入商機點子資料
        </h2>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {error || "請確認 Google Drive `idea_money` 資料夾已分享給同步服務帳戶並執行同步。"}
        </p>
      </div>
    );
  }

  const counts = collection.category_counts ?? {};

  return (
    <div className="space-y-5">
      {/* Header Summary Card */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-gradient-to-br from-white via-white to-amber-50/40 dark:from-[#101726] dark:via-[#101726] dark:to-[#131b2e] p-4 sm:p-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 border border-amber-500/35 px-2.5 py-0.5 text-[11px] font-bold text-amber-700 dark:text-amber-300">
                <Lightbulb className="h-3.5 w-3.5" />
                idea_money 每日商機庫
              </span>
              <span className="font-num text-xs text-slate-500 dark:text-slate-400">
                最新收錄：{collection.latest_date ?? "—"} ｜ 編譯於{" "}
                {formatShortTaipeiTime(collection.built_at_taipei)}
              </span>
            </div>
            <h2 className="text-lg sm:text-xl font-bold text-slate-900 dark:text-slate-50">
              每日賺錢點子與資訊差機會總覽
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              跨日整合所有不重複點子（潛在價值統一以 USD 計價），點擊任一卡片即可開啟手機友善全螢幕拆解。
            </p>
          </div>

          <div className="grid grid-cols-3 gap-2 sm:gap-3 shrink-0">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/70 px-3 py-2 text-center">
              <div className="text-[11px] text-slate-500">總點子數</div>
              <div className="font-num text-lg font-bold text-slate-900 dark:text-slate-100">
                {collection.total_ideas}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/70 px-3 py-2 text-center">
              <div className="text-[11px] text-slate-500">收錄天數</div>
              <div className="font-num text-lg font-bold text-sky-600 dark:text-sky-400">
                {collection.total_dates}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/70 px-3 py-2 text-center">
              <div className="text-[11px] text-slate-500">已收藏</div>
              <div className="font-num text-lg font-bold text-amber-500">
                {starredIds.length}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Search & Filter Toolbar */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-3.5 sm:p-4 space-y-3">
        <div className="flex flex-col sm:flex-row gap-2.5">
          {/* Search Input */}
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜尋關鍵字（例如：Hyperliquid、Twilio、Discord、黑客松、空投）…"
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 pl-9 pr-8 py-2 text-xs sm:text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-sky-500/40"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                aria-label="清除搜尋"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>

          {/* Date Filter + Sort */}
          <div className="flex items-center gap-2">
            <div className="relative flex-1 sm:flex-none">
              <Calendar className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
              <select
                aria-label="篩選點子日期"
                value={dateFilter}
                onChange={(e) => setDateFilter(e.target.value)}
                className="w-full sm:w-auto font-num appearance-none rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 pl-8 pr-7 py-2 text-xs font-semibold text-slate-800 dark:text-slate-100 cursor-pointer"
              >
                <option value="all">全部日期 ({collection.total_dates})</option>
                {collection.dates.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>

            <select
              aria-label="排序方式"
              value={sortMode}
              onChange={(e) => setSortMode(e.target.value as SortMode)}
              className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-800 dark:text-slate-100 cursor-pointer"
            >
              <option value="latest">最新日期</option>
              <option value="feasibility">可行性高→低</option>
            </select>
          </div>
        </div>

        {/* Category Filter Pills */}
        <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 no-scrollbar">
          {(
            [
              { key: "all", label: `全部 (${collection.total_ideas})` },
              { key: "airdrop", label: `空投與早期獎勵 (${counts.airdrop ?? 0})` },
              { key: "bounty", label: `獎勵與賞金 (${counts.bounty ?? 0})` },
              { key: "arbitrage", label: `海外資訊差與變現 (${counts.arbitrage ?? 0})` },
              { key: "starred", label: `⭐ 已收藏 (${starredIds.length})` },
            ] as Array<{ key: CategoryFilter; label: string }>
          ).map((pill) => (
            <button
              key={pill.key}
              type="button"
              onClick={() => setCategoryFilter(pill.key)}
              className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                categoryFilter === pill.key
                  ? "bg-sky-500 text-white"
                  : "bg-slate-100 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
              }`}
            >
              {pill.label}
            </button>
          ))}
        </div>
      </section>

      {/* Results Grid */}
      {filteredIdeas.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
          找不到符合篩選條件的商機點子，請嘗試放寬關鍵字或切換類別。
        </div>
      ) : (
        <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredIdeas.map((idea) => {
            const isStarred = starredIds.includes(idea.id);
            return (
              <article
                key={idea.id}
                onClick={() => setSelectedIdea(idea)}
                className="group rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4 sm:p-5 flex flex-col justify-between gap-3.5 hover:border-sky-500/60 transition-all cursor-pointer shadow-xs"
              >
                <div className="space-y-2.5">
                  {/* Badges Row */}
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-num rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                        {idea.date}
                      </span>
                      <span
                        className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                          CATEGORY_STYLE[idea.category] ?? CATEGORY_STYLE.other
                        }`}
                      >
                        {idea.category_label}
                      </span>
                      {idea.feasibility_score !== null && (
                        <span
                          className={`font-num rounded-md px-2 py-0.5 text-[11px] font-bold ${scoreBadgeClass(
                            idea.feasibility_score
                          )}`}
                        >
                          可行性 {idea.feasibility_score.toFixed(1)}/5
                        </span>
                      )}
                      {idea.difficulty && idea.difficulty !== "未標示" && (
                        <span className="rounded-md bg-slate-100 dark:bg-slate-800/80 px-2 py-0.5 text-[11px] text-slate-600 dark:text-slate-400">
                          難度：{idea.difficulty}
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={(e) => toggleStar(idea.id, e)}
                      className={`shrink-0 rounded-lg p-1.5 transition-colors cursor-pointer ${
                        isStarred
                          ? "text-amber-500 bg-amber-500/10"
                          : "text-slate-400 hover:text-amber-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                      }`}
                      aria-label={isStarred ? "取消收藏" : "加入收藏"}
                      title={isStarred ? "取消收藏" : "加入收藏"}
                    >
                      <Star className={`h-4 w-4 ${isStarred ? "fill-amber-400" : ""}`} />
                    </button>
                  </div>

                  {/* Title */}
                  <h3 className="text-sm sm:text-base font-bold text-slate-900 dark:text-slate-50 leading-snug group-hover:text-sky-600 dark:group-hover:text-sky-400 transition-colors">
                    {idea.title}
                  </h3>

                  {/* Potential USD Value Strip */}
                  {idea.value_summary && (
                    <div className="flex items-start gap-2 rounded-xl border border-emerald-500/25 bg-emerald-500/8 px-3 py-2 text-xs text-emerald-800 dark:text-emerald-300 leading-relaxed">
                      <DollarSign className="h-3.5 w-3.5 shrink-0 mt-0.5 text-emerald-500" />
                      <span className="line-clamp-2">{idea.value_summary}</span>
                    </div>
                  )}

                  {/* Concept Preview */}
                  {idea.summary && (
                    <p className="text-xs sm:text-[13px] text-slate-600 dark:text-slate-300 leading-relaxed line-clamp-3">
                      {idea.summary}
                    </p>
                  )}
                </div>

                {/* Card Footer */}
                <div className="pt-2.5 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs">
                  <span className="text-slate-500 dark:text-slate-400">
                    {idea.sources.length > 0
                      ? `${idea.sources.length} 個官方驗證來源`
                      : "點開查看完整執行步驟"}
                  </span>
                  <span className="inline-flex items-center gap-1 font-semibold text-sky-600 dark:text-sky-400 group-hover:translate-x-0.5 transition-transform">
                    完整拆解 <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </div>
              </article>
            );
          })}
        </section>
      )}

      {/* Fullscreen Idea Detail Reader Modal (Mobile-First) */}
      {selectedIdea && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={selectedIdea.title}
          className="fixed inset-0 z-50 flex flex-col bg-white dark:bg-[#080c14]"
        >
          {/* Sticky Top Bar */}
          <div className="sticky top-0 z-10 flex items-center justify-between gap-2 px-3.5 sm:px-6 py-3 border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-[#080c14]/95 backdrop-blur-md">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-num text-[11px] font-semibold text-sky-600 dark:text-sky-400">
                  {selectedIdea.date}
                </span>
                <span className="text-[11px] text-slate-400">·</span>
                <span className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                  {selectedIdea.category_label}
                </span>
              </div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-slate-100 truncate">
                {selectedIdea.title}
              </h2>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => toggleStar(selectedIdea.id)}
                className={`rounded-lg border px-2 py-1.5 cursor-pointer ${
                  starredIds.includes(selectedIdea.id)
                    ? "border-amber-500/40 bg-amber-500/10 text-amber-500"
                    : "border-slate-200 dark:border-slate-700 text-slate-500"
                }`}
                aria-label="收藏此點子"
              >
                <Star
                  className={`h-4 w-4 ${
                    starredIds.includes(selectedIdea.id) ? "fill-amber-400" : ""
                  }`}
                />
              </button>
              <button
                type="button"
                onClick={cycleFontScale}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 cursor-pointer"
              >
                <Type className="h-3.5 w-3.5 text-sky-500" />
                {FONT_LABELS[fontScale]}
              </button>
              <button
                type="button"
                onClick={() => setSelectedIdea(null)}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 px-2.5 py-1.5 text-xs font-bold cursor-pointer"
                aria-label="關閉詳情"
              >
                <Minimize2 className="h-3.5 w-3.5 hidden sm:inline" />
                <X className="h-4 w-4 sm:hidden" />
                <span className="hidden sm:inline">離開</span>
              </button>
            </div>
          </div>

          {/* Scrollable Body */}
          <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4">
            <div className="max-w-3xl mx-auto pb-16 space-y-4">
              {/* Quick Evaluation Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 p-3">
                  <div className="text-slate-500">可行性評分</div>
                  <div className="mt-0.5 font-num text-base font-bold text-emerald-600 dark:text-emerald-400">
                    {selectedIdea.feasibility_score !== null
                      ? `${selectedIdea.feasibility_score.toFixed(1)} / 5`
                      : selectedIdea.feasibility_label || "—"}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 p-3">
                  <div className="text-slate-500">實現難易度</div>
                  <div className="mt-0.5 text-base font-bold text-slate-900 dark:text-slate-100">
                    {selectedIdea.difficulty}
                  </div>
                </div>
                <div className="col-span-2 sm:col-span-1 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 p-3">
                  <div className="text-slate-500">類型分類</div>
                  <div className="mt-0.5 text-sm font-bold text-sky-600 dark:text-sky-400">
                    {selectedIdea.category_label}
                  </div>
                </div>
              </div>

              {/* Full Markdown Body */}
              <div
                className={`brief-markdown ${FONT_CLASS[fontScale]} text-slate-700 dark:text-slate-200`}
              >
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    a: ({ href, children }) => (
                      <a
                        href={href}
                        target="_blank"
                        rel="noreferrer"
                        className="text-sky-600 dark:text-sky-400 underline decoration-sky-500/40 break-all"
                      >
                        {children}
                      </a>
                    ),
                  }}
                >
                  {selectedIdea.markdown}
                </ReactMarkdown>
              </div>

              {/* Quick Verified Source Links */}
              {selectedIdea.sources.length > 0 && (
                <div className="pt-4 border-t border-slate-200 dark:border-slate-800 space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
                    快速前往驗證來源
                  </h3>
                  <div className="flex flex-col sm:flex-row sm:flex-wrap gap-2">
                    {selectedIdea.sources.map((src, i) => (
                      <a
                        key={i}
                        href={src.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center justify-between sm:justify-start gap-2 rounded-xl border border-sky-500/30 bg-sky-500/10 px-3.5 py-2 text-xs font-semibold text-sky-700 dark:text-sky-300 hover:bg-sky-500/20 transition-colors"
                      >
                        <span className="truncate">{src.label}</span>
                        <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
