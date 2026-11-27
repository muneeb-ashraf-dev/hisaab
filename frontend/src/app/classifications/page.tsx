"use client";

import { useMemo, useState } from "react";
import { Check, ChevronLeft, ChevronRight, Loader2, Search, Sparkles } from "lucide-react";
import { toast } from "sonner";

import { Field, NativeSelect } from "@/components/select-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, Pill } from "@/components/ui-extras";
import { api, buildQuery, errorMessage } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/hooks";
import type { ClassificationConfidence, ClassificationSuggestion, ExpenseType, Page } from "@/lib/types";

const PAGE_SIZE = 25;
const TYPE_LABEL: Record<ExpenseType, string> = {
  need: "Need",
  want: "Want",
  unclassified: "Unclassified",
};

function confidenceStyle(confidence: ClassificationConfidence) {
  if (confidence === "high") return "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300";
  if (confidence === "medium") return "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-300";
  return "border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300";
}

export default function ClassificationsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [confidence, setConfidence] = useState("");
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [edits, setEdits] = useState<Record<string, ExpenseType>>({});
  const [saving, setSaving] = useState(false);
  const debouncedSearch = useDebounced(search, 300);
  const path = useMemo(
    () => `/classifications/suggestions${buildQuery({
      page,
      page_size: PAGE_SIZE,
      search: debouncedSearch || undefined,
      suggested_type: type || undefined,
      confidence: confidence || undefined,
    })}`,
    [page, debouncedSearch, type, confidence]
  );
  const suggestions = useApi<Page<ClassificationSuggestion>>(path);
  const status = useApi<{ total_expenses: number; classified_expenses: number; pending: number }>("/classifications/review-status");
  const rows = suggestions.data?.items ?? [];
  const meta = suggestions.data?.meta;
  const selectedRows = rows.filter((row) => selected[row.transaction_id]);
  const isAllSelected = rows.length > 0 && selectedRows.length === rows.length;

  const refresh = () => {
    suggestions.refresh();
    status.refresh();
  };

  const approveRows = async (items: ClassificationSuggestion[]) => {
    if (!items.length) return;
    setSaving(true);
    try {
      const result = await api<{ applied_count: number; skipped_count: number }>("/classifications/approve", {
        method: "POST",
        body: JSON.stringify({
          items: items.map((row) => ({
            transaction_id: row.transaction_id,
            expense_type: edits[row.transaction_id] ?? row.suggested_type,
          })),
        }),
      });
      toast.success(`${result.applied_count} classification${result.applied_count === 1 ? "" : "s"} approved`);
      setSelected({});
      setEdits({});
      refresh();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const approveAll = async () => {
    setSaving(true);
    try {
      const result = await api<{ applied_count: number }>("/classifications/approve-all", { method: "POST" });
      toast.success(`${result.applied_count} pending suggestion${result.applied_count === 1 ? "" : "s"} approved`);
      setSelected({});
      setEdits({});
      refresh();
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Needs & Wants"
        title="Review expense suggestions"
        description="Suggestions use transaction descriptions and clear category rules. Review each choice before it is saved; ambiguous expenses stay unclassified."
        actions={
          <Button onClick={approveAll} disabled={saving || (status.data?.pending ?? 0) === 0}>
            {saving ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
            Approve all pending
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="surface p-4"><p className="text-xs text-muted-foreground">Expense records</p><p className="mt-1 text-xl font-semibold">{status.data?.total_expenses ?? "—"}</p></div>
        <div className="surface p-4"><p className="text-xs text-muted-foreground">Classified</p><p className="mt-1 text-xl font-semibold">{status.data?.classified_expenses ?? "—"}</p></div>
        <div className="surface p-4"><p className="text-xs text-muted-foreground">Awaiting review</p><p className="mt-1 text-xl font-semibold">{status.data?.pending ?? "—"}</p></div>
      </div>

      <div className="surface space-y-4 p-4">
        <div className="grid gap-3 md:grid-cols-[minmax(220px,1fr)_180px_180px_auto] md:items-end">
          <Field label="Search transactions">
            <div className="relative">
              <Search className="absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input className="pl-8" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Description or category" />
            </div>
          </Field>
          <Field label="Suggested type">
            <NativeSelect value={type} onChange={(value) => { setType(value); setPage(1); }} placeholder="All types" options={Object.entries(TYPE_LABEL).map(([value, label]) => ({ value, label }))} />
          </Field>
          <Field label="Confidence">
            <NativeSelect value={confidence} onChange={(value) => { setConfidence(value); setPage(1); }} placeholder="All confidence" options={["high", "medium", "low"].map((value) => ({ value, label: `${value[0].toUpperCase()}${value.slice(1)} confidence` }))} />
          </Field>
          <Button variant="outline" disabled={!selectedRows.length || saving} onClick={() => approveRows(selectedRows)}>
            {saving ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
            Approve selected ({selectedRows.length})
          </Button>
        </div>

        {suggestions.error ? <ErrorState message={suggestions.error} onRetry={suggestions.refresh} /> : null}
        <div className="overflow-hidden rounded-xl border border-border/70">
          {suggestions.loading ? <div className="p-4"><LoadingBlock rows={5} /></div> : rows.length ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] border-collapse text-left text-sm">
                <thead><tr className="border-b border-border/70 bg-muted/30 text-[10px] uppercase tracking-[0.12em] text-muted-foreground">
                  <th className="w-10 px-3 py-2.5"><input type="checkbox" aria-label="Select all visible suggestions" checked={isAllSelected} onChange={(event) => setSelected((current) => ({ ...current, ...Object.fromEntries(rows.map((row) => [row.transaction_id, event.target.checked])) }))} /></th>
                  <th className="px-3 py-2.5">Transaction</th><th className="px-3 py-2.5">Amount</th><th className="px-3 py-2.5">Date</th><th className="px-3 py-2.5">Category</th><th className="px-3 py-2.5">Suggestion</th><th className="px-3 py-2.5">Confidence</th><th className="px-3 py-2.5">Action</th>
                </tr></thead>
                <tbody className="divide-y divide-border/60">
                  {rows.map((row) => <tr key={row.transaction_id} className="hover:bg-muted/20">
                    <td className="px-3 py-3"><input type="checkbox" aria-label={`Select ${row.description}`} checked={Boolean(selected[row.transaction_id])} onChange={(event) => setSelected((current) => ({ ...current, [row.transaction_id]: event.target.checked }))} /></td>
                    <td className="max-w-[240px] px-3 py-3"><p className="truncate font-medium">{row.description}</p><p className="truncate text-[11px] text-muted-foreground">{row.merchant_or_payee || row.account_name}</p></td>
                    <td className="money whitespace-nowrap px-3 py-3">{formatMoney(row.amount)}</td>
                    <td className="whitespace-nowrap px-3 py-3 text-xs text-muted-foreground">{formatDate(row.transaction_date)}</td>
                    <td className="px-3 py-3 text-xs text-muted-foreground">{row.category_name ?? "Uncategorized"}</td>
                    <td className="px-3 py-3"><NativeSelect aria-label={`Classification for ${row.description}`} value={edits[row.transaction_id] ?? row.suggested_type} onChange={(value) => setEdits((current) => ({ ...current, [row.transaction_id]: value as ExpenseType }))} options={Object.entries(TYPE_LABEL).map(([value, label]) => ({ value, label }))} /></td>
                    <td className="px-3 py-3"><Pill className={confidenceStyle(row.confidence)}>{row.confidence[0].toUpperCase()}{row.confidence.slice(1)}</Pill></td>
                    <td className="px-3 py-3"><Button size="sm" onClick={() => approveRows([row])} disabled={saving}><Check className="size-3.5" />Approve</Button></td>
                  </tr>)}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState icon={Sparkles} title="No pending suggestions" description={status.data?.classified_expenses ? "All existing expenses have been reviewed. New or unclassified expenses can be classified here." : "No expense records were found to review."} />
          )}
          {meta && rows.length ? <div className="flex items-center justify-between border-t border-border/70 bg-muted/20 px-3 py-2">
            <p className="text-xs text-muted-foreground">Page {meta.page} of {meta.total_pages} · {meta.total} pending</p>
            <div className="flex gap-1"><Button variant="ghost" size="icon-sm" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}><ChevronLeft /></Button><Button variant="ghost" size="icon-sm" aria-label="Next page" disabled={page >= meta.total_pages} onClick={() => setPage((current) => current + 1)}><ChevronRight /></Button></div>
          </div> : null}
        </div>
      </div>
    </div>
  );
}
