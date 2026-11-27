"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, CircleDollarSign, Filter } from "lucide-react";

import {
  ClassificationCategoryBars,
  ClassificationDonut,
  ClassificationMonthlyBars,
  ClassificationTrendLines,
} from "@/components/classification-charts";
import { DateRangePicker } from "@/components/date-range-picker";
import { Field, NativeSelect } from "@/components/select-field";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, StatCard } from "@/components/ui-extras";
import { buildQuery } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { useApi, useReferenceData, useTrackingPeriod } from "@/lib/hooks";
import type { ClassificationAnalytics } from "@/lib/types";

export default function SpendingPage() {
  const { range, setRange, anchor } = useTrackingPeriod();
  const { accounts, categories } = useReferenceData();
  const [accountId, setAccountId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const path = useMemo(() => range ? `/classifications/analytics${buildQuery({
    start_date: range.start,
    end_date: range.end,
    account_id: accountId || undefined,
    category_id: categoryId || undefined,
  })}` : null, [range, accountId, categoryId]);
  const analytics = useApi<ClassificationAnalytics>(path);
  const data = analytics.data;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Insights"
        title="Needs & Wants"
        description="Compare essential and discretionary spending from your recorded expenses. Unclassified expenses stay visible in every total."
        actions={<Button variant="outline" nativeButton={false} render={<Link href="/classifications" />}><Filter className="size-4" />Review classifications<ArrowRight className="size-3.5" /></Button>}
      />

      <div className="surface flex flex-wrap items-end gap-3 p-4">
        {range ? <DateRangePicker value={range} onChange={setRange} anchor={anchor} /> : <div className="h-9 w-48 animate-pulse rounded-lg bg-muted" />}
        <Field label="Account" className="min-w-40">
          <NativeSelect value={accountId} onChange={setAccountId} options={accounts.map((account) => ({ value: account.id, label: account.name }))} placeholder="All accounts" />
        </Field>
        <Field label="Category" className="min-w-40">
          <NativeSelect value={categoryId} onChange={setCategoryId} options={categories.filter((category) => category.category_type === "expense").map((category) => ({ value: category.id, label: category.name }))} placeholder="All categories" />
        </Field>
      </div>

      {analytics.error ? <ErrorState message={analytics.error} onRetry={analytics.refresh} /> : null}
      {analytics.loading && !data ? <LoadingBlock rows={5} /> : data ? <>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Needs" value={formatMoney(data.totals.need)} hint={`${data.totals.need_pct.toFixed(1)}% of expenses`} tone="positive" />
          <StatCard label="Wants" value={formatMoney(data.totals.want)} hint={`${data.totals.want_pct.toFixed(1)}% of expenses`} tone="gold" />
          <StatCard label="Unclassified" value={formatMoney(data.totals.unclassified)} hint={`${data.totals.unclassified_pct.toFixed(1)}% of expenses`} />
          <StatCard label="Total expenses" value={formatMoney(data.totals.total)} hint={range ? `${range.start} to ${range.end}` : "Selected period"} icon={CircleDollarSign} />
        </div>

        {data.totals.total === "0.00" ? <EmptyState icon={CircleDollarSign} title="No expense activity in this period" description="Try another date range or record an expense to see the breakdown." /> : null}

        <div className="grid gap-4 xl:grid-cols-[0.8fr_1.2fr]">
          <section className="surface p-4">
            <h2 className="font-heading text-sm font-semibold">Needs vs Wants</h2>
            <p className="mt-1 text-xs text-muted-foreground">Distribution includes unclassified expense amounts.</p>
            <ClassificationDonut data={data.totals} />
          </section>
          <section className="surface p-4">
            <h2 className="font-heading text-sm font-semibold">Monthly comparison</h2>
            <p className="mt-1 text-xs text-muted-foreground">Monthly expenses grouped by classification.</p>
            <ClassificationMonthlyBars data={data.monthly} />
          </section>
          <section className="surface p-4">
            <h2 className="font-heading text-sm font-semibold">Spending trends</h2>
            <p className="mt-1 text-xs text-muted-foreground">Track changes in Needs and Wants across the selected period.</p>
            <ClassificationTrendLines data={data.monthly} />
          </section>
          <section className="surface p-4">
            <h2 className="font-heading text-sm font-semibold">Category breakdown</h2>
            <p className="mt-1 text-xs text-muted-foreground">Categories contributing most to each expense type.</p>
            {data.categories.length ? <ClassificationCategoryBars data={data.categories} /> : <EmptyState title="No categories to show" />}
          </section>
        </div>
      </> : null}
    </div>
  );
}
