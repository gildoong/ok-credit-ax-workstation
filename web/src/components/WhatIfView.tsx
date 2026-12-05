import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  Calculator,
  CheckCircle2,
  Info,
  Play,
  Scale,
} from 'lucide-react';
import { postWhatIf } from '../api';
import type { DisplayNameMode, MetaResponse, WhatIfResponse } from '../types';

export interface WhatIfSeed {
  origFrom: string;
  origTo: string;
  product: string | null;
  creditBand: string | null;
  leverType: 'exclude_channel' | 'min_credit_band' | 'exclude_multi_debt_3plus' | 'exclude_dsr_40_50' | 'max_amount';
  excludeChannel?: string;
  minCreditBand?: string;
  maxAmountManwon?: number;
}

interface WhatIfViewProps {
  meta: MetaResponse;
  displayNames: DisplayNameMode;
  seed: WhatIfSeed | null;
}

const PRESETS: Array<{ label: string; tag: string; desc: string; seed: WhatIfSeed }> = [
  {
    label: '경보 구간 한시적 채널 제어',
    tag: '공헌이익 + 개선',
    desc: 'P02 × 601-700 (2026.03~05) 대출비교플랫폼 차단 → 피한 손실이 포기 이자를 상회',
    seed: {
      origFrom: '2026-03',
      origTo: '2026-05',
      product: 'P02',
      creditBand: '601-700',
      leverType: 'exclude_channel',
      excludeChannel: '대출비교플랫폼',
    },
  },
  {
    label: '주력 상품 일괄 신용점수 상향',
    tag: '딜레마 (이자 손실 > 대손 절감)',
    desc: 'P01 (2026.01~06) 701점 이상만 승인 → 연체율은 급감하나 순공헌이익 큰 폭 감소',
    seed: {
      origFrom: '2026-01',
      origTo: '2026-06',
      product: 'P01',
      creditBand: null,
      leverType: 'min_credit_band',
      minCreditBand: '701-800',
    },
  },
  {
    label: '소액 한도대출 건당 한도 축소',
    tag: '익스포저 관리',
    desc: 'P02 (2026.03~05) 건당 상한 200만원 설정 시 손익 및 초기연체 영향 점검',
    seed: {
      origFrom: '2026-03',
      origTo: '2026-05',
      product: 'P02',
      creditBand: null,
      leverType: 'max_amount',
      maxAmountManwon: 200,
    },
  },
];

