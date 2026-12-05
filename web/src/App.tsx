import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Bot,
  FileSearch,
  SlidersHorizontal,
} from 'lucide-react';
import { fetchDashboard, fetchLogs, fetchMeta, postAsk } from './api';
import { EutternMascot } from './components/EutternMascot';
import { AgentChatView, type ChatTurn } from './components/AgentChatView';
import { PortfolioView } from './components/PortfolioView';
import { WhatIfView, type WhatIfSeed } from './components/WhatIfView';
import { AuditLogView } from './components/AuditLogView';
import type {
  AgentMode,
  AuditLogRow,
  DashboardResponse,
  DisplayNameMode,
  EarlyWarningAlert,
  MetaResponse,
} from './types';

type ActiveTab = 'agent' | 'portfolio' | 'whatif' | 'logs';

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<ActiveTab>('agent');
  const [mode, setMode] = useState<AgentMode>('auto');
  const [displayNames, setDisplayNames] = useState<DisplayNameMode>('real');

  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [dash, setDash] = useState<DashboardResponse | null>(null);
  const [dashLoading, setDashLoading] = useState(false);

  const [selectedMonth, setSelectedMonth] = useState<string>('2026-11');
  const [selectedBy, setSelectedBy] = useState<string>('credit_band');
  const [ewRange, setEwRange] = useState<[string, string]>(['2026-01', '2026-08']);

  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [whatIfSeed, setWhatIfSeed] = useState<WhatIfSeed | null>(null);

  const [logs, setLogs] = useState<AuditLogRow[]>([]);
  const [logSummary, setLogSummary] = useState({ total: 0, refused: 0, normal: 0 });

  const loadMeta = useCallback(async () => {
    const m = await fetchMeta(displayNames);
    setMeta(m);
    return m;
  }, [displayNames]);

  const loadLogs = useCallback(async () => {
    const l = await fetchLogs(50);
    setLogs(l.rows);
    setLogSummary(l.summary);
  }, []);

  useEffect(() => {
    loadMeta().then((m) => {
      setSelectedMonth(m.month_range[1]);
      setEwRange(m.default_ew_range);
    });
    loadLogs();
  }, [loadMeta, loadLogs]);

  useEffect(() => {
    if (!meta) return;
    setDashLoading(true);
    fetchDashboard({
      month: selectedMonth,
      by: selectedBy,
      ewFrom: ewRange[0],
      ewTo: ewRange[1],
      displayNames,
    })
      .then(setDash)
      .finally(() => setDashLoading(false));
  }, [meta, selectedMonth, selectedBy, ewRange, displayNames]);

  const handleJumpToWhatIf = (alert: EarlyWarningAlert) => {
    setWhatIfSeed({
      origFrom: '2026-03',
      origTo: '2026-05',
      product: alert.product,
      creditBand: alert.credit_band,
      leverType: 'exclude_channel',
      excludeChannel: alert.channel,
    });
    setActiveTab('whatif');
  };

  const triggerAgentQuestion = async (question: string) => {
    setActiveTab('agent');
    const turnId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setTurns((prev) => [...prev, { id: turnId, question, loading: true }]);
    try {
      const res = await postAsk(question, mode, displayNames);
      setTurns((prev) =>
        prev.map((t) => (t.id === turnId ? { ...t, response: res, loading: false } : t)),
      );
      loadLogs();
    } catch (err) {
      setTurns((prev) =>
        prev.map((t) =>
          t.id === turnId
            ? { ...t, error: err instanceof Error ? err.message : '요청 실패', loading: false }
            : t,
        ),
      );
    }
  };

  const alertCount = dash?.early_warnings.alerts.filter((a) => a.level === '경보').length ?? 0;

  return (
    <div className="min-h-screen flex flex-col bg-[#F6F5F2] text-[#1F1D1B]">
      {/* Top Enterprise Header (OK Deep Charcoal + Vivid Orange Identity) */}
      <header className="sticky top-0 z-30 border-b border-[#36322E] bg-[#1F1D1B] text-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-3">
          {/* Brand Identity + Eut-tern Intern Mascot */}
          <div className="flex items-center gap-3.5">
            <div className="flex items-center gap-2.5">
              <EutternMascot mood="idle" size="sm" />
              <div>
                <div className="flex items-center gap-2">
                  <span className="inline-flex items-center font-extrabold tracking-tight text-base text-white">
                    <span className="text-[#FF5800] mr-0.5">OK!</span> 여신 리스크 AX 워크스테이션
                  </span>
                  <span className="hidden sm:inline-block rounded bg-[#FF5800] px-1.5 py-0.5 text-[10px] font-bold tracking-tight text-white">
                    읏턴 AI 인턴 PoC
                  </span>
                </div>
                <p className="text-[11px] text-[#A8A298] tabular-nums">
                  합성 개인신용대출 {meta ? `${meta.n_loans.toLocaleString()}건 (${meta.month_range[0]}~${meta.month_range[1]})` : '로딩 중'} · 화이트리스트 검증 아키텍처
                </p>
              </div>
            </div>
          </div>

          {/* Right Global Controls: Mode & Display Name Switch */}
          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            {/* LLM Mode Selector */}
            <div className="flex items-center gap-1.5 rounded-lg border border-[#383430] bg-[#2A2724] px-2.5 py-1.5">
              <span className="text-[11px] text-[#A8A298]">추론 모드</span>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as AgentMode)}
                className="bg-transparent font-semibold text-white focus:outline-none cursor-pointer"
              >
                <option value="auto" className="text-black">
                  auto ({meta?.credentials.resolved_auto ?? 'offline'})
                </option>
                <option value="claude" className="text-black">
                  claude {meta?.credentials.claude ? '(키 감지)' : '(키 없음)'}
                </option>
                <option value="gemini" className="text-black">
                  gemini {meta?.credentials.gemini ? '(키 감지)' : '(키 없음)'}
                </option>
                <option value="offline" className="text-black">
                  offline (규칙 검증)
                </option>
              </select>
            </div>

            {/* Real vs Alias Product Name Toggle */}
            <div className="flex rounded-lg border border-[#383430] bg-[#2A2724] p-0.5 text-[11px] font-semibold">
              <button
                type="button"
                onClick={() => setDisplayNames('real')}
                className={`rounded-md px-2.5 py-1 transition-colors cursor-pointer ${
                  displayNames === 'real'
                    ? 'bg-[#FF5800] text-white'
                    : 'text-[#A8A298] hover:text-white'
                }`}
              >
                실명 상품
              </button>
              <button
                type="button"
                onClick={() => setDisplayNames('alias')}
                className={`rounded-md px-2.5 py-1 transition-colors cursor-pointer ${
                  displayNames === 'alias'
                    ? 'bg-[#FF5800] text-white'
                    : 'text-[#A8A298] hover:text-white'
                }`}
              >
                가명 (공개용)
              </button>
            </div>
          </div>
        </div>

        {/* Sub-navigation Tabs */}
        <div className="border-t border-[#2E2B28] bg-[#262320]">
          <div className="mx-auto flex max-w-7xl items-center gap-1 overflow-x-auto px-5">
            {[
              { id: 'agent', label: '읏턴 AI 진단 에이전트', icon: Bot },
              {
                id: 'portfolio',
                label: '포트폴리오 · 조기경보',
                icon: Activity,
                badge: alertCount > 0 ? `경보 ${alertCount}` : undefined,
              },
              { id: 'whatif', label: '심사기준 조정 시뮬레이터', icon: SlidersHorizontal },
              {
                id: 'logs',
                label: 'AI 보안 · 감사 로그',
                icon: FileSearch,
                badge: logSummary.total > 0 ? `${logSummary.total}` : undefined,
              },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id as ActiveTab)}
                  className={`relative flex items-center gap-2 px-4 py-3 text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer ${
                    active ? 'text-white' : 'text-[#A8A298] hover:text-white'
                  }`}
                >
                  <Icon className={`h-3.5 w-3.5 ${active ? 'text-[#FF5800]' : ''}`} />
                  <span>{tab.label}</span>
                  {tab.badge && (
                    <span
                      className={`rounded-full px-1.5 py-0.2 text-[10px] font-bold tabular-nums ${
                        tab.id === 'portfolio'
                          ? 'bg-[#FF5800] text-white'
                          : 'bg-[#3A3632] text-[#D6D1C7]'
                      }`}
                    >
                      {tab.badge}
                    </span>
                  )}
                  {active && (
                    <span className="absolute inset-x-0 bottom-0 h-[2.5px] bg-[#FF5800]" />
                  )}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* Synthetic Data Compliance Notice Strip */}
      <div className="border-b border-[#E6E2D8] bg-[#EFECE5] px-5 py-2">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 text-[11px] text-[#57524B]">
          <span>
            본 워크스테이션의 모든 데이터는 공개 경영공시·상품설명서·상호저축은행업감독규정의 구조만 모사한{' '}
            <strong className="text-[#1F1D1B]">100% 합성 데이터</strong>이며, 실제 고객 정보는 포함되지 않습니다.
          </span>
          <span className="font-mono text-[#787167]">최종 심사기준 의사결정 권한: 여신심사·리스크관리 담당 부서</span>
        </div>
      </div>

      {/* Main Workspace Container */}
      <main className="mx-auto w-full max-w-7xl flex-1 px-5 py-6">
        {!meta ? (
          <div className="rounded-xl border border-[#E4E0D8] bg-white p-12 text-center text-sm text-[#6E685F]">
            데이터베이스 메타정보를 초기화하는 중입니다...
          </div>
        ) : (
          <>
            {activeTab === 'agent' && (
              <AgentChatView
                mode={mode}
                resolvedMode={meta.credentials.resolved_auto}
                displayNames={displayNames}
                examples={meta.examples}
                turns={turns}
                setTurns={setTurns}
                onLogCreated={loadLogs}
              />
            )}

            {activeTab === 'portfolio' && (
              <PortfolioView
                meta={meta}
                data={dash}
                loading={dashLoading}
                selectedMonth={selectedMonth}
                selectedBy={selectedBy}
                ewRange={ewRange}
                onChangeMonth={setSelectedMonth}
                onChangeBy={setSelectedBy}
                onChangeEwRange={setEwRange}
                onJumpToWhatIf={handleJumpToWhatIf}
                onAskAgent={triggerAgentQuestion}
              />
            )}

            {activeTab === 'whatif' && (
              <WhatIfView meta={meta} displayNames={displayNames} seed={whatIfSeed} />
            )}

            {activeTab === 'logs' && (
              <AuditLogView
                logs={logs}
                summary={logSummary}
                onRefresh={loadLogs}
                onTestGuardrail={triggerAgentQuestion}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
};

export default App;
