import type { ReactNode } from "react";

const TONES: Record<string, string> = {
  green: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
  amber: "bg-amber-50 text-amber-700 ring-1 ring-amber-200",
  red: "bg-rose-50 text-rose-700 ring-1 ring-rose-200",
  blue: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  slate: "bg-slate-100 text-slate-600 ring-1 ring-slate-200",
  violet: "bg-violet-50 text-violet-700 ring-1 ring-violet-200",
};

function toneFor(value: string): string {
  const normalized = (value || "").toUpperCase();
  if (["PASSED", "SUCCESS", "OK", "APPROVED", "RESOLVED", "ACTIVE", "COMPLETED", "HEALTHY"].includes(normalized)) return "green";
  if (["WARNING", "ACKNOWLEDGED", "PENDING", "RUNNING", "MEDIUM", "UNTESTED"].includes(normalized)) return "amber";
  if (["FAILED", "ERROR", "REJECTED", "CRITICAL", "HIGH", "INACTIVE"].includes(normalized)) return "red";
  if (["LOW"].includes(normalized)) return "slate";
  if (["OPEN"].includes(normalized)) return "blue";
  return "slate";
}

export function StatusBadge({ value, label, tone }: { value: string; label?: ReactNode; tone?: string }) {
  const normalized = (value || "").toUpperCase();
  return (
    <span className={`badge ${TONES[tone || toneFor(normalized)] || TONES.slate}`}>
      {label ?? normalized.replace(/_/g, " ")}
    </span>
  );
}

export function ScoreBadge({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined) return <span className="text-slate-400">—</span>;
  const tone = score >= 95 ? "green" : score >= 80 ? "amber" : "red";
  return <span className={`badge ${TONES[tone]}`}>{score.toFixed(1)}%</span>;
}
