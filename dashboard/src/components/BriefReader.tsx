import React, { useEffect, useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ChevronDown,
  ChevronUp,
  Database,
  FileText,
  List,
  Maximize2,
  Minimize2,
  Sparkles,
  Type,
  X,
} from "lucide-react";
import type { BriefSlot } from "../types/dashboard";
import { formatShortTaipeiTime } from "../utils/format";

interface BriefReaderProps {
  title: string;
  slot: BriefSlot | undefined;
  defaultExpanded?: boolean;
}

type FontScale = "sm" | "md" | "lg";

const FONT_SCALE_LABELS: Record<FontScale, string> = {
  sm: "標準",
  md: "舒適",
  lg: "大字",
};

const FONT_SCALE_CLASS: Record<FontScale, string> = {
  sm: "brief-scale-sm",
  md: "brief-scale-md",
  lg: "brief-scale-lg",
};

function slugifyHeading(text: string, idx: number): string {
  const clean = text.replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "");
  return `brief-sec-${idx}-${clean.slice(0, 24) || "section"}`;
}

function extractText(node: React.ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(extractText).join("");
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return extractText(node.props.children);
  }
  return "";
}

/**
 * 行動版自動轉卡片的響應式 Markdown 表格元件：
 * - 桌機 (>= sm)：維持高密度橫向表格
 * - 手機 (< sm)：將每一列轉為清晰的直立式「欄位名：數值」卡片，免左右拖拉
 */
