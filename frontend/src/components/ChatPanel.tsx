import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  FileText,
  MessageSquarePlus,
  Send,
  Table2,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from 'lucide-react';
import { api } from '../api';
import type { ChatMessage, Citation, Conversation, User } from '../types';

interface Props {
  user: User;
  onSelectCitation: (citation: Citation) => void;
}

const SAMPLE_PROMPTS = [
  { label: 'Amended WMM Rule', q: 'What is the maximum Aggregate Impact Value and compaction requirement for WMM?' },
  { label: 'Exact Clause 13.3', q: 'What does clause 13.3 say word for word?' },
  { label: 'Table: Test Freq', q: 'What is the compaction test frequency and Marshall stability for DBM in Table 2.1?' },
  { label: 'OCR Scanned Doc', q: 'What rock socketing depth is required for Borehole BH-7 at Km 18+200?' },
  { label: 'PKG-2 Restricted', q: 'What is the toll plaza lane width and ROB compensation at Km 24+600?' },
  { label: 'Same-Rank Conflict', q: 'What is the preset expansion joint gap width for minor bridges in PKG-1?' },
  { label: 'Hindi Query', q: 'सबग्रेड के लिए न्यूनतम सीबीआर (CBR) कितना होना चाहिए?' },
  { label: 'Unanswerable', q: 'What is the helicopter landing pad specification on NH-44?' },
];

