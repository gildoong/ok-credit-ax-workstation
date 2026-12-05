import type {
  AgentMode,
  AskResponse,
  AuditLogRow,
  DashboardResponse,
  DisplayNameMode,
  MetaResponse,
  WhatIfResponse,
} from './types';

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `요청 실패 (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) msg = data.detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function fetchMeta(displayNames: DisplayNameMode): Promise<MetaResponse> {
  const res = await fetch(`/api/meta?display_names=${displayNames}`);
  return handleJson<MetaResponse>(res);
}

export async function postAsk(
  question: string,
  mode: AgentMode,
  displayNames: DisplayNameMode,
): Promise<AskResponse> {
  const res = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, mode, display_names: displayNames }),
  });
  return handleJson<AskResponse>(res);
}

export async function fetchDashboard(params: {
  month?: string;
  by?: string;
  ewFrom?: string;
  ewTo?: string;
  displayNames: DisplayNameMode;
}): Promise<DashboardResponse> {
  const q = new URLSearchParams({ display_names: params.displayNames });
  if (params.month) q.set('month', params.month);
  if (params.by) q.set('by', params.by);
  if (params.ewFrom) q.set('ew_from', params.ewFrom);
  if (params.ewTo) q.set('ew_to', params.ewTo);
  const res = await fetch(`/api/dashboard?${q.toString()}`);
  return handleJson<DashboardResponse>(res);
}

export async function postWhatIf(payload: {
  orig_from: string;
  orig_to: string;
  scope: Record<string, string | null>;
  action: Record<string, unknown>;
  funding_rate_pct?: number;
  sell_recovery_pct?: number;
  display_names: DisplayNameMode;
}): Promise<WhatIfResponse> {
  const res = await fetch('/api/whatif', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handleJson<WhatIfResponse>(res);
}

export async function fetchLogs(limit = 50): Promise<{
  rows: AuditLogRow[];
  summary: { total: number; refused: number; normal: number };
}> {
  const res = await fetch(`/api/logs?limit=${limit}`);
  return handleJson(res);
}
