import React, { useEffect, useState } from 'react';
import { Activity, DollarSign, MessageSquareWarning, ThumbsDown, ThumbsUp, Timer } from 'lucide-react';
import { api } from '../api';
import type { AdminMetrics, FeedbackItem } from '../types';

export const AdminDashboard: React.FC = () => {
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [metrics, setMetrics] = useState<AdminMetrics | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.getAdminFeedback(), api.getAdminMetrics()])
      .then(([fb, mt]) => {
        setFeedback(fb);
        setMetrics(mt);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="p-8 text-center text-slate-500">Loading admin metrics & feedback...</div>;
  }

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Admin Analytics & User Feedback</h2>
        <p className="text-sm text-slate-500">
          Latency, estimated LLM cost per answer (Stretch), and thumbs up/down comments.
        </p>
      </div>

      {metrics && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
              <Activity className="w-4 h-4 text-blue-600" /> Total Answers / Chunks
            </div>
            <div className="text-2xl font-bold text-slate-900">
              {metrics.summary.total_answers}{' '}
              <span className="text-sm font-normal text-slate-500">
                / {metrics.summary.total_chunks} chunks
              </span>
            </div>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
              <Timer className="w-4 h-4 text-amber-600" /> Avg Answer Latency
            </div>
            <div className="text-2xl font-bold text-slate-900">{metrics.summary.avg_total_ms} ms</div>
            <div className="text-xs text-slate-500">
              Retrieval {metrics.summary.avg_retrieval_ms}ms · LLM {metrics.summary.avg_llm_ms}ms
            </div>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
              <DollarSign className="w-4 h-4 text-emerald-600" /> Cumulative Cost
            </div>
            <div className="text-2xl font-bold text-slate-900">
              ${metrics.summary.total_cost_usd.toFixed(5)}
            </div>
            <div className="text-xs text-slate-500">Local Ollama = $0.00000</div>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
              <MessageSquareWarning className="w-4 h-4 text-purple-600" /> User Feedback Items
            </div>
            <div className="text-2xl font-bold text-slate-900">{feedback.length}</div>
          </div>
        </div>
      )}

      {/* User Feedback */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 font-semibold text-sm text-slate-800">
          User Feedback Log
        </div>
        {feedback.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">No feedback submitted yet.</div>
        ) : (
          <div className="divide-y divide-slate-100">
            {feedback.map((fb) => (
              <div key={fb.id} className="p-4 flex items-start gap-3 text-sm">
                <div
                  className={`p-2 rounded-lg shrink-0 ${
                    fb.rating === 'up' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
                  }`}
                >
                  {fb.rating === 'up' ? <ThumbsUp className="w-4 h-4" /> : <ThumbsDown className="w-4 h-4" />}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 mb-1">
                    <span className="font-semibold text-slate-800">@{fb.username}</span> ({fb.user_role}) ·{' '}
                    {fb.model_used} · {new Date(fb.created_at).toLocaleString()}
                  </div>
                  <div className="text-xs font-medium text-slate-700 mb-1">Q: {fb.question}</div>
                  {fb.comment && (
                    <div className="p-2 rounded bg-amber-50 border border-amber-200 text-xs text-amber-900 mb-1">
                      Comment: {fb.comment}
                    </div>
                  )}
                  <div className="text-xs text-slate-500 line-clamp-2">A: {fb.answer_preview}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Per-Answer Timing & Cost Log */}
      {metrics && metrics.recent_answers.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
          <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 font-semibold text-sm text-slate-800">
            Recent Answer Timing & Token Cost
          </div>
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-2.5">Msg ID</th>
                <th className="px-4 py-2.5">Model</th>
                <th className="px-4 py-2.5">Retrieval</th>
                <th className="px-4 py-2.5">LLM</th>
                <th className="px-4 py-2.5">Total</th>
                <th className="px-4 py-2.5">Tokens (In/Out)</th>
                <th className="px-4 py-2.5">Est. Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {metrics.recent_answers.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-2 font-mono">#{r.id}</td>
                  <td className="px-4 py-2">{r.model_used}</td>
                  <td className="px-4 py-2">{r.retrieval_ms} ms</td>
                  <td className="px-4 py-2">{r.llm_ms} ms</td>
                  <td className="px-4 py-2 font-medium">{r.total_ms} ms</td>
                  <td className="px-4 py-2">
                    {r.prompt_tokens} / {r.completion_tokens}
                  </td>
                  <td className="px-4 py-2">${r.estimated_cost_usd.toFixed(5)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