export const WhatIfView: React.FC<WhatIfViewProps> = ({ meta, displayNames, seed }) => {
  const [origFrom, setOrigFrom] = useState('2026-03');
  const [origTo, setOrigTo] = useState('2026-05');
  const [product, setProduct] = useState<string>('P02');
  const [creditBand, setCreditBand] = useState<string>('601-700');
  const [leverType, setLeverType] = useState<WhatIfSeed['leverType']>('exclude_channel');
  const [excludeChannel, setExcludeChannel] = useState<string>('대출비교플랫폼');
  const [minCreditBand, setMinCreditBand] = useState<string>('701-800');
  const [maxAmountManwon, setMaxAmountManwon] = useState<number>(200);

  const [result, setResult] = useState<WhatIfResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const prodName = (code: string) =>
    meta.products_detail.find((p) => p.product_code === code)?.display_name || code;

  const executeSim = async (custom?: WhatIfSeed) => {
    const f = custom ? custom.origFrom : origFrom;
    const t = custom ? custom.origTo : origTo;
    const prod = custom !== undefined ? custom.product || '' : product;
    const band = custom !== undefined ? custom.creditBand || '' : creditBand;
    const lv = custom ? custom.leverType : leverType;
    const exChan = custom?.excludeChannel ?? excludeChannel;
    const minBand = custom?.minCreditBand ?? minCreditBand;
    const capMw = custom?.maxAmountManwon ?? maxAmountManwon;

    const action: Record<string, unknown> = {};
    if (lv === 'exclude_channel') action.exclude_channel = exChan;
    else if (lv === 'min_credit_band') action.min_credit_band = minBand;
    else if (lv === 'exclude_multi_debt_3plus') action.exclude_multi_debt_3plus = true;
    else if (lv === 'exclude_dsr_40_50') action.exclude_dsr_40_50 = true;
    else if (lv === 'max_amount') action.max_amount = Math.round(capMw * 10000);

    setLoading(true);
    setError(null);
    try {
      const res = await postWhatIf({
        orig_from: f,
        orig_to: t,
        scope: {
          product: prod || null,
          credit_band: band || null,
        },
        action,
        display_names: displayNames,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : '시뮬레이션 실행 실패');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (seed) {
      setOrigFrom(seed.origFrom);
      setOrigTo(seed.origTo);
      setProduct(seed.product ?? '');
      setCreditBand(seed.creditBand ?? '');
      setLeverType(seed.leverType);
      if (seed.excludeChannel) setExcludeChannel(seed.excludeChannel);
      if (seed.minCreditBand) setMinCreditBand(seed.minCreditBand);
      if (seed.maxAmountManwon) setMaxAmountManwon(seed.maxAmountManwon);
      executeSim(seed);
    } else {
      executeSim(PRESETS[0].seed);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed, displayNames]);

  const applyPreset = (p: WhatIfSeed) => {
    setOrigFrom(p.origFrom);
    setOrigTo(p.origTo);
    setProduct(p.product ?? '');
    setCreditBand(p.creditBand ?? '');
    setLeverType(p.leverType);
    if (p.excludeChannel) setExcludeChannel(p.excludeChannel);
    if (p.minCreditBand) setMinCreditBand(p.minCreditBand);
    if (p.maxAmountManwon) setMaxAmountManwon(p.maxAmountManwon);
    executeSim(p);
  };

  const chartData = result
    ? [
        {
          name: '이자수익',
          기준안: result.baseline.interest_income_eok,
          조정안: result.scenario.interest_income_eok,
        },
        {
          name: '조달+변동비',
          기준안: Number((result.baseline.funding_cost_eok + result.baseline.variable_cost_eok).toFixed(3)),
          조정안: Number((result.scenario.funding_cost_eok + result.scenario.variable_cost_eok).toFixed(3)),
        },
        {
          name: '신용손실(기대)',
          기준안: Number(
            (result.baseline.credit_loss_realized_eok + result.baseline.credit_loss_open_el_eok).toFixed(3),
          ),
          조정안: Number(
            (result.scenario.credit_loss_realized_eok + result.scenario.credit_loss_open_el_eok).toFixed(3),
          ),
        },
        {
          name: '순공헌이익',
          기준안: result.baseline.contribution_el_basis_eok,
          조정안: result.scenario.contribution_el_basis_eok,
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      {/* Scenario Presets Strip */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {PRESETS.map((p) => (
          <button
            key={p.label}
            type="button"
            onClick={() => applyPreset(p.seed)}
            className="group rounded-xl border border-[#E4E0D8] bg-white p-4 text-left transition-all hover:border-[#FF5800] shadow-[0_1px_2px_rgba(24,22,20,0.04)] cursor-pointer"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-[#1F1D1B] group-hover:text-[#D94600]">
                {p.label}
              </span>
              <span className="rounded bg-[#FFF1E8] px-2 py-0.5 text-[10px] font-semibold text-[#C94300]">
                {p.tag}
              </span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-[#6E685F]">{p.desc}</p>
          </button>
        ))}
      </div>

      {/* Parameter Control Bar */}
      <div className="rounded-xl border border-[#E4E0D8] bg-white p-5 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
        <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#F0EDE6] pb-3">
          <div>
            <div className="flex items-center gap-2">
              <Calculator className="h-4 w-4 text-[#FF5800] shrink-0" />
              <h3 className="text-sm font-bold text-[#1F1D1B]">
                심사기준 강화 시뮬레이션 조건 설정
              </h3>
              <span className="rounded bg-[#F2F0EB] px-2 py-0.5 text-[10px] font-semibold text-[#57524B]">
                거절자 추론 방지 · 강화 방향 전용
              </span>
            </div>
            <p className="mt-1 text-[11px] text-[#787167]">
              공시 기준 가정: 평균 조달금리 3.17%(신규 한계 4.30%) · 개인 부실채권 매각가율 50.4%(스트레스 30.0%)
            </p>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-6 items-end">
          <div>
            <label className="block text-[11px] font-semibold text-[#57524B]">취급 시작월</label>
            <select
              value={origFrom}
              onChange={(e) => setOrigFrom(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DCD8CE] bg-[#FAF9F6] px-3 py-2 text-xs font-semibold tabular-nums"
            >
              {meta.obs_months.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-[#57524B]">취급 종료월</label>
            <select
              value={origTo}
              onChange={(e) => setOrigTo(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DCD8CE] bg-[#FAF9F6] px-3 py-2 text-xs font-semibold tabular-nums"
            >
              {meta.obs_months.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-[#57524B]">대상 상품</label>
            <select
              value={product}
              onChange={(e) => setProduct(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DCD8CE] bg-[#FAF9F6] px-3 py-2 text-xs font-semibold"
            >
              <option value="">전체 상품</option>
              {meta.products.map((code) => (
                <option key={code} value={code}>
                  {prodName(code)} ({code})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-[#57524B]">대상 신용점수</label>
            <select
              value={creditBand}
              onChange={(e) => setCreditBand(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DCD8CE] bg-[#FAF9F6] px-3 py-2 text-xs font-semibold tabular-nums"
            >
              <option value="">전체 구간</option>
              {meta.credit_bands.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-[#57524B]">심사기준 조정 레버</label>
            <select
              value={leverType}
              onChange={(e) => setLeverType(e.target.value as WhatIfSeed['leverType'])}
              className="mt-1 w-full rounded-lg border border-[#DCD8CE] bg-[#FAF9F6] px-3 py-2 text-xs font-semibold"
            >
              <option value="exclude_channel">특정 유입 채널 차단</option>
              <option value="min_credit_band">신용점수 하한 상향</option>
              <option value="exclude_multi_debt_3plus">다중채무(3개+) 차단</option>
              <option value="exclude_dsr_40_50">DSR 40~50% 구간 차단</option>
              <option value="max_amount">1건당 한도 상한 축소</option>
            </select>
          </div>

          <div className="flex gap-2">
            {leverType === 'exclude_channel' && (
              <select
                value={excludeChannel}
                onChange={(e) => setExcludeChannel(e.target.value)}
                className="flex-1 rounded-lg border border-[#DCD8CE] bg-white px-2.5 py-2 text-xs font-semibold"
              >
                {meta.channels.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            )}
            {leverType === 'min_credit_band' && (
              <select
                value={minCreditBand}
                onChange={(e) => setMinCreditBand(e.target.value)}
                className="flex-1 rounded-lg border border-[#DCD8CE] bg-white px-2.5 py-2 text-xs font-semibold tabular-nums"
              >
                {meta.credit_bands.slice(1).map((b) => (
                  <option key={b} value={b}>
                    {b} 이상
                  </option>
                ))}
              </select>
            )}
            {leverType === 'max_amount' && (
              <input
                type="number"
                min={10}
                max={10000}
                step={50}
                value={maxAmountManwon}
                onChange={(e) => setMaxAmountManwon(Number(e.target.value))}
                className="w-24 rounded-lg border border-[#DCD8CE] bg-white px-2.5 py-2 text-xs font-semibold tabular-nums"
                title="만원 단위"
              />
            )}
            <button
              type="button"
              onClick={() => executeSim()}
              disabled={loading}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-[#FF5800] px-4 py-2 text-xs font-bold text-white hover:bg-[#E04D00] disabled:bg-[#D6D2C9] transition-colors cursor-pointer whitespace-nowrap"
            >
              <Play className="h-3.5 w-3.5" />
              {loading ? '계산 중' : '실행'}
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-red-800">
            {error}
          </div>
        )}
      </div>

      {/* Simulation Results */}
      {result && (
        <>
          {/* Verdict Banner */}
          <div
            className={`rounded-xl border px-5 py-4 flex flex-wrap items-center justify-between gap-4 ${
              result.direction === 'up'
                ? 'border-emerald-300 bg-emerald-50/70 text-emerald-950'
                : result.direction === 'down'
                  ? 'border-[#FF5800]/40 bg-[#FFF5EE] text-[#262320]'
                  : 'border-[#DCD8CE] bg-white text-[#262320]'
            }`}
          >
            <div className="flex items-center gap-3">
              {result.direction === 'up' ? (
                <CheckCircle2 className="h-5 w-5 text-emerald-700 shrink-0" />
              ) : (
                <Scale className="h-5 w-5 text-[#FF5800] shrink-0" />
              )}
              <div>
                <p className="text-sm font-bold">{result.verdict}</p>
                <p className="mt-0.5 text-xs opacity-80 tabular-nums">
                  분석 범위: {result.scope.orig_from} ~ {result.scope.orig_to} (평균 관측 {result.scope.avg_observed_months}개월) ·
                  감축 취급액 1억원당 공헌이익 변화:{' '}
                  <strong>
                    {result.per_100m_orig.net_change_el_eok !== null
                      ? `${result.per_100m_orig.net_change_el_eok > 0 ? '+' : ''}${result.per_100m_orig.net_change_el_eok}억원`
                      : '-'}
                  </strong>
                </p>
              </div>
            </div>
          </div>

          {/* 4 Delta KPI Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-[#E4E0D8] bg-white p-4">
              <span className="text-xs font-medium text-[#6E685F]">
                순공헌이익 변화 (롤레이트 기대손실 기준)
              </span>
              <div className="mt-2 flex items-baseline gap-1.5 tabular-nums">
                {result.delta.net_contribution_change_el_eok >= 0 ? (
                  <ArrowUpRight className="h-4 w-4 text-emerald-700" />
                ) : (
                  <ArrowDownRight className="h-4 w-4 text-[#D94600]" />
                )}
                <span
                  className={`text-2xl font-bold ${
                    result.delta.net_contribution_change_el_eok >= 0
                      ? 'text-emerald-700'
                      : 'text-[#D94600]'
                  }`}
                >
                  {result.delta.net_contribution_change_el_eok >= 0 ? '+' : ''}
                  {result.delta.net_contribution_change_el_eok.toFixed(3)}억원
                </span>
              </div>
              <p className="mt-1 text-[11px] text-[#857E73] tabular-nums">
                충당금 하한 기준: {result.delta.net_contribution_change_provision_eok >= 0 ? '+' : ''}
                {result.delta.net_contribution_change_provision_eok.toFixed(3)}억원
              </p>
            </div>

            <div className="rounded-xl border border-[#E4E0D8] bg-white p-4">
              <span className="text-xs font-medium text-[#6E685F]">피한 신용손실 (+)</span>
              <div className="mt-2 text-2xl font-bold text-[#1F1D1B] tabular-nums">
                +{result.delta.avoided_loss_el_basis_eok.toFixed(3)}억원
              </div>
              <p className="mt-1 text-[11px] text-[#857E73] tabular-nums">
                절감 조달·변동비 +{result.delta.saved_funding_and_variable_cost_eok.toFixed(3)}억원 별도
              </p>
            </div>

            <div className="rounded-xl border border-[#E4E0D8] bg-white p-4">
              <span className="text-xs font-medium text-[#6E685F]">포기한 이자수익 (-)</span>
              <div className="mt-2 text-2xl font-bold text-[#1F1D1B] tabular-nums">
                {result.delta.forgone_interest_eok.toFixed(3)}억원
              </div>
              <p className="mt-1 text-[11px] text-[#857E73] tabular-nums">
                취급 변화 {result.delta.n_loans_cut.toLocaleString()}건 ({result.delta.orig_amount_cut_eok.toFixed(2)}억원)
              </p>
            </div>

            <div className="rounded-xl border border-[#E4E0D8] bg-white p-4">
              <span className="text-xs font-medium text-[#6E685F]">MOB 3 초기연체율 변화</span>
              <div className="mt-2 text-2xl font-bold text-[#FF5800] tabular-nums">
                {result.baseline.early_delinquency_mob3_pct ?? '-'}% →{' '}
                {result.scenario.early_delinquency_mob3_pct ?? '-'}%
              </div>
              <p className="mt-1 text-[11px] text-[#857E73] tabular-nums">
                변동폭:{' '}
                {result.delta.early_delinquency_mob3_pct_change !== null
                  ? `${result.delta.early_delinquency_mob3_pct_change > 0 ? '+' : ''}${result.delta.early_delinquency_mob3_pct_change}%p`
                  : '-'}
              </p>
            </div>
          </div>

          {/* Chart + Sensitivity & Mature Reference */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="lg:col-span-7 rounded-xl border border-[#E4E0D8] bg-white p-5">
              <h4 className="text-sm font-bold text-[#1F1D1B] border-b border-[#F0EDE6] pb-3">
                기준안 vs 조정안 손익 구조 비교 (단위: 억원)
              </h4>
              <div className="mt-4 h-[260px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EFECE6" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#4A4540' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#787167' }} unit="억" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#DCD8CE',
                        borderRadius: '8px',
                        fontSize: '12px',
                      }}
                      formatter={(v: number) => [`${v}억원`]}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Bar dataKey="기준안" fill="#9C958B" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="조정안" fill="#FF5800" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-5 space-y-4">
              {/* 2x2 Sensitivity Matrix */}
              <div className="rounded-xl border border-[#E4E0D8] bg-white p-5">
                <h4 className="text-sm font-bold text-[#1F1D1B] border-b border-[#F0EDE6] pb-3">
                  2×2 가정 민감도 검증 (순공헌이익 변화)
                </h4>
                <table className="mt-3 w-full text-xs tabular-nums">
                  <thead>
                    <tr className="border-b border-[#ECE9E2] bg-[#FAF9F6] text-[11px] font-semibold text-[#57524B]">
                      <th className="px-3 py-2 text-left">조달금리 가정</th>
                      <th className="px-3 py-2 text-left">매각 회수율</th>
                      <th className="px-3 py-2 text-right">공헌이익 변화</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F2EFE9]">
                    {result.sensitivity_net_change_el_eok.map((g, idx) => (
                      <tr key={idx}>
                        <td className="px-3 py-2 text-[#3D3935]">
                          연 {g.funding_rate_pct}%{' '}
                          <span className="text-[#9C958B]">
                            ({g.funding_rate_pct < 4 ? '평균예수금' : '신규한계'})
                          </span>
                        </td>
                        <td className="px-3 py-2 text-[#3D3935]">
                          {g.sell_recovery_pct}%{' '}
                          <span className="text-[#9C958B]">
                            ({g.sell_recovery_pct > 40 ? '업권평균' : '스트레스'})
                          </span>
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-bold ${
                            g.net_change_el_eok >= 0 ? 'text-emerald-700' : 'text-[#D94600]'
                          }`}
                        >
                          {g.net_change_el_eok >= 0 ? '+' : ''}
                          {g.net_change_el_eok.toFixed(3)}억원
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mature Cohort Reference */}
              {result.mature_reference && (
                <div className="rounded-xl border border-[#E4E0D8] bg-[#FCFBF9] p-4">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-[#1F1D1B]">
                    <Info className="h-3.5 w-3.5 text-[#FF5800]" />
                    평상시 성숙 코호트(12개월+ 관측) 대조 결과
                  </div>
                  {result.mature_reference.delta ? (
                    <div className="mt-2 text-xs leading-relaxed text-[#4A4540] tabular-nums">
                      동일 조치를 평상시 구간(<strong>{result.mature_reference.orig_from} ~ {result.mature_reference.orig_to}</strong>)에
                      상시 적용했다면 순공헌이익은{' '}
                      <strong
                        className={
                          result.mature_reference.delta.net_contribution_change_el_eok >= 0
                            ? 'text-emerald-700'
                            : 'text-[#D94600]'
                        }
                      >
                        {result.mature_reference.delta.net_contribution_change_el_eok >= 0 ? '+' : ''}
                        {result.mature_reference.delta.net_contribution_change_el_eok.toFixed(3)}억원
                      </strong>
                      입니다. {result.mature_reference.verdict}
                    </div>
                  ) : (
                    <p className="mt-1.5 text-xs text-[#6E685F]">{result.mature_reference.note}</p>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Methodological Warnings */}
          <div className="rounded-xl border border-[#ECE9E2] bg-white p-4 space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-bold text-[#4A4540]">
              <AlertCircle className="h-3.5 w-3.5 text-[#857E73]" />
              해석상 유의사항 및 내규 제5조 준수 고지
            </div>
            <ul className="list-disc pl-5 text-[11px] leading-relaxed text-[#6E685F] space-y-0.5">
              {result.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        </>
      )}
    </div>
  );
};