const ResponsiveMarkdownTable: React.FC<{ children?: React.ReactNode }> = ({
  children,
}) => {
  const parsed = useMemo(() => {
    const headers: string[] = [];
    const rows: React.ReactNode[][] = [];

    React.Children.forEach(children, (section) => {
      if (!React.isValidElement<{ children?: React.ReactNode }>(section)) return;
      const tag = section.type;
      if (tag === "thead") {
        React.Children.forEach(section.props.children, (tr) => {
          if (!React.isValidElement<{ children?: React.ReactNode }>(tr)) return;
          React.Children.forEach(tr.props.children, (th) => {
            if (!React.isValidElement<{ children?: React.ReactNode }>(th)) return;
            headers.push(extractText(th.props.children).trim());
          });
        });
      } else if (tag === "tbody") {
        React.Children.forEach(section.props.children, (tr) => {
          if (!React.isValidElement<{ children?: React.ReactNode }>(tr)) return;
          const cells: React.ReactNode[] = [];
          React.Children.forEach(tr.props.children, (td) => {
            if (!React.isValidElement<{ children?: React.ReactNode }>(td)) return;
            cells.push(td.props.children);
          });
          if (cells.length > 0) rows.push(cells);
        });
      }
    });

    return { headers, rows };
  }, [children]);

  const canRenderCards = parsed.headers.length >= 2 && parsed.rows.length > 0;

  return (
    <div className="my-3.5">
      {/* Desktop table view */}
      <div
        className={`${
          canRenderCards ? "hidden sm:block" : "block"
        } overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800`}
      >
        <table>{children}</table>
      </div>

      {/* Mobile card stack view */}
      {canRenderCards && (
        <div className="sm:hidden space-y-2.5">
          {parsed.rows.map((cells, rowIdx) => (
            <div
              key={rowIdx}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/80 dark:bg-slate-900/65 p-3 space-y-1.5"
            >
              {/* First cell as prominent card header */}
              <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-slate-200/80 dark:border-slate-800/80">
                <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                  {parsed.headers[0]}
                </span>
                <span className="text-sm font-bold text-slate-900 dark:text-slate-50 text-right">
                  {cells[0]}
                </span>
              </div>

              {/* Remaining columns as clean key-value rows */}
              <div className="space-y-1.5 pt-0.5">
                {cells.slice(1).map((cellContent, colOffset) => {
                  const colIdx = colOffset + 1;
                  const headerLabel = parsed.headers[colIdx] ?? `欄位 ${colIdx + 1}`;
                  return (
                    <div
                      key={colIdx}
                      className="flex items-start justify-between gap-3 text-[13px] leading-snug"
                    >
                      <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400 pt-0.5">
                        {headerLabel}
                      </span>
                      <span className="text-right font-num text-slate-800 dark:text-slate-100 break-words min-w-0">
                        {cellContent}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export const BriefReader: React.FC<BriefReaderProps> = ({
  title,
  slot,
  defaultExpanded = true,
}) => {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [readerOpen, setReaderOpen] = useState(false);
  const [fontScale, setFontScale] = useState<FontScale>(() => {
    const saved = localStorage.getItem("af_brief_font_scale") as FontScale | null;
    if (saved === "sm" || saved === "md" || saved === "lg") return saved;
    return "md";
  });

  useEffect(() => {
    localStorage.setItem("af_brief_font_scale", fontScale);
  }, [fontScale]);

  // Lock background scroll when fullscreen reader modal is open
  useEffect(() => {
    if (!readerOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setReaderOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [readerOpen]);

  const headings = useMemo(() => {
    if (!slot?.markdown) return [];
    const list: Array<{ id: string; text: string }> = [];
    const lines = slot.markdown.split(/\r?\n/);
    let idx = 0;
    for (const line of lines) {
      const m = line.match(/^##\s+(.+)$/);
      if (m) {
        const cleanText = m[1].replace(/\*\*/g, "").replace(/`/g, "").trim();
        list.push({ id: slugifyHeading(cleanText, idx), text: cleanText });
        idx += 1;
      }
    }
    return list;
  }, [slot?.markdown]);

  if (!slot || !slot.available) {
    return (
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4 sm:p-5">
        <div className="flex items-center gap-2 text-slate-500 dark:text-slate-400">
          <FileText className="h-4 w-4" />
          <h3 className="text-sm font-semibold">{title}</h3>
        </div>
        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
          本日此領域尚未同步簡報或數據卡檔案。
        </p>
      </section>
    );
  }

  const isGemini = slot.source_type === "gemini_brief";
  const displayTitle = slot.frontmatter.title || title;

  const cycleFontScale = () => {
    setFontScale((cur) => (cur === "sm" ? "md" : cur === "md" ? "lg" : "sm"));
  };

  const renderMarkdownContent = (idPrefix: string) => {
    let h2Index = 0;
    return (
      <div
        className={`brief-markdown ${FONT_SCALE_CLASS[fontScale]} text-slate-700 dark:text-slate-200`}
      >
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            h2: ({ children }) => {
              const text = extractText(children).trim();
              const id = `${idPrefix}-${slugifyHeading(text, h2Index)}`;
              h2Index += 1;
              return (
                <h2 id={id} className="scroll-mt-28">
                  {children}
                </h2>
              );
            },
            table: ({ children }) => (
              <ResponsiveMarkdownTable>{children}</ResponsiveMarkdownTable>
            ),
            a: ({ href, children }) => (
              <a
                href={href}
                target="_blank"
                rel="noreferrer"
                className="text-sky-600 dark:text-sky-400 underline decoration-sky-500/40 hover:decoration-sky-400 break-all"
              >
                {children}
              </a>
            ),
          }}
        >
          {slot.markdown}
        </ReactMarkdown>
      </div>
    );
  };

  const renderTocBar = (idPrefix: string) => {
    if (headings.length < 2) return null;
    return (
      <div className="flex items-center gap-1.5 overflow-x-auto pb-2 mb-3 border-b border-slate-200/70 dark:border-slate-800/80 no-scrollbar">
        <span className="inline-flex items-center gap-1 shrink-0 text-[11px] font-semibold text-slate-400 mr-1">
          <List className="h-3.5 w-3.5" />
          章節
        </span>
        {headings.map((h) => (
          <button
            key={h.id}
            type="button"
            onClick={() => {
              const target = document.getElementById(`${idPrefix}-${h.id}`);
              target?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
            className="shrink-0 rounded-full border border-slate-200 dark:border-slate-700/80 bg-slate-50 dark:bg-slate-900/70 px-2.5 py-1 text-[11px] font-medium text-slate-600 dark:text-slate-300 hover:border-sky-500/60 hover:text-sky-600 dark:hover:text-sky-300 transition-colors cursor-pointer"
          >
            {h.text.length > 16 ? `${h.text.slice(0, 16)}…` : h.text}
          </button>
        ))}
      </div>
    );
  };

  return (
    <>
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] shadow-xs overflow-hidden">
        {/* Header Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 px-3.5 sm:px-5 py-3.5 border-b border-slate-200/80 dark:border-slate-800/80">
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="flex-1 text-left cursor-pointer group"
          >
            <div className="flex flex-wrap items-center gap-2">
              {isGemini ? (
                <span className="inline-flex items-center gap-1 rounded-md bg-sky-500/15 border border-sky-500/30 px-2 py-0.5 text-[11px] font-semibold text-sky-700 dark:text-sky-300">
                  <Sparkles className="h-3 w-3" />
                  Gemini 簡報
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-md bg-amber-500/15 border border-amber-500/30 px-2 py-0.5 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                  <Database className="h-3 w-3" />
                  Muse 數據卡
                </span>
              )}
              {slot.frontmatter.date && (
                <span className="font-num rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                  {slot.frontmatter.date}
                </span>
              )}
              {slot.frontmatter.generated_at_taipei && (
                <span className="font-num hidden md:inline text-[11px] text-slate-500 dark:text-slate-400">
                  更新：{formatShortTaipeiTime(slot.frontmatter.generated_at_taipei)}
                </span>
              )}
            </div>
            <h3 className="mt-1.5 text-sm sm:text-base font-bold text-slate-900 dark:text-slate-100 group-hover:text-sky-500 transition-colors leading-snug">
              {displayTitle}
            </h3>
          </button>

          {/* Action Toolbar (touch-friendly on mobile) */}
          <div className="flex items-center gap-2 self-end sm:self-center">
            {expanded && (
              <button
                type="button"
                onClick={cycleFontScale}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-sky-500/60 cursor-pointer"
                title="切換簡報字體大小"
              >
                <Type className="h-3.5 w-3.5 text-sky-500" />
                <span>{FONT_SCALE_LABELS[fontScale]}</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setReaderOpen(true)}
              className="inline-flex items-center gap-1 rounded-lg border border-sky-500/35 bg-sky-500/10 px-2.5 py-1.5 text-xs font-semibold text-sky-700 dark:text-sky-300 hover:bg-sky-500/20 cursor-pointer"
              title="全螢幕專注閱讀模式（適合手機）"
            >
              <Maximize2 className="h-3.5 w-3.5" />
              <span>專注閱讀</span>
            </button>

            <button
              type="button"
              onClick={() => setExpanded((prev) => !prev)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 hover:border-sky-500/60 cursor-pointer"
            >
              <span>{expanded ? "收合" : "展開"}</span>
              {expanded ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </button>
          </div>
        </div>

        {expanded && (
          <div className="px-3.5 sm:px-7 py-4 sm:py-5">
            {renderTocBar("inline")}
            {renderMarkdownContent("inline")}
          </div>
        )}
      </section>

      {/* Fullscreen Mobile-First Reader Modal */}
      {readerOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={displayTitle}
          className="fixed inset-0 z-50 flex flex-col bg-white dark:bg-[#080c14]"
        >
          {/* Sticky Reader Top Bar */}
          <div className="sticky top-0 z-10 flex items-center justify-between gap-2 px-3.5 sm:px-6 py-3 border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-[#080c14]/95 backdrop-blur-md">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5">
                <span className="text-[11px] font-semibold text-sky-600 dark:text-sky-400">
                  {isGemini ? "Gemini 簡報" : "Muse 數據卡"}
                </span>
                {slot.frontmatter.date && (
                  <span className="font-num text-[11px] text-slate-500">
                    · {slot.frontmatter.date}
                  </span>
                )}
              </div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-slate-100 truncate">
                {displayTitle}
              </h2>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={cycleFontScale}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 cursor-pointer"
              >
                <Type className="h-3.5 w-3.5 text-sky-500" />
                {FONT_SCALE_LABELS[fontScale]}
              </button>
              <button
                type="button"
                onClick={() => setReaderOpen(false)}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 px-2.5 py-1.5 text-xs font-bold cursor-pointer"
                aria-label="關閉專注閱讀"
              >
                <Minimize2 className="h-3.5 w-3.5 hidden sm:inline" />
                <X className="h-4 w-4 sm:hidden" />
                <span className="hidden sm:inline">離開</span>
              </button>
            </div>
          </div>

          {/* Scrollable Reader Body */}
          <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4">
            <div className="max-w-3xl mx-auto pb-16">
              {renderTocBar("modal")}
              {renderMarkdownContent("modal")}
            </div>
          </div>
        </div>
      )}
    </>
  );
};
