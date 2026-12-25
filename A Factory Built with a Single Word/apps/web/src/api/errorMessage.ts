interface ApiErrorCheck {
  name?: string;
  detail?: string;
  message?: string;
}

interface ApiErrorPayload {
  detail?: string | {
    code?: string;
    message?: string;
    issues?: Array<{ message?: string }>;
    checks?: ApiErrorCheck[];
  };
  message?: string;
  errors?: Array<{ msg?: string }>;
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  const candidate = error as {
    message?: string;
    response?: { data?: ApiErrorPayload };
  };
  const payload = candidate.response?.data;
  if (typeof payload?.detail === 'string') return payload.detail;
  if (payload?.detail && typeof payload.detail === 'object') {
    const base = payload.detail.message ?? fallback;
    if (payload.detail.checks?.length) {
      const reasons = payload.detail.checks
        .map((c) => {
          const d = c.detail ?? c.message ?? '';
          return c.name && d ? `${c.name}（${d}）` : (c.name || d);
        })
        .filter(Boolean)
        .join('；');
      if (reasons) return `${base}：${reasons}`;
    }
    if (payload.detail.issues?.[0]?.message) {
      return `${base}：${payload.detail.issues[0].message}`;
    }
    if (typeof payload.detail.message === 'string') return payload.detail.message;
  }
  if (payload?.errors?.[0]?.msg) return payload.errors[0].msg;
  if (payload?.message) return payload.message;
  if (candidate.message && !candidate.message.startsWith('Request failed with status code')) {
    return candidate.message;
  }
  return fallback;
}
