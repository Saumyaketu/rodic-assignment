import type {
  AdminMetrics,
  Conversation,
  DemoUser,
  DocumentItem,
  FeedbackItem,
  User,
} from './types';

const TOKEN_KEY = 'rodic_rag_token';

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiFetch<T>(url: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  const resp = await fetch(url, { ...init, headers });
  if (!resp.ok) {
    const errText = await resp.text();
    let detail = errText;
    try {
      detail = JSON.parse(errText).detail || errText;
    } catch {
      // ignore
    }
    throw new Error(detail || `HTTP ${resp.status}`);
  }
  if (resp.status === 204) return undefined as T;
  return resp.json();
}

export const api = {
  getDemoUsers: () => apiFetch<DemoUser[]>('/api/auth/demo-users'),
  login: async (username: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: User }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    setToken(res.access_token);
    return res.user;
  },
  me: () => apiFetch<User>('/api/auth/me'),

  listDocuments: () => apiFetch<DocumentItem[]>('/api/documents'),
  uploadDocument: (formData: FormData) =>
    apiFetch<DocumentItem>('/api/documents', { method: 'POST', body: formData }),
  replaceDocument: (docId: number, formData: FormData) =>
    apiFetch<DocumentItem>(`/api/documents/${docId}/replace`, { method: 'POST', body: formData }),
  deleteDocument: (docId: number) =>
    apiFetch<void>(`/api/documents/${docId}`, { method: 'DELETE' }),
  reindexDocument: (docId: number) =>
    apiFetch<{ status: string }>(`/api/admin/documents/${docId}/reindex`, { method: 'POST' }),

  fetchPageImageBlobUrl: async (docId: number, page: number, chunkId?: number): Promise<string> => {
    const token = getToken();
    const qs = chunkId ? `?chunk_id=${chunkId}` : '';
    const resp = await fetch(`/api/documents/${docId}/pages/${page}/render${qs}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error(`Failed to render page ${page}`);
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  },

  pdfDirectUrl: (docId: number, page: number) => {
    const token = getToken();
    return `/api/documents/${docId}/pdf?token=${encodeURIComponent(token || '')}#page=${page}`;
  },

  listConversations: () => apiFetch<Conversation[]>('/api/chat/conversations'),
  getConversation: (id: number) => apiFetch<Conversation>(`/api/chat/conversations/${id}`),
  deleteConversation: (id: number) =>
    apiFetch<void>(`/api/chat/conversations/${id}`, { method: 'DELETE' }),

  submitFeedback: (messageId: number, rating: 'up' | 'down', comment: string) =>
    apiFetch<{ status: string }>('/api/chat/feedback', {
      method: 'POST',
      body: JSON.stringify({ message_id: messageId, rating, comment }),
    }),

  getAdminFeedback: () => apiFetch<FeedbackItem[]>('/api/admin/feedback'),
  getAdminMetrics: () => apiFetch<AdminMetrics>('/api/admin/metrics'),

  askStream: async (
    payload: { question: string; conversation_id?: number; as_on_date?: string },
    handlers: {
      onMeta?: (data: { conversation_id: number }) => void;
      onToken: (token: string) => void;
      onDone: (data: any) => void;
    }
  ) => {
    const token = getToken();
    const resp = await fetch('/api/chat/ask', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });
    if (!resp.ok || !resp.body) {
      const errBody = await resp.text();
      if (errBody.trim().startsWith('<')) {
        throw new Error(`Service unavailable (HTTP ${resp.status}). Please retry in a few seconds.`);
      }
      throw new Error(errBody || `HTTP ${resp.status}`);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';
      for (const block of parts) {
        let evtName = 'message';
        let dataLine = '';
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) evtName = line.slice(6).trim();
          else if (line.startsWith('data:')) dataLine += line.slice(5).trim();
        }
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine);
        if (evtName === 'meta' && handlers.onMeta) handlers.onMeta(parsed);
        else if (evtName === 'token') handlers.onToken(parsed.token || '');
        else if (evtName === 'done') handlers.onDone(parsed);
      }
    }
  },
};