export const ChatPanel: React.FC<Props> = ({ user, onSelectCitation }) => {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | undefined>(undefined);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [asOnDate, setAsOnDate] = useState<string>(new Date().toISOString().slice(0, 10));
  const [streaming, setStreaming] = useState(false);
  const [feedbackState, setFeedbackState] = useState<Record<number, { rating?: 'up' | 'down'; comment: string; saved?: boolean }>>({});
  const [openClosest, setOpenClosest] = useState<Record<number, boolean>>({});
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadConversations = async () => {
    const list = await api.listConversations();
    setConversations(list);
  };

  useEffect(() => {
    loadConversations().catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streaming]);

  const selectConversation = async (id: number) => {
    const conv = await api.getConversation(id);
    setActiveConvId(conv.id);
    setMessages(conv.messages || []);
    if (conv.as_on_date) setAsOnDate(conv.as_on_date);
  };

  const startNewChat = () => {
    setActiveConvId(undefined);
    setMessages([]);
  };

  const sendQuestion = async (textToSend?: string) => {
    const q = (textToSend ?? input).trim();
    if (!q || streaming) return;
    if (!textToSend) setInput('');
    setStreaming(true);

    const tempUserMsg: ChatMessage = {
      id: Date.now(),
      conversation_id: activeConvId || 0,
      role: 'user',
      content: q,
      citations: [],
      closest_passages: [],
      table_matches: [],
      not_found: false,
      retrieval_ms: 0,
      llm_ms: 0,
      total_ms: 0,
      prompt_tokens: 0,
      completion_tokens: 0,
      estimated_cost_usd: 0,
      model_used: '',
    };

    const tempAssistantId = Date.now() + 1;
    const tempAssistantMsg: ChatMessage = {
      id: tempAssistantId,
      conversation_id: activeConvId || 0,
      role: 'assistant',
      content: '',
      citations: [],
      closest_passages: [],
      table_matches: [],
      not_found: false,
      retrieval_ms: 0,
      llm_ms: 0,
      total_ms: 0,
      prompt_tokens: 0,
      completion_tokens: 0,
      estimated_cost_usd: 0,
      model_used: '',
    };

    setMessages((prev) => [...prev, tempUserMsg, tempAssistantMsg]);

    try {
      await api.askStream(
        {
          question: q,
          conversation_id: activeConvId,
          as_on_date: asOnDate || undefined,
        },
        {
          onMeta: (meta) => {
            if (!activeConvId) setActiveConvId(meta.conversation_id);
          },
          onToken: (tok) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAssistantId ? { ...m, content: m.content + tok } : m))
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      ...m,
                      id: done.message_id || tempAssistantId,
                      conversation_id: done.conversation_id,
                      content: done.content,
                      citations: done.citations || [],
                      closest_passages: done.closest_passages || [],
                      conflict_info: done.conflict_info || null,
                      table_matches: done.table_matches || [],
                      not_found: !!done.not_found,
                      as_on_date: done.as_on_date,
                      retrieval_ms: done.retrieval_ms || 0,
                      llm_ms: done.llm_ms || 0,
                      total_ms: done.total_ms || 0,
                      prompt_tokens: done.prompt_tokens || 0,
                      completion_tokens: done.completion_tokens || 0,
                      estimated_cost_usd: done.estimated_cost_usd || 0,
                      model_used: done.model_used || '',
                    }
                  : m
              )
            );
            if (done.conversation_id) setActiveConvId(done.conversation_id);
            loadConversations().catch(() => {});
          },
        }
      );
    } catch (err: any) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === tempAssistantId ? { ...m, content: `Error: ${err.message || 'Request failed'}` } : m
        )
      );
    } finally {
      setStreaming(false);
    }
  };

  const renderMessageContent = (m: ChatMessage) => {
    if (!m.citations || m.citations.length === 0) {
      return <div className="whitespace-pre-wrap text-sm leading-relaxed">{m.content}</div>;
    }

    // Turn inline [Doc Title, p. X] into clickable citation pills
    const citMap = new Map<string, Citation>();
    for (const c of m.citations) {
      citMap.set(`[${c.doc_title}, p. ${c.page_number}]`.toLowerCase(), c);
    }

    const parts = m.content.split(/(\[[^\]]+,\s*p\.\s*\d+\])/gi);
    return (
      <div className="whitespace-pre-wrap text-sm leading-relaxed">
        {parts.map((part, idx) => {
          const matched = citMap.get(part.toLowerCase());
          if (matched) {
            return (
              <button
                key={idx}
                type="button"
                onClick={() => onSelectCitation(matched)}
                className="inline-flex items-center gap-1 mx-0.5 px-1.5 py-0.5 rounded bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 text-xs font-medium align-baseline transition"
                title="Open cited page in PDF viewer"
              >
                <FileText className="w-3 h-3" />
                {matched.doc_title}, p. {matched.page_number}
              </button>
            );
          }
          return <React.Fragment key={idx}>{part}</React.Fragment>;
        })}
      </div>
    );
  };

  const sendFeedback = async (msgId: number, rating: 'up' | 'down', comment: string) => {
    await api.submitFeedback(msgId, rating, comment);
    setFeedbackState((prev) => ({ ...prev, [msgId]: { rating, comment, saved: true } }));
  };

  return (
    <div className="flex h-full min-h-0">
      {/* Left conversation list */}
      <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col border-r border-slate-800 shrink-0 hidden md:flex">
        <div className="p-3 border-b border-slate-800">
          <button
            onClick={startNewChat}
            className="w-full py-2 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium flex items-center justify-center gap-2 transition"
          >
            <MessageSquarePlus className="w-4 h-4" /> New Chat
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.map((c) => (
            <div
              key={c.id}
              onClick={() => selectConversation(c.id)}
              className={`group px-3 py-2 rounded-lg text-xs cursor-pointer flex items-center justify-between gap-2 ${
                activeConvId === c.id ? 'bg-slate-800 text-white font-medium' : 'hover:bg-slate-800/50 text-slate-300'
              }`}
            >
              <span className="truncate">{c.title}</span>
              <button
                onClick={async (e) => {
                  e.stopPropagation();
                  await api.deleteConversation(c.id);
                  if (activeConvId === c.id) startNewChat();
                  loadConversations();
                }}
                className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-red-400"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
        <div className="p-3 border-t border-slate-800 text-xs text-slate-400">
          Logged in as <span className="text-slate-200 font-medium">{user.full_name}</span>
          <div className="text-[11px] text-amber-400 mt-0.5">
            Access: {user.role === 'engineer' ? user.packages.join(', ') : 'All Packages'}
          </div>
        </div>
      </aside>

      {/* Main chat pane */}
      <div className="flex-1 flex flex-col min-w-0 bg-slate-50">
        {/* Top controls bar with Variant C As-On Date */}
        <div className="px-4 py-2.5 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs text-slate-600">
            <Calendar className="w-4 h-4 text-blue-600" />
            <span className="font-medium text-slate-800">Rules As On Date (Variant C):</span>
            <input
              type="date"
              value={asOnDate}
              onChange={(e) => setAsOnDate(e.target.value)}
              className="px-2 py-1 border border-slate-300 rounded text-xs font-medium text-slate-800"
            />
            <button
              type="button"
              onClick={() => setAsOnDate('2025-06-01')}
              className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 text-[11px]"
            >
              Pre-Circulars (2025-06-01)
            </button>
            <button
              type="button"
              onClick={() => setAsOnDate(new Date().toISOString().slice(0, 10))}
              className="px-2 py-1 rounded bg-blue-50 hover:bg-blue-100 text-blue-700 text-[11px]"
            >
              Today
            </button>
          </div>
          <div className="text-xs text-slate-500">
            Follow-ups supported (e.g., &ldquo;and for DBM?&rdquo;)
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-5">
          {messages.length === 0 && (
            <div className="max-w-3xl mx-auto py-8">
              <h2 className="text-lg font-bold text-slate-800 mb-1">
                Ask anything about NH-44 Project Documents
              </h2>
              <p className="text-sm text-slate-500 mb-5">
                Every answer is grounded in documents you are authorized to access, cites exact pages,
                applies the latest active circular as of {asOnDate}, and never guesses.
              </p>
              <div className="grid sm:grid-cols-2 gap-2.5">
                {SAMPLE_PROMPTS.map((sp) => (
                  <button
                    key={sp.label}
                    onClick={() => sendQuestion(sp.q)}
                    className="text-left p-3 rounded-xl bg-white border border-slate-200 hover:border-blue-400 hover:shadow-sm transition"
                  >
                    <div className="text-xs font-semibold text-blue-700 mb-0.5">{sp.label}</div>
                    <div className="text-xs text-slate-600 line-clamp-2">{sp.q}</div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) => (
            <div
              key={m.id}
              className={`max-w-3xl mx-auto flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`rounded-2xl px-4 py-3 shadow-sm ${
                  m.role === 'user'
                    ? 'bg-blue-700 text-white max-w-[80%]'
                    : 'bg-white border border-slate-200 text-slate-800 w-full'
                }`}
              >
                {m.role === 'user' ? (
                  <div className="text-sm">{m.content}</div>
                ) : (
                  <div className="space-y-3">
                    {m.content ? (
                      renderMessageContent(m)
                    ) : (
                      <div className="text-xs text-slate-400 italic">Searching & generating cited answer...</div>
                    )}

                    {/* Variant D Conflict Banner */}
                    {m.conflict_info?.detected && (
                      <div className="p-3 rounded-xl bg-amber-50 border border-amber-300 text-xs space-y-2">
                        <div className="flex items-center gap-1.5 font-bold text-amber-900">
                          <AlertTriangle className="w-4 h-4 text-amber-600" />
                          Conflicting Same-Rank Documents (Neither Supersedes the Other)
                        </div>
                        <div className="grid sm:grid-cols-2 gap-2">
                          {m.conflict_info.positions.map((pos, i) => (
                            <div key={i} className="p-2.5 rounded-lg bg-white border border-amber-200">
                              <div className="font-semibold text-slate-800">{pos.doc_title}</div>
                              <div className="text-[11px] text-slate-500 mb-1">
                                Issued: {pos.date_of_issue} · Page {pos.page_number}
                              </div>
                              <div className="text-slate-700 line-clamp-4">{pos.snippet}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Variant B Exact Table Row Card */}
                    {m.table_matches && m.table_matches.length > 0 && (
                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-2">
                        <div className="flex items-center gap-1.5 font-semibold text-slate-700">
                          <Table2 className="w-4 h-4 text-blue-600" /> Matched Table Row(s)
                        </div>
                        {m.table_matches.map((tm, i) => (
                          <div key={i} className="overflow-x-auto">
                            <div className="text-[11px] text-slate-500 mb-1">
                              {tm.doc_title}, Page {tm.page_number}
                            </div>
                            <table className="w-full border-collapse text-left bg-white">
                              <thead>
                                <tr className="bg-slate-100">
                                  {tm.headers.map((h, hi) => (
                                    <th key={hi} className="border border-slate-300 px-2 py-1 font-semibold">
                                      {h}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody>
                                {tm.matched_rows.map((r, ri) => (
                                  <tr key={ri} className="bg-amber-50/40">
                                    {r.map((cell, ci) => (
                                      <td key={ci} className="border border-slate-300 px-2 py-1">
                                        {cell}
                                      </td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Verified Citations */}
                    {m.citations && m.citations.length > 0 && (
                      <div className="pt-2 border-t border-slate-100">
                        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                          Verified Sources (click to open & highlight)
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {m.citations.map((cit, i) => (
                            <button
                              key={i}
                              onClick={() => onSelectCitation(cit)}
                              className="px-2.5 py-1 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-800 border border-blue-200 text-xs font-medium flex items-center gap-1.5 transition"
                            >
                              <FileText className="w-3.5 h-3.5" />
                              {cit.doc_title} · p. {cit.page_number}
                              {cit.clause_number ? ` (Cl. ${cit.clause_number})` : ''}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Core 4: No-guessing closest passages */}
                    {m.not_found && m.closest_passages && m.closest_passages.length > 0 && (
                      <div className="pt-2 border-t border-slate-100">
                        <button
                          onClick={() =>
                            setOpenClosest((prev) => ({ ...prev, [m.id]: !prev[m.id] }))
                          }
                          className="text-xs font-medium text-slate-600 hover:text-blue-700 underline"
                        >
                          {openClosest[m.id] ? 'Hide' : 'Show'} closest passages checked ({m.closest_passages.length})
                        </button>
                        {openClosest[m.id] && (
                          <div className="mt-2 space-y-2">
                            {m.closest_passages.map((cp, i) => (
                              <div
                                key={i}
                                onClick={() => onSelectCitation(cp)}
                                className="p-2.5 rounded-lg bg-slate-50 hover:bg-blue-50 border border-slate-200 text-xs cursor-pointer"
                              >
                                <div className="font-semibold text-slate-700">
                                  {cp.doc_title}, Page {cp.page_number}
                                </div>
                                <div className="text-slate-600 mt-0.5 line-clamp-2">{cp.snippet}</div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Metrics + Feedback */}
                    {m.content && !streaming && (
                      <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                        <div>
                          {m.total_ms > 0 && (
                            <span>
                              {m.total_ms}ms (retrieval {m.retrieval_ms}ms, LLM {m.llm_ms}ms) · $
                              {m.estimated_cost_usd.toFixed(5)} · {m.model_used}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5">
                          <button
                            onClick={() =>
                              setFeedbackState((prev) => ({
                                ...prev,
                                [m.id]: {
                                  rating: 'up',
                                  comment: prev[m.id]?.comment || '',
                                },
                              }))
                            }
                            className={`p-1 rounded hover:bg-emerald-50 ${
                              feedbackState[m.id]?.rating === 'up' ? 'text-emerald-600 bg-emerald-50' : 'text-slate-400'
                            }`}
                            title="Helpful"
                          >
                            <ThumbsUp className="w-3.5 h-3.5" />
                          </button>
                          <button
                            onClick={() =>
                              setFeedbackState((prev) => ({
                                ...prev,
                                [m.id]: {
                                  rating: 'down',
                                  comment: prev[m.id]?.comment || '',
                                },
                              }))
                            }
                            className={`p-1 rounded hover:bg-red-50 ${
                              feedbackState[m.id]?.rating === 'down' ? 'text-red-600 bg-red-50' : 'text-slate-400'
                            }`}
                            title="Needs improvement"
                          >
                            <ThumbsDown className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    )}

                    {feedbackState[m.id]?.rating && !feedbackState[m.id]?.saved && (
                      <div className="flex gap-2 pt-1">
                        <input
                          type="text"
                          value={feedbackState[m.id]?.comment || ''}
                          onChange={(e) =>
                            setFeedbackState((prev) => ({
                              ...prev,
                              [m.id]: { ...prev[m.id], comment: e.target.value },
                            }))
                          }
                          placeholder="Optional feedback comment for admin..."
                          className="flex-1 px-2.5 py-1 text-xs border border-slate-300 rounded-lg"
                        />
                        <button
                          onClick={() =>
                            sendFeedback(
                              m.id,
                              feedbackState[m.id].rating!,
                              feedbackState[m.id]?.comment || ''
                            )
                          }
                          className="px-3 py-1 rounded-lg bg-slate-800 text-white text-xs"
                        >
                          Submit
                        </button>
                      </div>
                    )}
                    {feedbackState[m.id]?.saved && (
                      <div className="text-[11px] text-emerald-600">Feedback recorded — thank you!</div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        {/* Input box */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion();
          }}
          className="p-4 bg-white border-t border-slate-200"
        >
          <div className="max-w-3xl mx-auto flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question in English or Hindi (e.g., 'What does clause 13.3 say?' or 'and for DBM?')..."
              className="flex-1 px-4 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
              disabled={streaming}
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="px-5 py-2.5 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-sm font-medium flex items-center gap-2 disabled:opacity-50 transition"
            >
              <Send className="w-4 h-4" /> Ask
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
