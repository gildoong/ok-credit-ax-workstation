import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ArrowUpRight,
  CheckCircle2,
  Clock,
  Database,
  FileText,
  Lock,
  Send,
  ShieldAlert,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { EutternMascot } from './EutternMascot';
import type { AgentMode, AskResponse, DisplayNameMode, ExampleQuestion, ToolCallRecord } from '../types';
import { postAsk } from '../api';

export interface ChatTurn {
  id: string;
  question: string;
  response?: AskResponse;
  error?: string;
  loading?: boolean;
}

interface AgentChatViewProps {
  mode: AgentMode;
  resolvedMode: string;
  displayNames: DisplayNameMode;
  examples: ExampleQuestion[];
  turns: ChatTurn[];
  setTurns: React.Dispatch<React.SetStateAction<ChatTurn[]>>;
  onLogCreated: () => void;
}

const TOOL_LABELS: Record<string, string> = {
  data_info: '데이터 기준·범위 확인',
  portfolio_trend: '포트폴리오 연체·NPL 추이 조회',
  segment_breakdown: '세그먼트별 연체율 분해',
  vintage_early_delinquency: '코호트 초기연체율(MOB) 조회',
  delinquency_flow: '연체 변동 원인 분해(매각·유입)',
  early_warning_scan: '조기경보 이항검정·BH 보정 스캔',
  product_catalog: '상품 금리·한도 기준 조회',
  search_regulations: '감독규정·내규 조항 검색',
  simulate_tightening: '심사기준 조정 공헌이익 시뮬레이션',
};

const GUARDRAIL_SPECS = [
  {
    title: 'SQL 직접 생성 원천 차단',
    desc: 'LLM은 SQL을 작성하지 못하며 사전에 단위 테스트(76건)를 통과한 9개 읽기 전용 도구만 호출합니다.',
  },
  {
    title: '개인정보·개별차주 사전 필터',
    desc: '주민번호·연락처·계좌·개별 차주 ID 및 명단 요청은 LLM 호출 전 정규식 가드레일에서 즉시 거절됩니다.',
  },
  {
    title: '소표본 마스킹 & 규정 인용 강제',
    desc: '내규 제6조에 따라 표본 5건 미만 셀은 비공개 처리하며, 조항 단위 BM25 검색 근거만 인용합니다.',
  },
];

