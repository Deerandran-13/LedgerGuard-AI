interface StatusBadgeProps {
  value: string;
}

const STYLE_MAP: Record<string, string> = {
  matched: "bg-emerald-50 text-emerald-700 border-emerald-200",
  matched_with_tolerance: "bg-emerald-50 text-emerald-700 border-emerald-200",
  partially_matched: "bg-amber-50 text-amber-700 border-amber-200",
  mismatched: "bg-rose-50 text-rose-700 border-rose-200",
  insufficient_documents: "bg-slate-100 text-slate-700 border-slate-300",
  verified: "bg-emerald-50 text-emerald-700 border-emerald-200",
  approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
  completed: "bg-emerald-50 text-emerald-700 border-emerald-200",
  corrected: "bg-cyan-50 text-cyan-700 border-cyan-200",
  healthy: "bg-emerald-50 text-emerald-700 border-emerald-200",
  connected: "bg-emerald-50 text-emerald-700 border-emerald-200",
  uploaded: "bg-sky-50 text-sky-700 border-sky-200",
  processing: "bg-blue-50 text-blue-700 border-blue-200",
  low: "bg-sky-50 text-sky-700 border-sky-200",
  pending: "bg-amber-50 text-amber-700 border-amber-200",
  needs_review: "bg-amber-50 text-amber-700 border-amber-200",
  medium: "bg-amber-50 text-amber-700 border-amber-200",
  mock_extracted: "bg-cyan-50 text-cyan-700 border-cyan-200",
  flagged: "bg-rose-50 text-rose-700 border-rose-200",
  failed: "bg-rose-50 text-rose-700 border-rose-200",
  rejected: "bg-rose-50 text-rose-700 border-rose-200",
  high: "bg-rose-50 text-rose-700 border-rose-200",
  critical: "bg-red-100 text-red-800 border-red-300",
  unhealthy: "bg-red-100 text-red-800 border-red-300",
};

export function StatusBadge({ value }: StatusBadgeProps) {
  const key = value.toLowerCase();
  const classes =
    STYLE_MAP[key] ?? "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${classes}`}
    >
      {value.replace(/_/g, " ")}
    </span>
  );
}
