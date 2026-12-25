"use client";

import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatCurrency } from "@/lib/formatters";

export interface ForecastSeriesDatum {
  date: string;
  actual_cost: number | null;
  predicted_cost: number | null;
  lower_80: number | null;
  upper_80: number | null;
  lower_95: number | null;
  upper_95: number | null;
}

export function ForecastChart({
  data,
  currency = "USD",
}: {
  data: ForecastSeriesDatum[];
  currency?: string;
}) {
  const chartData = data.map((d) => ({
    label: d.date.slice(5),
    actual: d.actual_cost,
    predicted: d.predicted_cost,
    band95:
      d.lower_95 !== null && d.upper_95 !== null
        ? [d.lower_95, d.upper_95]
        : null,
    band80:
      d.lower_80 !== null && d.upper_80 !== null
        ? [d.lower_80, d.upper_80]
        : null,
  }));

  return (
    <div className="h-[300px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            vertical={false}
            stroke="hsl(var(--border))"
          />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tickFormatter={(v: number) => formatCurrency(v, currency, true)}
            tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
            axisLine={false}
            tickLine={false}
            width={64}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "hsl(var(--popover))",
              borderColor: "hsl(var(--border))",
              borderRadius: "0.5rem",
              fontSize: "12px",
            }}
            formatter={(value: unknown, name: string) => {
              if (Array.isArray(value)) {
                return [
                  `${formatCurrency(Number(value[0]), currency)} – ${formatCurrency(
                    Number(value[1]),
                    currency
                  )}`,
                  name === "band95" ? "95% Interval" : "80% Interval",
                ];
              }
              return [
                formatCurrency(Number(value), currency),
                name === "actual" ? "Actual" : "Predicted",
              ];
            }}
          />
          <Area
            type="monotone"
            dataKey="band95"
            stroke="none"
            fill="hsl(var(--chart-1))"
            fillOpacity={0.12}
            isAnimationActive={false}
          />
          <Area
            type="monotone"
            dataKey="band80"
            stroke="none"
            fill="hsl(var(--chart-1))"
            fillOpacity={0.22}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="actual"
            stroke="hsl(var(--chart-2))"
            strokeWidth={2}
            dot={false}
            connectNulls={false}
          />
          <Line
            type="monotone"
            dataKey="predicted"
            stroke="hsl(var(--chart-1))"
            strokeWidth={2}
            strokeDasharray="6 4"
            dot={false}
            connectNulls={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