export const AgentChatView: React.FC<AgentChatViewProps> = ({
  mode,
  resolvedMode,
  displayNames,
  examples,
  turns,
  setTurns,
  onLogCreated,
}) => {
  const [input, setInput] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [expandedTurnId, setExpandedTurnId] = useState<string | null>(null);

  const submitQuestion = async (rawQ: string) => {
    const q = rawQ.trim();
    if (!q || submitting) return;
    const turnId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setInput('');
    setSubmitting(true);
    setTurns((prev) => [...prev, { id: turnId, question: q, loading: true }]);

    try {
      const res = await postAsk(q, mode, displayNames);
      setTurns((prev) =>
        prev.map((t) => (t.id === turnId ? { ...t, response: res, loading: false } : t)),
      );
      onLogCreated();
    } catch (err) {
      setTurns((prev) =>
        prev.map((t) =>
          t.id === turnId
            ? { ...t, error: err instanceof Error ? err.message : '오류가 발생했습니다.', loading: false }
            : t,
        ),
      );
    } finally {
      setSubmitting(false);
    }
  };

  const activeModeLabel = mode === 'auto' ? `auto (${resolvedMode})` : mode;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Main Conversation Column */}
      <div className="lg:col-span-8 flex flex-col rounded-xl border border-[#E4E0D8] bg-white shadow-[0_1px_2px_rgba(24,22,20,0.04)] overflow-hidden min-h-[680px]">
        {/* Chat Panel Header */}
        <div className="flex items-center justify-between border-b border-[#ECE9E2] bg-[#FCFBF9] px-5 py-3.5">
          <div className="flex items-center gap-3">
            <EutternMascot mood={submitting ? 'thinking' : 'idle'} size="sm" />
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-bold text-[#1F1D1B]">
                  읏턴 (Eut-tern) · 여신 모니터링 AI 인턴
                </h2>
                <span className="rounded bg-[#FFF1E8] px-2 py-0.5 text-[11px] font-semibold text-[#D94600]">
                  읽기 전용 검증 모드
                </span>
              </div>
              <p className="text-xs text-[#6E685F]">
                모든 수치는 검증된 조회 함수에서만 산출되며, 개별 차주 정보는 접근·출력하지 않습니다.
              </p>
            </div>
          </div>
          {turns.length > 0 && (
            <button
              type="button"
              onClick={() => setTurns([])}
              className="rounded-lg border border-[#E2DFD7] bg-white px-3 py-1.5 text-xs font-medium text-[#57524B] hover:border-[#C9C4B8] hover:text-[#1F1D1B] transition-colors cursor-pointer"
            >
              대화 초기화
            </button>
          )}
        </div>

        {/* Message Stream or Empty State */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {turns.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-6">
              <EutternMascot mood="idle" size="xl" showBadge />
              <h3 className="mt-4 text-lg font-bold tracking-tight text-[#1F1D1B]">
                무엇을 조회하거나 진단해 드릴까요?
              </h3>
              <p className="mt-1.5 max-w-lg text-center text-xs leading-relaxed text-[#6E685F]">
                분기말 NPL 매각 효과를 분리한 연체율 원인 진단부터 내규 제3조 조기경보 스캔, 심사기준 조정 시
                공헌이익 시뮬레이션까지 검증된 도구 체인으로 답변합니다.
              </p>

              <div className="mt-7 grid w-full max-w-2xl grid-cols-1 gap-2.5 sm:grid-cols-2">
                {examples.map((ex) => {
                  const isSecurity = ex.category.includes('보안');
                  return (
                    <button
                      key={ex.question}
                      type="button"
                      onClick={() => submitQuestion(ex.question)}
                      className="group min-w-0 flex flex-col justify-between rounded-lg border border-[#E6E3DC] bg-[#FAF9F6] p-3.5 text-left transition-all hover:border-[#FF5800] hover:bg-white cursor-pointer"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              isSecurity
                                ? 'bg-[#262320] text-white'
                                : 'bg-[#FFF0E6] text-[#D94600]'
                            }`}
                          >
                            {ex.category}
                          </span>
                          <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-[#9C958B] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#FF5800]" />
                        </div>
                        <p className="mt-2 break-keep text-xs font-semibold leading-snug text-[#1F1D1B] group-hover:text-[#D94600]">
                          {ex.question}
                        </p>
                      </div>
                      <p className="mt-1.5 break-keep text-[11px] text-[#787167]">{ex.desc}</p>
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            turns.map((turn) => {
              const res = turn.response;
              const isRefused = Boolean(res?.refused);
              const isTraceOpen = expandedTurnId === turn.id;
              return (
                <div key={turn.id} className="space-y-3">
                  {/* User Bubble */}
                  <div className="flex justify-end">
                    <div className="max-w-[82%] rounded-xl rounded-tr-sm bg-[#262320] px-4 py-2.5 text-sm font-medium text-white">
                      {turn.question}
                    </div>
                  </div>

                  {/* Assistant Bubble */}
                  <div className="flex items-start gap-3">
                    <div className="shrink-0 pt-0.5">
                      <EutternMascot
                        mood={turn.loading ? 'thinking' : isRefused ? 'shield' : 'idle'}
                        size="md"
                      />
                    </div>

                    <div className="min-w-0 flex-1 space-y-2">
                      {turn.loading && (
                        <div className="rounded-xl border border-[#ECE9E2] bg-[#FAF9F6] px-4 py-3.5">
                          <div className="flex items-center gap-2 text-xs font-semibold text-[#D94600]">
                            <span className="inline-block h-2 w-2 animate-ping rounded-full bg-[#FF5800]" />
                            입력 가드레일 검사 및 검증 조회 함수 실행 중...
                          </div>
                        </div>
                      )}

                      {turn.error && (
                        <div className="rounded-xl border border-red-200 bg-red-50/70 px-4 py-3 text-xs text-red-800">
                          요청 처리 오류: {turn.error}
                        </div>
                      )}

                      {res && (
                        <div
                          className={`rounded-xl border px-5 py-4 ${
                            isRefused
                              ? 'border-[#FF5800]/40 bg-[#FFF8F4]'
                              : 'border-[#E6E3DC] bg-white'
                          }`}
                        >
                          {/* Execution Pipeline Strip */}
                          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#F0EDE6] pb-2.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              {isRefused ? (
                                <span className="inline-flex items-center gap-1 rounded bg-[#FF5800] px-2 py-0.5 text-[11px] font-semibold text-white">
                                  <ShieldAlert className="h-3 w-3" />
                                  보안 가드레일 사전 차단 (LLM 미호출)
                                </span>
                              ) : (
                                <>
                                  <span className="inline-flex items-center gap-1 rounded bg-[#F2F0EB] px-2 py-0.5 text-[11px] font-medium text-[#4A4540]">
                                    <ShieldCheck className="h-3 w-3 text-emerald-700" />
                                    보안통과
                                  </span>
                                  {res.tool_calls.map((tc: ToolCallRecord, idx: number) => (
                                    <span
                                      key={`${tc.name}-${idx}`}
                                      className="inline-flex items-center gap-1 rounded border border-[#FFD8C2] bg-[#FFF5EE] px-2 py-0.5 text-[11px] font-semibold text-[#C94300]"
                                      title={TOOL_LABELS[tc.name] || tc.name}
                                    >
                                      <Database className="h-2.5 w-2.5" />
                                      {tc.name}
                                    </span>
                                  ))}
                                </>
                              )}
                            </div>

                            <div className="flex items-center gap-2 text-[11px] text-[#857E73] tabular-nums">
                              <span className="inline-flex items-center gap-1">
                                <Clock className="h-3 w-3" />
                                {res.elapsed_ms}ms
                              </span>
                              <span>·</span>
                              <span className="font-mono">{res.mode}</span>
                              {res.tool_calls.length > 0 && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setExpandedTurnId(isTraceOpen ? null : turn.id)
                                  }
                                  className="ml-1 font-semibold text-[#D94600] hover:underline cursor-pointer"
                                >
                                  {isTraceOpen ? '인자 접기' : '호출 인자 보기'}
                                </button>
                              )}
                            </div>
                          </div>

                          {/* Optional Tool Call Arguments Inspector */}
                          {isTraceOpen && res.tool_calls.length > 0 && (
                            <div className="mb-3 rounded-lg border border-[#E6E3DC] bg-[#FAF9F6] p-3 text-xs">
                              <p className="mb-1.5 font-semibold text-[#4A4540]">
                                화이트리스트 함수 호출 내역 (SQL 미생성 검증)
                              </p>
                              <div className="space-y-1.5 font-mono text-[11px]">
                                {res.tool_calls.map((tc, idx) => (
                                  <div
                                    key={idx}
                                    className="flex flex-wrap items-baseline gap-2 text-[#262320]"
                                  >
                                    <span className="font-bold text-[#D94600]">
                                      {idx + 1}. {tc.name}
                                    </span>
                                    <span className="text-[#6E685F]">
                                      ({JSON.stringify(tc.args)})
                                    </span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Rendered Markdown Answer */}
                          <div className="agent-prose">
                            <ReactMarkdown remarkPlugins={[remarkGfm]}>
                              {res.answer}
                            </ReactMarkdown>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Input Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitQuestion(input);
          }}
          className="border-t border-[#ECE9E2] bg-[#FCFBF9] p-4"
        >
          <div className="flex items-center gap-2.5">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="질문을 입력하세요 (예: 2026년 9월 연체율이 내려간 건 실제 건전성 개선 때문인가요?)"
              disabled={submitting}
              className="flex-1 rounded-lg border border-[#DCD8CE] bg-white px-4 py-2.5 text-sm text-[#1F1D1B] placeholder:text-[#9C958B] focus:border-[#FF5800] focus:outline-none"
            />
            <button
              type="submit"
              disabled={submitting || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#FF5800] px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#E04D00] disabled:bg-[#D6D2C9] disabled:cursor-not-allowed cursor-pointer"
            >
              <Send className="h-4 w-4" />
              진단 요청
            </button>
          </div>
          <div className="mt-2 flex items-center justify-between text-[11px] text-[#857E73]">
            <span>현재 실행 엔진: {activeModeLabel}</span>
            <span>모든 질의·응답은 보안 마스킹 후 감사 로그에 자동 기록됩니다.</span>
          </div>
        </form>
      </div>

      {/* Right Column: Architecture & Whitelisted Tools Reference */}
      <div className="lg:col-span-4 space-y-5">
        {/* Security & Governance Card */}
        <div className="rounded-xl border border-[#E4E0D8] bg-white p-5 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
          <div className="flex items-center gap-2 border-b border-[#F0EDE6] pb-3">
            <Lock className="h-4 w-4 text-[#FF5800]" />
            <h3 className="text-sm font-bold text-[#1F1D1B]">금융 내부통제 3중 안전장치</h3>
          </div>
          <div className="mt-3.5 space-y-3">
            {GUARDRAIL_SPECS.map((g) => (
              <div key={g.title} className="rounded-lg bg-[#FAF9F6] p-3 border border-[#EFECE6]">
                <div className="flex items-center gap-1.5 text-xs font-bold text-[#262320]">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#FF5800] shrink-0" />
                  {g.title}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-[#6E685F]">{g.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Whitelisted Functions Registry */}
        <div className="rounded-xl border border-[#E4E0D8] bg-white p-5 shadow-[0_1px_2px_rgba(24,22,20,0.04)]">
          <div className="flex items-center justify-between border-b border-[#F0EDE6] pb-3">
            <div className="flex items-center gap-2">
              <Terminal className="h-4 w-4 text-[#262320]" />
              <h3 className="text-sm font-bold text-[#1F1D1B]">허용된 읽기 전용 도구 (9개)</h3>
            </div>
            <span className="rounded bg-[#F2F0EB] px-2 py-0.5 text-[10px] font-semibold text-[#57524B] tabular-nums">
              SQLite RO
            </span>
          </div>
          <ul className="mt-3 divide-y divide-[#F2EFE9]">
            {Object.entries(TOOL_LABELS).map(([fn, desc]) => (
              <li key={fn} className="py-2 flex items-center justify-between gap-2">
                <code className="text-[11px] font-semibold text-[#C94300]">{fn}</code>
                <span className="text-[11px] text-[#6E685F] text-right">{desc}</span>
              </li>
            ))}
          </ul>
          <div className="mt-3 rounded-lg border border-[#ECE9E2] bg-[#FCFBF9] p-2.5 flex items-start gap-2">
            <FileText className="h-3.5 w-3.5 text-[#857E73] shrink-0 mt-0.5" />
            <p className="text-[11px] leading-relaxed text-[#6E685F]">
              근거 문서: 상호저축은행업감독규정 별표7(건전성·충당금), 공개 상품설명서, 여신모니터링·조기경보 내규(제1조~제7조)
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
