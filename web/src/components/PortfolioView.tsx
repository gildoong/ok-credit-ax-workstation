import React from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Layers,
  MessageSquarePlus,
  SlidersHorizontal,
  TrendingDown,
} from 'lucide-react';
import type { DashboardResponse, EarlyWarningAlert, MetaResponse } from '../types';

interface PortfolioViewProps {
  meta: MetaResponse;
  data: DashboardResponse | null;
  loading: boolean;
  selectedMonth: string;
  selectedBy: string;
  ewRange: [string, string];
  onChangeMonth: (m: string) => void;
  onChangeBy: (by: string) => void;
  onChangeEwRange: (range: [string, string]) => void;
  onJumpToWhatIf: (alert: EarlyWarningAlert) => void;
  onAskAgent: (question: string) => void;
}

export const PortfolioView: React.FC<PortfolioViewProps> = ({
  meta,
  data,
  loading,
  selectedMonth,
  selectedBy,
  ewRange,
  onChangeMonth,
  onChangeBy,
  onChangeEwRange,
  onJumpToWhatIf,
  onAskAgent,
}) => {
  if (!data) {
    return (
      <div className="rounded-xl border border-[#E4E0D8] bg-white p-12 text-center text-sm text-[#6E685F]">
        포트폴리오 지표를 불러오는 중입니다...
      </div>
    );
  }

  const trendRows = data.trend.rows;
  const currentRow = trendRows.find((r) => r.month === selectedMonth) ?? trendRows[trendRows.length - 1];
  const quarterEndMonths = trendRows
    .map((r) => r.month)
    .filter((m) => m.endsWith('-03') || m.endsWith('-06') || m.endsWith('-09') || m.endsWith('-12'));

  const flow = data.flow;
  const alerts = data.early_warnings.alerts;
  const prodName = (code: string) => data.catalog[code]?.display_name || code;

  return (
    <div className="space-y-6">
      {/* Top KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#E4E0D8] bg-white p-4 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
          <div className="flex items-center justify-between text-xs font-medium text-[#6E685F]">
            <span>연체율 (30일+, 잔액 기준)</span>
            <span className="font-mono text-[11px] text-[#9C958B]">{selectedMonth}</span>
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold tracking-tight text-[#FF5800] tabular-nums">
              {currentRow?.delinquency_balance_pct ?? '-'}%
            </span>
            <span className="text-xs text-[#6E685F] tabular-nums">
              건수 기준 {currentRow?.delinquency_count_pct ?? '-'}%
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-[#E4E0D8] bg-white p-4 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
          <div className="flex items-center justify-between text-xs font-medium text-[#6E685F]">
            <span>고정이하여신비율 (NPL)</span>
            <span className="font-mono text-[11px] text-[#9C958B]">별표7 기준</span>
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold tracking-tight text-[#1F1D1B] tabular-nums">
              {currentRow?.npl_ratio_pct ?? '-'}%
            </span>
            <span className="text-xs text-[#6E685F] tabular-nums">
              충당금 {currentRow?.provision_eok ?? '-'}억원
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-[#E4E0D8] bg-white p-4 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
          <div className="flex items-center justify-between text-xs font-medium text-[#6E685F]">
            <span>당월 신규연체 유입</span>
            <span className="font-mono text-[11px] text-[#9C958B]">{selectedMonth}</span>
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold tracking-tight text-[#1F1D1B] tabular-nums">
              {flow.new_delinquency.n.toLocaleString()}건
            </span>
            <span className="text-xs text-[#6E685F] tabular-nums">
              잔액 {flow.new_delinquency.balance_eok}억원
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-[#E4E0D8] bg-white p-4 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
          <div className="flex items-center justify-between text-xs font-medium text-[#6E685F]">
            <span>당월 NPL 매각 + 상각</span>
            <span className="rounded bg-[#F2F0EB] px-1.5 py-0.5 text-[10px] font-semibold text-[#57524B]">
              착시 점검
            </span>
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold tracking-tight text-[#1F1D1B] tabular-nums">
              {(flow.sold_npl.n + flow.written_off.n).toLocaleString()}건
            </span>
            <span className="text-xs text-[#6E685F] tabular-nums">
              {(flow.sold_npl.balance_eok + flow.written_off.balance_eok).toFixed(2)}억원 정리
            </span>
          </div>
        </div>
      </div>

      {/* Trend Chart + Cause Decomposition */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Line Chart */}
        <div className="lg:col-span-8 rounded-xl border border-[#E4E0D8] bg-white p-5 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#F0EDE6] pb-3.5">
            <div>
              <div className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-[#FF5800]" />
                <h3 className="text-sm font-bold text-[#1F1D1B]">
                  월말 연체율·고정이하여신비율 추이 (2024.01 ~ 2026.11)
                </h3>
              </div>
              <p className="mt-0.5 text-xs text-[#6E685F]">
                점선(3·6·9·12월)은 분기말 부실채권 매각·상각 시점입니다. 차트 포인트를 클릭하면 우측 원인 분해 월이 변경됩니다.
              </p>
            </div>
            <span className="rounded bg-[#FAF9F6] border border-[#E6E3DC] px-2.5 py-1 text-xs font-medium text-[#4A4540] tabular-nums">
              총 잔액 {currentRow?.balance_eok?.toLocaleString() ?? '-'}억원
            </span>
          </div>

          <div className="mt-4 h-[290px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={trendRows}
                margin={{ top: 10, right: 16, left: -12, bottom: 0 }}
                onClick={(state) => {
                  if (state && state.activeLabel) {
                    onChangeMonth(String(state.activeLabel));
                  }
                }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#EFECE6" />
                <XAxis
                  dataKey="month"
                  tick={{ fontSize: 11, fill: '#787167' }}
                  tickLine={false}
                  axisLine={{ stroke: '#E4E0D8' }}
                  minTickGap={24}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: '#787167' }}
                  tickLine={false}
                  axisLine={false}
                  unit="%"
                  domain={[0, 'auto']}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    borderColor: '#DCD8CE',
                    borderRadius: '8px',
                    fontSize: '12px',
                  }}
                  formatter={(val: number, name: string) => [`${val}%`, name]}
                />
                <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '8px' }} />
                {quarterEndMonths.map((qm) => (
                  <ReferenceLine
                    key={qm}
                    x={qm}
                    stroke="#DCD7CC"
                    strokeDasharray="2 3"
                  />
                ))}
                <ReferenceLine x={selectedMonth} stroke="#FF5800" strokeWidth={1.5} />
                <Line
                  type="monotone"
                  dataKey="delinquency_balance_pct"
                  name="연체율(30일+, 잔액)"
                  stroke="#FF5800"
                  strokeWidth={2.4}
                  dot={false}
                  activeDot={{ r: 5, fill: '#FF5800' }}
                />
                <Line
                  type="monotone"
                  dataKey="delinquency_count_pct"
                  name="연체율(건수)"
                  stroke="#F59E0B"
                  strokeWidth={1.6}
                  strokeDasharray="4 3"
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="npl_ratio_pct"
                  name="고정이하여신비율"
                  stroke="#262320"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Flow Decomposition Panel */}
        <div className="lg:col-span-4 rounded-xl border border-[#E4E0D8] bg-white p-5 shadow-[0_1px_2px_rgba(24,22,20,0.04)] flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between border-b border-[#F0EDE6] pb-3">
              <div className="flex items-center gap-2">
                <TrendingDown className="h-4 w-4 text-[#FF5800]" />
                <h3 className="text-sm font-bold text-[#1F1D1B]">내규 제4조 변동 원인 분해</h3>
              </div>
              <select
                value={selectedMonth}
                onChange={(e) => onChangeMonth(e.target.value)}
                disabled={loading}
                className="rounded-md border border-[#DCD8CE] bg-[#FAF9F6] px-2.5 py-1 text-xs font-semibold text-[#1F1D1B] tabular-nums focus:border-[#FF5800] focus:outline-none"
              >
                {[...meta.months].reverse().map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>

            <div className="mt-3.5 space-y-2.5 text-xs tabular-nums">
              {[
                { label: '신규연체 유입 (+)', val: flow.new_delinquency, tone: 'text-[#D94600] font-semibold' },
                { label: '연체 해소 (-)', val: flow.cured, tone: 'text-emerald-700 font-semibold' },
                { label: '부실채권(NPL) 매각 (-)', val: flow.sold_npl, tone: 'text-[#1F1D1B] font-semibold' },
                { label: '대손 상각 (-)', val: flow.written_off, tone: 'text-[#1F1D1B]' },
                { label: '중도상환 완제', val: flow.prepaid, tone: 'text-[#6E685F]' },
                { label: '신규 대출 취급', val: flow.new_loans, tone: 'text-[#6E685F]' },
              ].map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between rounded-lg border border-[#F0EDE6] bg-[#FCFBF9] px-3 py-2"
                >
                  <span className="text-[#4A4540]">{item.label}</span>
                  <div className="text-right">
                    <span className={item.tone}>{item.val.n.toLocaleString()}건</span>
                    <span className="ml-2 text-[#857E73]">({item.val.balance_eok}억)</span>
                  </div>
                </div>
              ))}

              <div className="flex items-center justify-between rounded-lg bg-[#262320] px-3 py-2.5 text-white">
                <span className="text-[11px] font-medium text-[#D6D1C7]">
                  고신용(701점+) 차주 잔액 비중
                </span>
                <span className="text-sm font-bold text-[#FF7A2F]">
                  {flow.high_credit_balance_share_pct}%
                </span>
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() =>
              onAskAgent(`${selectedMonth}월 연체율 변동의 실제 원인을 매각·상각 효과와 구분해서 설명해줘`)
            }
            className="mt-4 flex w-full items-center justify-center gap-1.5 rounded-lg border border-[#FF5800] bg-[#FFF5EE] px-3 py-2 text-xs font-semibold text-[#D94600] hover:bg-[#FF5800] hover:text-white transition-colors cursor-pointer"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            {selectedMonth}월 변동을 읏턴에게 정밀 진단시키기
          </button>
        </div>
      </div>

      {/* Early Warning Scanner Table (내규 제3조) */}
      <div className="rounded-xl border border-[#E4E0D8] bg-white p-5 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#F0EDE6] pb-3.5">
          <div>
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-[#FF5800]" />
              <h3 className="text-sm font-bold text-[#1F1D1B]">
                조기경보 세그먼트 스캔 (내규 제3조 · MOB 3 초기연체 이항검정 + BH FDR 5% 보정)
              </h3>
            </div>
            <p className="mt-0.5 text-xs text-[#6E685F]">
              잔액 지표에 묻히는 소액 한도대출 이상 징후까지 포착하며, 경보 행에서 바로 심사기준 조정 시뮬레이션으로 연결됩니다.
            </p>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="text-[#6E685F]">취급월 범위:</span>
            <select
              value={ewRange[0]}
              onChange={(e) =>
                onChangeEwRange([e.target.value, ewRange[1] < e.target.value ? e.target.value : ewRange[1]])
              }
              className="rounded-md border border-[#DCD8CE] bg-[#FAF9F6] px-2 py-1 font-semibold tabular-nums"
            >
              {meta.obs_months.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <span>~</span>
            <select
              value={ewRange[1]}
              onChange={(e) =>
                onChangeEwRange([ewRange[0] > e.target.value ? e.target.value : ewRange[0], e.target.value])
              }
              className="rounded-md border border-[#DCD8CE] bg-[#FAF9F6] px-2 py-1 font-semibold tabular-nums"
            >
              {meta.obs_months.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
        </div>

        {alerts.length === 0 ? (
          <div className="py-8 text-center text-xs text-[#787167]">
            선택한 취급월 구간({ewRange[0]} ~ {ewRange[1]})에서 임계치를 초과한 조기경보 세그먼트가 없습니다.
          </div>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-[#ECE9E2] bg-[#FAF9F6] text-[11px] font-semibold text-[#57524B]">
                  <th className="px-3 py-2.5">등급</th>
                  <th className="px-3 py-2.5">취급월</th>
                  <th className="px-3 py-2.5">상품</th>
                  <th className="px-3 py-2.5">유입 채널</th>
                  <th className="px-3 py-2.5">신용점수</th>
                  <th className="px-3 py-2.5 text-right">표본(연체)</th>
                  <th className="px-3 py-2.5 text-right">MOB3 초기연체율</th>
                  <th className="px-3 py-2.5 text-right">직전6개월 기준선</th>
                  <th className="px-3 py-2.5 text-right">이항 p-value</th>
                  <th className="px-3 py-2.5 text-center">연속 개월</th>
                  <th className="px-3 py-2.5 text-right">후속 조치</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F2EFE9]">
                {alerts.map((al, i) => {
                  const isCrit = al.level === '경보';
                  return (
                    <tr key={`${al.orig_month}-${al.product}-${al.channel}-${i}`} className="hover:bg-[#FCFBF9]">
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-flex rounded px-2 py-0.5 text-[11px] font-bold ${
                            isCrit
                              ? 'bg-[#FF5800] text-white'
                              : al.level === '주의'
                                ? 'bg-[#262320] text-white'
                                : 'bg-[#ECE9E2] text-[#57524B]'
                          }`}
                        >
                          {al.level}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 font-mono font-semibold text-[#1F1D1B]">
                        {al.orig_month}
                      </td>
                      <td className="px-3 py-2.5 font-medium text-[#1F1D1B]">
                        {prodName(al.product)} <span className="text-[#9C958B]">({al.product})</span>
                      </td>
                      <td className="px-3 py-2.5 text-[#3D3935]">{al.channel}</td>
                      <td className="px-3 py-2.5 font-mono">{al.credit_band}</td>
                      <td className="px-3 py-2.5 text-right">
                        {al.n_loans}건 <span className="text-[#D94600]">({al.n_delinquent})</span>
                      </td>
                      <td className="px-3 py-2.5 text-right font-bold text-[#D94600]">
                        {al.early_delinquency_pct}%
                      </td>
                      <td className="px-3 py-2.5 text-right text-[#6E685F]">
                        {al.prior_6m_pct !== null ? `${al.prior_6m_pct}%` : '-'}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono text-[#6E685F]">
                        {al.p_value ?? '-'}
                      </td>
                      <td className="px-3 py-2.5 text-center">
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            al.consecutive_months >= 2
                              ? 'bg-[#FFF0E6] text-[#C94300]'
                              : 'bg-[#F2F0EB] text-[#6E685F]'
                          }`}
                        >
                          {al.consecutive_months}개월
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => onJumpToWhatIf(al)}
                          className="inline-flex items-center gap-1 rounded-md border border-[#DCD8CE] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#1F1D1B] hover:border-[#FF5800] hover:text-[#D94600] transition-colors cursor-pointer"
                        >
                          <SlidersHorizontal className="h-3 w-3" />
                          기준조정 시뮬레이션
                          <ArrowRight className="h-3 w-3" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Segment Breakdown Table */}
      <div className="rounded-xl border border-[#E4E0D8] bg-white p-5 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#F0EDE6] pb-3.5">
          <div className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-[#262320]" />
            <h3 className="text-sm font-bold text-[#1F1D1B]">
              {selectedMonth} 기준 세그먼트별 잔액 비중 및 연체율
            </h3>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {meta.dimensions.map((dim) => {
              const active = selectedBy === dim;
              return (
                <button
                  key={dim}
                  type="button"
                  onClick={() => onChangeBy(dim)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                    active
                      ? 'bg-[#262320] text-white'
                      : 'bg-[#F4F2ED] text-[#57524B] hover:bg-[#E8E4DC]'
                  }`}
                >
                  {meta.dimension_labels[dim] || dim}
                </button>
              );
            })}
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs tabular-nums">
            <thead>
              <tr className="border-b border-[#ECE9E2] bg-[#FAF9F6] text-[11px] font-semibold text-[#57524B]">
                <th className="px-3 py-2.5">세그먼트</th>
                <th className="px-3 py-2.5 text-right">보유 건수</th>
                <th className="px-3 py-2.5">잔액 비중</th>
                <th className="px-3 py-2.5 text-right">연체율 (잔액)</th>
                <th className="px-3 py-2.5 text-right">연체율 (건수)</th>
                <th className="px-3 py-2.5 text-right">고정이하여신비율</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F2EFE9]">
              {data.segments.rows.map((row) => {
                const segLabel =
                  selectedBy === 'product' ? `${prodName(row.segment)} (${row.segment})` : row.segment;
                const share = row.balance_share_pct ?? 0;
                return (
                  <tr key={row.segment} className="hover:bg-[#FCFBF9]">
                    <td className="px-3 py-2.5 font-semibold text-[#1F1D1B]">{segLabel}</td>
                    <td className="px-3 py-2.5 text-right text-[#4A4540]">
                      {row.n_loans.toLocaleString()}건
                    </td>
                    <td className="px-3 py-2.5 w-52">
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#F0EDE6]">
                          <div
                            className="h-full rounded-full bg-[#262320]"
                            style={{ width: `${Math.min(100, share)}%` }}
                          />
                        </div>
                        <span className="w-12 text-right text-[#57524B]">
                          {row.balance_share_pct !== null ? `${row.balance_share_pct}%` : '비공개'}
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-right font-bold text-[#FF5800]">
                      {row.delinquency_balance_pct !== null ? `${row.delinquency_balance_pct}%` : '-'}
                    </td>
                    <td className="px-3 py-2.5 text-right text-[#4A4540]">
                      {row.delinquency_count_pct !== null ? `${row.delinquency_count_pct}%` : '-'}
                    </td>
                    <td className="px-3 py-2.5 text-right font-medium text-[#1F1D1B]">
                      {row.npl_ratio_pct !== null ? `${row.npl_ratio_pct}%` : '-'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
