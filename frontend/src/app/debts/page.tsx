"use client";

import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowDownLeft, ArrowUpRight, CalendarClock, HandCoins, Loader2, Pencil, Plus } from "lucide-react";
import { toast } from "sonner";

import { Field, NativeSelect } from "@/components/select-field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, Pill, StatCard } from "@/components/ui-extras";
import { api, errorMessage } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { useApi, useReferenceData } from "@/lib/hooks";
import type { Debt, DebtDashboard } from "@/lib/types";

const debtSchema = z.object({
  title: z.string().trim().min(1, "Enter a title").max(140),
  direction: z.enum(["borrowed", "lent"]),
  person_name: z.string().trim().min(1, "Enter a person or organization").max(160),
  original_amount: z.string().min(1, "Enter an amount").refine((value) => Number(value) > 0, "Amount must be positive"),
  start_date: z.string().min(1, "Choose a date"),
  due_date: z.string().optional(),
  account_id: z.string().min(1, "Choose an account"),
  description: z.string().optional(),
});
const eventSchema = z.object({
  amount: z.string().min(1, "Enter an amount").refine((value) => Number(value) > 0, "Amount must be positive"),
  event_date: z.string().min(1, "Choose a date"),
  account_id: z.string().min(1, "Choose an account"),
  description: z.string().trim().min(1, "Add a description").max(255),
  reference: z.string().optional(),
});
type DebtValues = z.infer<typeof debtSchema>;
type EventValues = z.infer<typeof eventSchema>;

function todayISO() { return new Date().toISOString().slice(0, 10); }

const STATUS_STYLES: Record<string, string> = {
  active: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300",
  partially_paid: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-300",
  paid: "border-border bg-muted text-muted-foreground",
  overdue: "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-900 dark:bg-rose-950 dark:text-rose-300",
};

