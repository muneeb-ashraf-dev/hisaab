"use client";

import Link from "next/link";
import { ArrowLeftRight, PiggyBank, Target } from "lucide-react";

import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, StatCard } from "@/components/ui-extras";
import { formatDate, formatMoney, toNumber } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { AccountWithBalance, Goal } from "@/lib/types";

export default function SavingsPage() {
  const goals = useApi<Goal[]>("/goals");
  const accounts = useApi<AccountWithBalance[]>("/accounts");
  const items = goals.data ?? [];
  const savingsAccounts = (accounts.data ?? []).filter((account) => account.account_type === "savings");
  const accountBalance = savingsAccounts.reduce((sum, account) => sum + toNumber(account.current_balance), 0);
  const allocated = items.reduce((sum, goal) => sum + toNumber(goal.current_amount), 0);
  const active = items.filter((goal) => goal.status === "active");
  const recent = items.flatMap((goal) => goal.contributions.map((item) => ({ ...item, goal: goal.name })))
    .sort((a, b) => b.contribution_date.localeCompare(a.contribution_date))
    .slice(0, 6);

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Planning" title="Savings" description="Track actual savings account balances separately from money allocated to personal goals." actions={
        <>
          <Button variant="outline" nativeButton={false} render={<Link href="/transfers" />}><ArrowLeftRight className="size-4" />Move between accounts</Button>
          <Button nativeButton={false} render={<Link href="/goals" />}><Target className="size-4" />Manage goals</Button>
        </>
      } />

      {goals.error || accounts.error ? <ErrorState message={goals.error ?? accounts.error ?? "Could not load savings."} onRetry={() => { goals.refresh(); accounts.refresh(); }} /> : null}
      {goals.loading || accounts.loading ? <LoadingBlock rows={4} /> : <>
        <div className="grid gap-3 sm:grid-cols-3">
          <StatCard label="Savings accounts" value={formatMoney(accountBalance)} icon={PiggyBank} tone="positive" hint={`${savingsAccounts.length} existing account${savingsAccounts.length === 1 ? "" : "s"}`} />
          <StatCard label="Goal allocations" value={formatMoney(allocated)} icon={Target} hint="Contributions less withdrawals" />
          <StatCard label="Active goals" value={String(active.length)} hint={`${items.length} goals total`} />
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          <section className="surface p-4">
            <div className="mb-4 flex items-center justify-between gap-3">
              <div><h2 className="font-heading text-sm font-semibold">Goal progress</h2><p className="mt-1 text-xs text-muted-foreground">Allocation progress does not affect account balances.</p></div>
              <Link href="/goals" className="text-xs font-medium text-primary hover:underline">View goals</Link>
            </div>
            {items.length ? <ul className="space-y-4">
              {items.slice(0, 6).map((goal) => <li key={goal.id}>
                <div className="mb-1.5 flex items-center justify-between gap-3 text-xs"><span className="truncate font-medium">{goal.name}</span><span className="money shrink-0 text-muted-foreground">{formatMoney(goal.current_amount ?? 0)} / {formatMoney(goal.target_amount, { decimals: false })}</span></div>
                <div className="h-2 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(goal.progress_pct, 100)}%` }} /></div>
              </li>)}
            </ul> : <EmptyState icon={Target} title="No savings goals" description="Set up an emergency fund or another savings target." action={<Button size="sm" nativeButton={false} render={<Link href="/goals" />}>Create a goal</Button>} />}
          </section>

          <section className="surface p-4">
            <h2 className="font-heading text-sm font-semibold">Recent contributions</h2>
            <p className="mb-3 mt-1 text-xs text-muted-foreground">Saved goal allocation activity.</p>
            {recent.length ? <ul className="divide-y divide-border/70">
              {recent.map((item) => <li key={item.id} className="flex items-center gap-3 py-2.5">
                <span className="flex size-8 items-center justify-center rounded-lg bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"><PiggyBank className="size-4" /></span>
                <span className="min-w-0 flex-1"><span className="block truncate text-xs font-medium">{item.goal}</span><span className="text-[10px] text-muted-foreground">{formatDate(item.contribution_date)}{item.note ? ` · ${item.note}` : ""}</span></span>
                <span className="money text-xs font-semibold">{formatMoney(item.amount)}</span>
              </li>)}
            </ul> : <EmptyState title="No contributions yet" description="Record goal allocations from the goals page." action={<Button size="sm" variant="outline" nativeButton={false} render={<Link href="/goals" />}>Open goals</Button>} />}
          </section>
        </div>
      </>}
    </div>
  );
}
