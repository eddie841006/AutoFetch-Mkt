import React from "react";
import { X, CheckCircle2, AlertTriangle, XCircle, Activity } from "lucide-react";
import type { ManifestData, SourceHealthSummary } from "../types/dashboard";
import { formatShortTaipeiTime } from "../utils/format";

interface SourceHealthModalProps {
  open: boolean;
  onClose: () => void;
  manifest: ManifestData | null;
  summary: SourceHealthSummary;
}

export const SourceHealthModal: React.FC<SourceHealthModalProps> = ({
  open,
  onClose,
  manifest,
  summary,
}) => {
  if (!open) return null;

  const entries = Object.entries(manifest?.source_health ?? {}).sort((a, b) => {
    const rank = (s: string) => (s === "failed" ? 0 : s === "partial" ? 1 : 2);
    return rank(a[1].status) - rank(b[1].status) || a[0].localeCompare(b[0]);
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-xs p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="排程爬蟲來源健康度"
        className="w-full max-w-3xl max-h-[85vh] flex flex-col rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#0f172a] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <Activity className="h-5 w-5 text-sky-500" />
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
                排程爬蟲來源健康度（Manifest）
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                快照時間：{formatShortTaipeiTime(manifest?.generated_at_taipei)}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
            aria-label="關閉"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 px-5 py-3.5 bg-slate-50 dark:bg-slate-900/60 border-b border-slate-200 dark:border-slate-800 text-xs">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111a2c] p-3">
            <div className="text-slate-500 dark:text-slate-400">來源正常</div>
            <div className="mt-1 font-num text-lg font-bold text-emerald-600 dark:text-emerald-400">
              {summary.success} / {summary.total}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111a2c] p-3">
            <div className="text-slate-500 dark:text-slate-400">部分／失敗</div>
            <div className="mt-1 font-num text-lg font-bold text-amber-600 dark:text-amber-400">
              {summary.partial} /{" "}
              <span className="text-rose-500">{summary.failed}</span>
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111a2c] p-3">
            <div className="text-slate-500 dark:text-slate-400">精簡壓縮</div>
            <div className="mt-1 font-num text-sm font-bold text-slate-900 dark:text-slate-100">
              {manifest?.raw_total_human ?? "—"} → {manifest?.llm_total_human ?? "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111a2c] p-3">
            <div className="text-slate-500 dark:text-slate-400">體積瘦身率</div>
            <div className="mt-1 font-num text-lg font-bold text-sky-600 dark:text-sky-400">
              {manifest?.size_reduction_pct != null
                ? `-${manifest.size_reduction_pct}%`
                : "—"}
            </div>
          </div>
        </div>

        <div className="overflow-y-auto px-5 py-3">
          {entries.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-500">
              本日無 Manifest 來源健康資料。
            </p>
          ) : (
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-left text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-3 font-medium">資料來源</th>
                  <th className="py-2 px-3 font-medium">狀態</th>
                  <th className="py-2 px-3 font-medium text-right">HTTP</th>
                  <th className="py-2 px-3 font-medium text-right">筆數</th>
                  <th className="py-2 pl-3 font-medium text-right">最後更新（台北）</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {entries.map(([name, info]) => (
                  <tr
                    key={name}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40"
                  >
                    <td className="py-2.5 pr-3 font-num font-semibold text-slate-800 dark:text-slate-200">
                      {name}
                    </td>
                    <td className="py-2.5 px-3">
                      {info.status === "success" ? (
                        <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-medium">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          success
                        </span>
                      ) : info.status === "partial" ? (
                        <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400 font-medium">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          partial
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400 font-medium">
                          <XCircle className="h-3.5 w-3.5" />
                          {info.status}
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-right font-num text-slate-600 dark:text-slate-300">
                      {info.http_status ?? "—"}
                    </td>
                    <td className="py-2.5 px-3 text-right font-num text-slate-600 dark:text-slate-300">
                      {info.records?.toLocaleString() ?? "—"}
                    </td>
                    <td className="py-2.5 pl-3 text-right font-num text-slate-500 dark:text-slate-400">
                      {formatShortTaipeiTime(info.updated_at_taipei)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
};