export default function DebtsPage() {
  const { accounts } = useReferenceData();
  const { data, loading, error, refresh } = useApi<DebtDashboard>("/debts/summary");
  const [debtOpen, setDebtOpen] = useState(false);
  const [editing, setEditing] = useState<Debt | null>(null);
  const [eventFor, setEventFor] = useState<Debt | null>(null);
  const [search, setSearch] = useState("");
  const [directionFilter, setDirectionFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const debtForm = useForm<DebtValues>({ resolver: zodResolver(debtSchema), defaultValues: { title: "", direction: "borrowed", person_name: "", original_amount: "", start_date: todayISO(), due_date: "", account_id: "", description: "" } });
  const eventForm = useForm<EventValues>({ resolver: zodResolver(eventSchema), defaultValues: { amount: "", event_date: todayISO(), account_id: "", description: "", reference: "" } });
  const activeAccounts = accounts.filter((account) => account.is_active);
  const filteredDebts = useMemo(() => {
    const query = search.trim().toLocaleLowerCase();
    return (data?.debts ?? []).filter((debt) => {
      const matchesSearch = !query || `${debt.title} ${debt.person_name} ${debt.description ?? ""}`.toLocaleLowerCase().includes(query);
      return matchesSearch && (directionFilter === "all" || debt.direction === directionFilter) && (statusFilter === "all" || debt.status === statusFilter);
    });
  }, [data?.debts, directionFilter, search, statusFilter]);

  const openCreate = () => {
    setEditing(null);
    debtForm.reset({ title: "", direction: "borrowed", person_name: "", original_amount: "", start_date: todayISO(), due_date: "", account_id: activeAccounts[0]?.id ?? "", description: "" });
    setDebtOpen(true);
  };
  const openEdit = (debt: Debt) => {
    setEditing(debt);
    debtForm.reset({ title: debt.title, direction: debt.direction, person_name: debt.person_name, original_amount: debt.original_amount, start_date: debt.start_date, due_date: debt.due_date ?? "", account_id: activeAccounts[0]?.id ?? "", description: debt.description ?? "" });
    setDebtOpen(true);
  };
  const openEvent = (debt: Debt) => {
    setEventFor(debt);
    eventForm.reset({ amount: "", event_date: todayISO(), account_id: activeAccounts[0]?.id ?? "", description: debt.direction === "borrowed" ? "Principal repayment" : "Principal collection", reference: "" });
  };

  const submitDebt = debtForm.handleSubmit(async (values) => {
    const common = { title: values.title, person_name: values.person_name, due_date: values.due_date || null, description: values.description || null };
    try {
      if (editing) {
        await api(`/debts/${editing.id}`, { method: "PATCH", body: JSON.stringify(common) });
        toast.success("Debt details updated");
      } else {
        await api("/debts", { method: "POST", body: JSON.stringify({ ...values, due_date: values.due_date || null, description: values.description || null }) });
        toast.success("Debt record created");
      }
      setDebtOpen(false);
      refresh();
    } catch (err) { toast.error(errorMessage(err)); }
  });

  const submitEvent = eventForm.handleSubmit(async (values) => {
    if (!eventFor) return;
    try {
      await api(`/debts/${eventFor.id}/events`, { method: "POST", body: JSON.stringify({ ...values, reference: values.reference || null }) });
      toast.success(eventFor.direction === "borrowed" ? "Repayment recorded" : "Collection recorded");
      setEventFor(null);
      refresh();
    } catch (err) { toast.error(errorMessage(err)); }
  });

  const dashboard = data;
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Planning" title="Debt management" description="Track borrowed and lent principal, due dates and account movements." actions={<Button onClick={openCreate}><Plus className="size-4" />New debt record</Button>} />
      {error ? <ErrorState message={error} onRetry={refresh} /> : null}
      {loading && !dashboard ? <LoadingBlock rows={4} /> : dashboard ? <>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
          <StatCard label="Total borrowed" value={formatMoney(dashboard.total_borrowed)} />
          <StatCard label="Outstanding debt" value={formatMoney(dashboard.outstanding_debt)} tone="negative" />
          <StatCard label="Total lent" value={formatMoney(dashboard.total_lent)} />
          <StatCard label="Receivables" value={formatMoney(dashboard.outstanding_receivables)} tone="positive" />
          <StatCard label="Repaid" value={formatMoney(dashboard.total_repaid)} hint="Principal" />
          <StatCard label="Collected" value={formatMoney(dashboard.total_collected)} hint="Principal" />
        </div>
        {dashboard.overdue.length || dashboard.upcoming_due.length ? <div className="grid gap-3 md:grid-cols-2">
          <section className="surface p-4"><h2 className="mb-2 flex items-center gap-2 text-sm font-semibold"><CalendarClock className="size-4 text-rose-600" />Overdue</h2>{dashboard.overdue.length ? <ul className="space-y-2">{dashboard.overdue.map((debt) => <li key={debt.id} className="flex justify-between gap-3 text-xs"><span>{debt.title} · {debt.person_name}</span><span className="money">{formatMoney(debt.outstanding_amount)}</span></li>)}</ul> : <p className="text-xs text-muted-foreground">Nothing overdue.</p>}</section>
          <section className="surface p-4"><h2 className="mb-2 flex items-center gap-2 text-sm font-semibold"><CalendarClock className="size-4 text-amber-600" />Due in 30 days</h2>{dashboard.upcoming_due.length ? <ul className="space-y-2">{dashboard.upcoming_due.map((debt) => <li key={debt.id} className="flex justify-between gap-3 text-xs"><span>{debt.title} · {formatDate(debt.due_date)}</span><span className="money">{formatMoney(debt.outstanding_amount)}</span></li>)}</ul> : <p className="text-xs text-muted-foreground">Nothing due soon.</p>}</section>
        </div> : null}
        <section className="surface grid gap-3 p-3 sm:grid-cols-[minmax(12rem,1fr)_10rem_10rem]">
          <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search title, person, or description" aria-label="Search debts" />
          <NativeSelect value={directionFilter} onChange={setDirectionFilter} options={[{ value: "all", label: "All directions" }, { value: "borrowed", label: "Borrowed" }, { value: "lent", label: "Lent" }]} />
          <NativeSelect value={statusFilter} onChange={setStatusFilter} options={[{ value: "all", label: "All statuses" }, { value: "active", label: "Active" }, { value: "partially_paid", label: "Partially paid" }, { value: "overdue", label: "Overdue" }, { value: "paid", label: "Paid" }]} />
        </section>
        {filteredDebts.length ? <div className="grid gap-4 lg:grid-cols-2">
          {filteredDebts.map((debt) => <article key={debt.id} className="surface p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h2 className="truncate text-sm font-semibold">{debt.title}</h2><Pill className={STATUS_STYLES[debt.status]}>{debt.status.replace("_", " ")}</Pill></div><p className="mt-1 text-xs text-muted-foreground">{debt.direction === "borrowed" ? "Borrowed from" : "Lent to"} {debt.person_name} · Started {formatDate(debt.start_date)}</p></div>
              <Button size="icon-sm" variant="ghost" title="Edit debt details" onClick={() => openEdit(debt)}><Pencil className="size-3.5" /></Button>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-2"><div><p className="text-[10px] uppercase text-muted-foreground">Original</p><p className="money mt-1 text-sm font-semibold">{formatMoney(debt.original_amount)}</p></div><div className="text-right"><p className="text-[10px] uppercase text-muted-foreground">Outstanding</p><p className="money mt-1 text-sm font-semibold">{formatMoney(debt.outstanding_amount)}</p></div></div>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.min((1 - Number(debt.outstanding_amount) / Number(debt.original_amount)) * 100, 100)}%` }} /></div>
            <div className="mt-3 flex items-center justify-between gap-2"><span className="text-xs text-muted-foreground">{debt.due_date ? `Due ${formatDate(debt.due_date)}` : "No due date"}</span>{debt.outstanding_amount !== "0.00" ? <Button size="sm" variant="outline" onClick={() => openEvent(debt)}>{debt.direction === "borrowed" ? <ArrowUpRight className="size-3.5" /> : <ArrowDownLeft className="size-3.5" />}{debt.direction === "borrowed" ? "Record repayment" : "Record collection"}</Button> : null}</div>
            {debt.events.length ? <details className="mt-3 border-t border-border/70 pt-2"><summary className="cursor-pointer text-xs font-medium text-muted-foreground">Movement history ({debt.events.length})</summary><ul className="mt-2 space-y-2">{debt.events.map((event) => <li key={event.id} className="flex items-center justify-between gap-3 text-[11px]"><span className="min-w-0 truncate text-muted-foreground">{formatDate(event.event_date)} · {event.description} · {event.account_name}</span><span className="money shrink-0">{formatMoney(event.amount)}</span></li>)}</ul></details> : null}
          </article>)}
        </div> : dashboard.debts.length ? <EmptyState icon={HandCoins} title="No matching debts" description="Try changing the search or filters." /> : <EmptyState icon={HandCoins} title="No debt records" description="Add money borrowed or lent to track principal balances and repayment dates." action={<Button size="sm" onClick={openCreate}><Plus className="size-3.5" />Add first record</Button>} />}
      </> : null}

      <Dialog open={debtOpen} onOpenChange={setDebtOpen}><DialogContent className="sm:max-w-lg"><DialogHeader><DialogTitle>{editing ? "Edit debt details" : "New debt record"}</DialogTitle><DialogDescription>{editing ? "Principal and direction stay tied to the original account movement." : "The starting principal updates the selected account balance without becoming income or spending."}</DialogDescription></DialogHeader>
        <form onSubmit={submitDebt} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2"><Field label="Title" required><Input {...debtForm.register("title")} placeholder="e.g. Family loan" /></Field><Field label="Direction" required><NativeSelect value={debtForm.watch("direction")} disabled={Boolean(editing)} onChange={(value) => debtForm.setValue("direction", value as DebtValues["direction"])} options={[{ value: "borrowed", label: "Borrowed" }, { value: "lent", label: "Lent" }]} /></Field></div>
          <Field label="Person or organization" required><Input {...debtForm.register("person_name")} /></Field>
          {!editing ? <div className="grid gap-3 sm:grid-cols-2"><Field label="Principal amount (PKR)" required><Input type="number" step="0.01" min="0" {...debtForm.register("original_amount")} /></Field><Field label="Account" required><NativeSelect value={debtForm.watch("account_id")} onChange={(value) => debtForm.setValue("account_id", value)} options={activeAccounts.map((account) => ({ value: account.id, label: account.name }))} placeholder="Choose account" /></Field></div> : null}
          {!editing ? <Field label="Start date" required><Input type="date" {...debtForm.register("start_date")} /></Field> : null}
          <Field label="Due date"><Input type="date" {...debtForm.register("due_date")} /></Field>
          <Field label="Description"><Textarea rows={3} {...debtForm.register("description")} /></Field>
          <DialogFooter><Button type="button" variant="outline" onClick={() => setDebtOpen(false)}>Cancel</Button><Button type="submit" disabled={debtForm.formState.isSubmitting}>{debtForm.formState.isSubmitting ? <Loader2 className="size-4 animate-spin" /> : null}{editing ? "Save details" : "Create record"}</Button></DialogFooter>
        </form>
      </DialogContent></Dialog>

      <Dialog open={Boolean(eventFor)} onOpenChange={(open) => !open && setEventFor(null)}><DialogContent className="sm:max-w-md"><DialogHeader><DialogTitle>{eventFor?.direction === "borrowed" ? "Record repayment" : "Record collection"}</DialogTitle><DialogDescription>{eventFor ? `${eventFor.title} · ${formatMoney(eventFor.outstanding_amount)} outstanding` : ""}</DialogDescription></DialogHeader>
        <form onSubmit={submitEvent} className="space-y-3"><Field label="Amount (PKR)" required><Input type="number" step="0.01" min="0" max={eventFor?.outstanding_amount} {...eventForm.register("amount")} /></Field><Field label="Date" required><Input type="date" {...eventForm.register("event_date")} /></Field><Field label="Account" required><NativeSelect value={eventForm.watch("account_id")} onChange={(value) => eventForm.setValue("account_id", value)} options={activeAccounts.map((account) => ({ value: account.id, label: account.name }))} placeholder="Choose account" /></Field><Field label="Description" required><Input {...eventForm.register("description")} /></Field><Field label="Reference"><Input {...eventForm.register("reference")} /></Field><DialogFooter><Button type="button" variant="outline" onClick={() => setEventFor(null)}>Cancel</Button><Button type="submit" disabled={eventForm.formState.isSubmitting}>{eventForm.formState.isSubmitting ? <Loader2 className="size-4 animate-spin" /> : null}Record</Button></DialogFooter></form>
      </DialogContent></Dialog>
    </div>
  );
}
