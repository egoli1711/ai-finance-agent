"use client";

import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CurrencyCode, DashboardSummaryDTO } from "@ai-finance/shared-contracts";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  formatPercentTr,
  getCategoryColor,
  getCategoryLabelTr,
} from "@/lib/finance/format";
import { formatMinorCurrency } from "@/lib/utils";

interface DashboardChartsProps {
  categoryTotals: DashboardSummaryDTO["category_totals"];
  budgetVariances: DashboardSummaryDTO["budget_variances"];
  currency: CurrencyCode;
  periodLabel: string;
}

function minorToDisplayScale(amountMinor: number): number {
  return Number((amountMinor / 100).toFixed(2));
}

export function DashboardCharts({
  categoryTotals,
  budgetVariances,
  currency,
  periodLabel,
}: DashboardChartsProps) {
  const categoryChartData = categoryTotals.map((item, idx) => ({
    name: getCategoryLabelTr(item.category_slug),
    slug: item.category_slug,
    value: minorToDisplayScale(item.total_minor),
    totalMinor: item.total_minor,
    sharePercent: item.share_percent,
    count: item.transaction_count,
    color: getCategoryColor(item.category_slug, idx),
  }));

  const budgetChartData = budgetVariances.map((item) => ({
    name: item.category_slug ? getCategoryLabelTr(item.category_slug) : "Genel Bütçe",
    limit: minorToDisplayScale(item.limit_minor),
    actual: minorToDisplayScale(item.actual_minor),
    limitMinor: item.limit_minor,
    actualMinor: item.actual_minor,
    utilizationPercent: item.utilization_percent,
    isOverBudget: item.is_over_budget,
  }));

  return (
    <section aria-labelledby="charts-heading" className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <h2 id="charts-heading" className="sr-only">
        Harcama ve Bütçe Grafikleri
      </h2>

      {/* Category Distribution Pie Chart */}
      <Card className="min-w-0">
        <CardHeader>
          <CardTitle className="text-base">Kategori Dağılımı</CardTitle>
          <CardDescription>
            {periodLabel} dönemindeki gider kategorilerinin pay dağılımı.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {categoryChartData.length === 0 ? (
            <p className="py-12 text-center text-sm text-muted-foreground">
              Bu dönemde gider kategorisi verisi bulunmuyor.
            </p>
          ) : (
            <figure className="space-y-4">
              <div className="h-[260px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={categoryChartData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={56}
                      outerRadius={92}
                      paddingAngle={2}
                    >
                      {categoryChartData.map((entry) => (
                        <Cell key={entry.slug} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(_val, _name, item) => {
                        const payload = item?.payload as
                          | { totalMinor?: number; sharePercent?: string }
                          | undefined;
                        const amountText =
                          typeof payload?.totalMinor === "number"
                            ? formatMinorCurrency(payload.totalMinor, currency)
                            : "—";
                        const pctText = formatPercentTr(payload?.sharePercent);
                        return [`${amountText} (${pctText})`, "Tutar"];
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <figcaption className="sr-only">
                Kategori bazlı gider dağılım grafiği ({periodLabel}, {currency})
              </figcaption>

              <ul className="space-y-1.5 text-xs">
                {categoryChartData.slice(0, 6).map((item) => (
                  <li key={item.slug} className="flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: item.color }}
                        aria-hidden="true"
                      />
                      <span className="truncate text-foreground">{item.name}</span>
                    </span>
                    <span className="shrink-0 font-medium text-foreground tabular-nums">
                      {formatMinorCurrency(item.totalMinor, currency)}{" "}
                      <span className="text-muted-foreground">
                        ({formatPercentTr(item.sharePercent)})
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            </figure>
          )}
        </CardContent>
      </Card>

      {/* Budget vs Actual Bar Chart */}
      <Card className="min-w-0">
        <CardHeader>
          <CardTitle className="text-base">Bütçe vs Gerçekleşen</CardTitle>
          <CardDescription>
            Tanımlı aylık limitler ile dönem içi gerçekleşen harcama karşılaştırması.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {budgetChartData.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-3 py-12 text-center">
              <p className="text-sm text-muted-foreground">
                Karşılaştırma için henüz bu döneme ait bütçe limiti tanımlanmamış.
              </p>
              <Link
                href="/butce"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                Bütçe Oluştur
              </Link>
            </div>
          ) : (
            <figure className="space-y-3">
              <div className="h-[280px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={budgetChartData}
                    margin={{ top: 8, right: 12, left: 4, bottom: 20 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="name"
                      tick={{ fontSize: 11, fill: "#475569" }}
                      interval={0}
                      angle={-15}
                      textAnchor="end"
                      height={48}
                    />
                    <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                    <Tooltip
                      formatter={(val, name, item) => {
                        const payload = item?.payload as
                          | { limitMinor?: number; actualMinor?: number }
                          | undefined;
                        if (name === "Bütçe Limiti" && typeof payload?.limitMinor === "number") {
                          return [
                            formatMinorCurrency(payload.limitMinor, currency),
                            "Bütçe Limiti",
                          ];
                        }
                        if (name === "Gerçekleşen" && typeof payload?.actualMinor === "number") {
                          return [
                            formatMinorCurrency(payload.actualMinor, currency),
                            "Gerçekleşen",
                          ];
                        }
                        return [String(val ?? ""), String(name ?? "")];
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Bar
                      dataKey="limit"
                      name="Bütçe Limiti"
                      fill="#94a3b8"
                      radius={[4, 4, 0, 0]}
                    />
                    <Bar
                      dataKey="actual"
                      name="Gerçekleşen"
                      fill="#2563eb"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <figcaption className="sr-only">
                Bütçe limiti ve gerçekleşen harcama sütun grafiği ({periodLabel})
              </figcaption>
            </figure>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
