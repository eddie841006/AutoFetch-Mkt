import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ChevronDown, ChevronUp, FileText, Sparkles, Database } from "lucide-react";
import type { BriefSlot } from "../types/dashboard";
import { formatShortTaipeiTime } from "../utils/format";

interface BriefReaderProps {
  title: string;
  slot: BriefSlot | undefined;
  defaultExpanded?: boolean;
}

export const BriefReader: React.FC<BriefReaderProps> = ({
  title,
  slot,
  defaultExpanded = true,
}) => {
  const [expanded, setExpanded] = useState(defaultExpanded);

  if (!slot || !slot.available) {
    return (
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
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

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] shadow-xs overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full flex flex-wrap items-center justify-between gap-3 px-5 py-4 text-left border-b border-slate-200/80 dark:border-slate-800/80 hover:bg-slate-50/70 dark:hover:bg-slate-800/30 transition-colors cursor-pointer"
      >
        <div className="flex flex-wrap items-center gap-2.5">
          {isGemini ? (
            <span className="inline-flex items-center gap-1 rounded-md bg-sky-500/15 border border-sky-500/30 px-2 py-0.5 text-[11px] font-semibold text-sky-700 dark:text-sky-300">
              <Sparkles className="h-3 w-3" />
              Gemini 每日簡報
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-md bg-amber-500/15 border border-amber-500/30 px-2 py-0.5 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
              <Database className="h-3 w-3" />
              Muse 原始數據卡（待同步 Gemini 簡報）
            </span>
          )}
          <h3 className="text-sm sm:text-base font-bold text-slate-900 dark:text-slate-100">
            {slot.frontmatter.title || title}
          </h3>
        </div>

        <div className="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
          {slot.frontmatter.date && (
            <span className="font-num rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-semibold text-slate-600 dark:text-slate-300">
              {slot.frontmatter.date}
            </span>
          )}
          {slot.frontmatter.generated_at_taipei && (
            <span className="font-num hidden sm:inline">
              更新：{formatShortTaipeiTime(slot.frontmatter.generated_at_taipei)}
            </span>
          )}
          <span className="inline-flex items-center gap-1 font-medium text-sky-600 dark:text-sky-400">
            {expanded ? "收合全文" : "展開全文"}
            {expanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </span>
        </div>
      </button>

      {expanded && (
        <div className="px-5 sm:px-7 py-5 text-slate-700 dark:text-slate-200 brief-markdown">
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              table: ({ children }) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 my-3">
                  <table>{children}</table>
                </div>
              ),
              a: ({ href, children }) => (
                <a
                  href={href}
                  target="_blank"
                  rel="noreferrer"
                  className="text-sky-600 dark:text-sky-400 underline decoration-sky-500/40 hover:decoration-sky-400"
                >
                  {children}
                </a>
              ),
            }}
          >
            {slot.markdown}
          </ReactMarkdown>
        </div>
      )}
    </section>
  );
};
