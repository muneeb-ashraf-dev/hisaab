"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatCompact, formatMoney } from "@/lib/format";
import type { ClassificationAnalytics } from "@/lib/types";

const COLORS = {
  need: "#2F6B57",
  want: "#C99A2E",
  unclassified: "#94A3B8",
};
const axisStyle = { fontSize: 10, fill: "var(--muted-foreground)" } as const;

export function ClassificationDonut({ data }: { data: ClassificationAnalytics["totals"] }) {
  const slices = [
    { name: "Need", value: Number(data.need), color: COLORS.need, pct: data.need_pct },
    { name: "Want", value: Number(data.want), color: COLORS.want, pct: data.want_pct },
    { name: "Unclassified", value: Number(data.unclassified), color: COLORS.unclassified, pct: data.unclassified_pct },
  ];
  return (
    <div className="relative h-[260px]">
      {data.total === "0.00" ? <div className="absolute inset-0 z-10 flex items-center justify-center text-sm text-muted-foreground">No expense data</div> : null}
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={slices} dataKey="value" nameKey="name" innerRadius={64} outerRadius={92} paddingAngle={2}>
            {slices.map((slice) => <Cell key={slice.name} fill={slice.color} />)}
          </Pie>
          <Tooltip formatter={(value) => formatMoney(Number(value ?? 0))} />
          <Legend verticalAlign="bottom" height={28} />
        </PieChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-x-0 top-[86px] text-center">
        <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Total expenses</p>
        <p className="money mt-1 text-sm font-semibold">{formatMoney(data.total)}</p>
      </div>
    </div>
  );
}

export function ClassificationMonthlyBars({ data }: { data: ClassificationAnalytics["monthly"] }) {
  const rows = data.map((point) => ({
    ...point,
    needValue: Number(point.need),
    wantValue: Number(point.want),
    unclassifiedValue: Number(point.unclassified),
  }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
        <XAxis dataKey="label" tick={axisStyle} axisLine={false} tickLine={false} minTickGap={18} />
        <YAxis tick={axisStyle} axisLine={false} tickLine={false} tickFormatter={formatCompact} width={52} />
        <Tooltip formatter={(value) => formatMoney(Number(value ?? 0))} />
        <Legend />
        <Bar dataKey="needValue" name="Need" stackId="spend" fill={COLORS.need} />
        <Bar dataKey="wantValue" name="Want" stackId="spend" fill={COLORS.want} />
        <Bar dataKey="unclassifiedValue" name="Unclassified" stackId="spend" fill={COLORS.unclassified} radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ClassificationTrendLines({ data }: { data: ClassificationAnalytics["monthly"] }) {
  const rows = data.map((point) => ({
    ...point,
    needValue: Number(point.need),
    wantValue: Number(point.want),
  }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
        <XAxis dataKey="label" tick={axisStyle} axisLine={false} tickLine={false} minTickGap={18} />
        <YAxis tick={axisStyle} axisLine={false} tickLine={false} tickFormatter={formatCompact} width={52} />
        <Tooltip formatter={(value) => formatMoney(Number(value ?? 0))} />
        <Legend />
        <Line type="monotone" dataKey="needValue" name="Need" stroke={COLORS.need} strokeWidth={2} dot={false} />
        <Line type="monotone" dataKey="wantValue" name="Want" stroke={COLORS.want} strokeWidth={2} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function ClassificationCategoryBars({ data }: { data: ClassificationAnalytics["categories"] }) {
  const rows = data.slice(0, 12).map((category) => ({
    ...category,
    needValue: Number(category.need),
    wantValue: Number(category.want),
    unclassifiedValue: Number(category.unclassified),
  }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(190, rows.length * 36)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 12, bottom: 4, left: 8 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
        <XAxis type="number" tick={axisStyle} axisLine={false} tickLine={false} tickFormatter={formatCompact} />
        <YAxis type="category" dataKey="name" tick={{ ...axisStyle, fontSize: 11 }} axisLine={false} tickLine={false} width={115} />
        <Tooltip formatter={(value) => formatMoney(Number(value ?? 0))} />
        <Legend />
        <Bar dataKey="needValue" name="Need" stackId="category" fill={COLORS.need} />
        <Bar dataKey="wantValue" name="Want" stackId="category" fill={COLORS.want} />
        <Bar dataKey="unclassifiedValue" name="Unclassified" stackId="category" fill={COLORS.unclassified} radius={[0, 3, 3, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
