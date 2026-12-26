"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CurrencyCode, DashboardSummaryDTO } from "@ai-finance/shared-contracts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getCategoryLabelTr } from "@/lib/finance/format";
import { formatMinorCurrency } from "@/lib/utils";

interface BudgetChartProps {
  variances: DashboardSummaryDTO["budget_variances"];
  currency: CurrencyCode;
}

function minorToScale(minor: number): number {
  return Number((minor / 100).toFixed(2));
}

export function BudgetChart({ variances, currency }: BudgetChartProps) {
  const budgetChartData = variances.map((v) => ({
    name: v.category_slug ? getCategoryLabelTr(v.category_slug) : "Genel Bütçe",
    limit: minorToScale(v.limit_minor),
    actual: minorToScale(v.actual_minor),
    limitMinor: v.limit_minor,
    actualMinor: v.actual_minor,
  }));

  if (budgetChartData.length === 0) {
    return null;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Limit ve Gerçekleşen Karşılaştırması</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="h-[260px] w-full min-w-0">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={budgetChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#475569" }} />
              <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
              <Tooltip
                formatter={(_val, name, item) => {
                  const p = item?.payload as
                    | { limitMinor?: number; actualMinor?: number }
                    | undefined;
                  if (name === "Limit" && typeof p?.limitMinor === "number") {
                    return [formatMinorCurrency(p.limitMinor, currency), "Limit"];
                  }
                  if (name === "Gerçekleşen" && typeof p?.actualMinor === "number") {
                    return [formatMinorCurrency(p.actualMinor, currency), "Gerçekleşen"];
                  }
                  return ["—", String(name ?? "")];
                }}
              />
              <Legend />
              <Bar dataKey="limit" name="Limit" fill="#94a3b8" radius={[4, 4, 0, 0]} />
              <Bar dataKey="actual" name="Gerçekleşen" fill="#2563eb" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  );
}
