"use client";

import Link from "next/link";
import { ArrowRight, FileText, HandCoins, PiggyBank } from "lucide-react";

import { ClassificationDonut, ClassificationMonthlyBars } from "@/components/classification-charts";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingBlock, SectionHeading } from "@/components/ui-extras";
import { formatDate, formatMoney, toNumber } from "@/lib/format";
import { buildQuery } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { ClassificationAnalytics, DebtDashboard, Goal, Page, PersonalNote } from "@/lib/types";

export function DashboardFinanceModules({ range }: { range: { start: string; end: string } | null }) {
  const spending = useApi<ClassificationAnalytics>(range ? `/classifications/analytics${buildQuery({ start_date: range.start, end_date: range.end })}` : null);
  const goals = useApi<Goal[]>("/goals");
  const debts = useApi<DebtDashboard>("/debts/summary");
  const notes = useApi<Page<PersonalNote>>("/notes?page=1&page_size=4");
  const goalRows = goals.data ?? [];
  const recentContributions = goalRows.flatMap((goal) => goal.contributions.map((item) => ({ ...item, goal: goal.name })))
    .sort((a, b) => b.contribution_date.localeCompare(a.contribution_date)).slice(0, 3);

  return (
    <section className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-2">
        <div className="surface p-4">
          <SectionHeading title="Needs and Wants" description="Classified expense amounts in the selected period" action={<Link href="/spending" className="text-xs font-medium text-primary hover:underline">Analytics</Link>} className="mb-2" />
          {spending.loading && !spending.data ? <LoadingBlock rows={2} /> : spending.data ? <div className="grid gap-3 sm:grid-cols-[0.8fr_1.2fr] sm:items-center">
            <div><p className="text-[10px] text-muted-foreground">Need · {spending.data.totals.need_pct.toFixed(0)}%</p><p className="money text-sm font-semibold">{formatMoney(spending.data.totals.need)}</p><p className="mt-2 text-[10px] text-muted-foreground">Want · {spending.data.totals.want_pct.toFixed(0)}%</p><p className="money text-sm font-semibold">{formatMoney(spending.data.totals.want)}</p><p className="mt-2 text-[10px] text-muted-foreground">Unclassified · {formatMoney(spending.data.totals.unclassified)}</p></div>
            {spending.data.totals.total !== "0.00" ? <ClassificationDonut data={spending.data.totals} /> : <EmptyState title="No expenses" />}
          </div> : <EmptyState title="Spending overview unavailable" />}
          {spending.data?.monthly.length ? <div className="mt-3 border-t border-border/70 pt-3"><p className="mb-1 text-[10px] font-medium text-muted-foreground">Monthly comparison</p><ClassificationMonthlyBars data={spending.data.monthly} /></div> : null}
        </div>

        <div className="surface p-4">
          <SectionHeading title="Savings overview" description="Goal progress and recent allocations" action={<Link href="/savings" className="text-xs font-medium text-primary hover:underline">Open savings</Link>} className="mb-3" />
          {goals.loading ? <LoadingBlock rows={3} /> : <>
            <div className="mb-3 flex items-center gap-2 text-xs"><PiggyBank className="size-4 text-emerald-700" /><span className="text-muted-foreground">Active goals</span><strong>{goalRows.filter((goal) => goal.status === "active").length}</strong><span className="ml-auto money font-semibold">{formatMoney(goalRows.reduce((sum, goal) => sum + toNumber(goal.current_amount), 0))} allocated</span></div>
            {goalRows.length ? <ul className="space-y-3">{goalRows.slice(0, 3).map((goal) => <li key={goal.id}><div className="mb-1 flex justify-between gap-2 text-xs"><span className="truncate">{goal.name}</span><span className="money text-muted-foreground">{formatMoney(goal.current_amount ?? 0)} / {formatMoney(goal.target_amount, { decimals: false })}</span></div><div className="h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(goal.progress_pct, 100)}%` }} /></div></li>)}</ul> : <EmptyState title="No savings goals" />}
            {recentContributions.length ? <p className="mt-3 border-t border-border/70 pt-2 text-[10px] text-muted-foreground">Recent: {recentContributions.map((item) => `${item.goal} ${formatMoney(item.amount, { decimals: false })}`).join(" · ")}</p> : null}
          </>}
        </div>

        <div className="surface p-4">
          <SectionHeading title="Debt overview" description="Borrowed principal and receivables" action={<Link href="/debts" className="text-xs font-medium text-primary hover:underline">Manage debts</Link>} className="mb-3" />
          {debts.loading ? <LoadingBlock rows={3} /> : debts.data ? <>
            <div className="grid grid-cols-2 gap-3"><div><p className="text-[10px] text-muted-foreground">Outstanding debt</p><p className="money mt-1 text-sm font-semibold">{formatMoney(debts.data.outstanding_debt)}</p></div><div><p className="text-[10px] text-muted-foreground">Receivables</p><p className="money mt-1 text-sm font-semibold">{formatMoney(debts.data.outstanding_receivables)}</p></div></div>
            <div className="mt-3 border-t border-border/70 pt-2"><p className="mb-1 flex items-center gap-1.5 text-[10px] font-medium text-muted-foreground"><HandCoins className="size-3" />Upcoming due</p>{debts.data.upcoming_due.length ? debts.data.upcoming_due.slice(0, 3).map((debt) => <p key={debt.id} className="flex justify-between gap-2 py-1 text-xs"><span className="truncate">{debt.title} · {formatDate(debt.due_date)}</span><span className="money">{formatMoney(debt.outstanding_amount, { decimals: false })}</span></p>) : <p className="text-xs text-muted-foreground">No due dates in the next 30 days.</p>}</div>
          </> : <EmptyState title="Debt overview unavailable" />}
        </div>

        <div className="surface p-4">
          <SectionHeading title="Personal notes" description="Recently updated" action={<Button size="sm" variant="ghost" nativeButton={false} render={<Link href="/notes" />}>Open notes<ArrowRight className="size-3.5" /></Button>} className="mb-3" />
          {notes.loading ? <LoadingBlock rows={3} /> : notes.data?.items.length ? <ul className="divide-y divide-border/70">{notes.data.items.slice(0, 4).map((note) => <li key={note.id} className="flex items-start gap-2 py-2"><FileText className="mt-0.5 size-3.5 text-muted-foreground" /><div className="min-w-0"><p className="truncate text-xs font-medium">{note.title}</p><p className="line-clamp-2 text-[10px] text-muted-foreground">{note.content}</p></div></li>)}</ul> : <EmptyState icon={FileText} title="No notes yet" description="Create a note or reminder." action={<Button size="sm" variant="outline" nativeButton={false} render={<Link href="/notes" />}>Create note</Button>} />}
        </div>
      </div>
    </section>
  );
}
