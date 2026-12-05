import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Eye,
  FileUp,
  Loader2,
  RefreshCw,
  Replace,
  Trash2,
} from 'lucide-react';
import { api } from '../api';
import type { Citation, DocumentItem, User } from '../types';

interface Props {
  user: User;
  onPreviewCitation?: (cit: Citation) => void;
}

export const DocumentsPanel: React.FC<Props> = ({ user, onPreviewCitation }) => {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showUpload, setShowUpload] = useState(false);
  const [replacingDoc, setReplacingDoc] = useState<DocumentItem | null>(null);
  const [error, setError] = useState('');

  // Upload form state
  const [title, setTitle] = useState('');
  const [docType, setDocType] = useState('technical_spec');
  const [dateOfIssue, setDateOfIssue] = useState(() => new Date().toISOString().slice(0, 10));
  const [effectiveDate, setEffectiveDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [pkg, setPkg] = useState('all');
  const [amendsDocKey, setAmendsDocKey] = useState('');
  const [amendsClause, setAmendsClause] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const replaceInputRef = useRef<HTMLInputElement>(null);

  const fetchDocs = async () => {
    try {
      const list = await api.listDocuments();
      setDocs(list);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDocs();
  }, []);

  // Poll while any document is queued or processing
  useEffect(() => {
    const hasPending = docs.some((d) => d.status === 'queued' || d.status === 'processing');
    if (!hasPending) return;
    const t = setInterval(fetchDocs, 2500);
    return () => clearInterval(t);
  }, [docs]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setSubmitting(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('title', title);
      fd.append('doc_type', docType);
      fd.append('date_of_issue', dateOfIssue);
      fd.append('effective_date', effectiveDate);
      fd.append('package', pkg);
      if (docType === 'circular') {
        if (amendsDocKey) fd.append('amends_doc_key', amendsDocKey);
        if (amendsClause) fd.append('amends_clause', amendsClause);
      }
      fd.append('file', file);
      await api.uploadDocument(fd);
      setShowUpload(false);
      setTitle('');
      setFile(null);
      await fetchDocs();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleReplaceFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f || !replacingDoc) return;
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', f);
      await api.replaceDocument(replacingDoc.id, fd);
      setReplacingDoc(null);
      await fetchDocs();
    } catch (err: any) {
      setError(err.message);
    } finally {
      if (replaceInputRef.current) replaceInputRef.current.value = '';
    }
  };

  const statusBadge = (d: DocumentItem) => {
    if (d.status === 'ready') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-xs font-medium">
          <CheckCircle2 className="w-3.5 h-3.5" /> ready
        </span>
      );
    }
    if (d.status === 'processing') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-blue-100 text-blue-800 text-xs font-medium">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> processing
        </span>
      );
    }
    if (d.status === 'queued') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-xs font-medium">
          <Clock className="w-3.5 h-3.5" /> queued
        </span>
      );
    }
    return (
      <span
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-red-100 text-red-800 text-xs font-medium"
        title={d.error_reason || ''}
      >
        <AlertCircle className="w-3.5 h-3.5" /> failed
      </span>
    );
  };

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-5 overflow-y-auto h-full">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Project Document Repository</h2>
          <p className="text-sm text-slate-500">
            Showing {docs.length} accessible documents for role <strong>{user.role}</strong> ({user.packages.join(', ')}).
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={fetchDocs}
            className="px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          {user.role === 'admin' && (
            <button
              onClick={() => setShowUpload((s) => !s)}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <FileUp className="w-4 h-4" /> Upload PDF
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
      )}

      {showUpload && user.role === 'admin' && (
        <form onSubmit={handleUpload} className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-4">
          <h3 className="font-bold text-sm text-slate-900">Upload & Index New PDF Document</h3>
          <div className="grid sm:grid-cols-3 gap-3 text-xs">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Document Title</label>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Circular 07 - GSB Amendment"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Document Type</label>
              <select
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="contract_conditions">Contract Conditions</option>
                <option value="technical_spec">Technical Specification</option>
                <option value="quality_manual">Quality Manual</option>
                <option value="circular">Circular (Amends a Clause)</option>
                <option value="minutes">Minutes of Meeting</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Package Access</label>
              <select
                value={pkg}
                onChange={(e) => setPkg(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="all">all (Project-wide)</option>
                <option value="PKG-1">PKG-1 Only</option>
                <option value="PKG-2">PKG-2 Only</option>
                <option value="PKG-3">PKG-3 Only</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Date of Issue</label>
              <input
                type="date"
                required
                value={dateOfIssue}
                onChange={(e) => setDateOfIssue(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Effective Date</label>
              <input
                type="date"
                required
                value={effectiveDate}
                onChange={(e) => setEffectiveDate(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">PDF File</label>
              <input
                type="file"
                accept=".pdf"
                required
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="w-full text-xs"
              />
            </div>
          </div>

          {docType === 'circular' && (
            <div className="grid sm:grid-cols-2 gap-3 text-xs pt-2 border-t border-slate-100">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Amends Document Key</label>
                <select
                  value={amendsDocKey}
                  onChange={(e) => setAmendsDocKey(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                >
                  <option value="">-- Select target document --</option>
                  {docs
                    .filter((d) => d.doc_type !== 'circular')
                    .map((d) => (
                      <option key={d.doc_key} value={d.doc_key}>
                        {d.title} ({d.doc_key})
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Amends Clause Number</label>
                <input
                  type="text"
                  value={amendsClause}
                  onChange={(e) => setAmendsClause(e.target.value)}
                  placeholder="e.g. 4.12.3"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowUpload(false)}
              className="px-3 py-2 rounded-lg border border-slate-300 text-xs"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-semibold"
            >
              {submitting ? 'Uploading...' : 'Upload & Queue Indexing'}
            </button>
          </div>
        </form>
      )}

      <input
        ref={replaceInputRef}
        type="file"
        accept=".pdf"
        className="hidden"
        onChange={handleReplaceFile}
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
        <table className="min-w-full text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-3 text-left">Document</th>
              <th className="px-3 py-3 text-left">Type / Rank</th>
              <th className="px-3 py-3 text-left">Package</th>
              <th className="px-3 py-3 text-left">Effective</th>
              <th className="px-3 py-3 text-left">Amends</th>
              <th className="px-3 py-3 text-left">Pages / Chunks</th>
              <th className="px-3 py-3 text-left">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading && (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                  Loading documents...
                </td>
              </tr>
            )}
            {docs.map((d) => (
              <tr key={d.id} className="hover:bg-slate-50">
                <td className="px-4 py-3">
                  <div className="font-semibold text-slate-900">{d.title}</div>
                  <div className="text-[11px] text-slate-400">
                    {d.doc_key} • v{d.version} • {d.filename}
                  </div>
                </td>
                <td className="px-3 py-3">
                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                    {d.doc_type}
                  </span>
                </td>
                <td className="px-3 py-3">
                  <span
                    className={`px-2 py-0.5 rounded font-semibold ${
                      d.package === 'all' ? 'bg-slate-100 text-slate-700' : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    {d.package}
                  </span>
                </td>
                <td className="px-3 py-3 text-slate-600">{d.effective_date}</td>
                <td className="px-3 py-3 text-slate-600">
                  {d.amends_doc_key ? `${d.amends_doc_key} Cl. ${d.amends_clause}` : '—'}
                </td>
                <td className="px-3 py-3 text-slate-600">
                  {d.page_count}p / {d.chunk_count}c
                  {d.ocr_pages_count > 0 && (
                    <span className="ml-1 px-1.5 py-0.5 rounded bg-purple-100 text-purple-800 text-[10px]">
                      {d.ocr_pages_count} OCR
                    </span>
                  )}
                </td>
                <td className="px-3 py-3">
                  {statusBadge(d)}
                  {d.error_reason && (
                    <div className="text-[10px] text-red-600 mt-0.5 max-w-[160px] truncate" title={d.error_reason}>
                      {d.error_reason}
                    </div>
                  )}
                </td>
                <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                  {onPreviewCitation && (
                    <button
                      onClick={() =>
                        onPreviewCitation({
                          index: 1,
                          chunk_id: 0,
                          document_id: d.id,
                          doc_key: d.doc_key,
                          doc_title: d.title,
                          page_number: 1,
                          chunk_type: 'text',
                          snippet: d.title,
                          highlight_rects: [],
                          score: 1,
                        })
                      }
                      className="p-1.5 rounded border border-slate-300 hover:bg-slate-100 text-slate-600 inline-flex items-center"
                      title="Preview PDF"
                    >
                      <Eye className="w-3 h-3" />
                    </button>
                  )}
                  {user.role === 'admin' && (
                    <>
                      <button
                        onClick={() => {
                          setReplacingDoc(d);
                          replaceInputRef.current?.click();
                        }}
                        className="px-2 py-1 rounded border border-slate-300 hover:bg-blue-50 hover:border-blue-400 text-slate-700 inline-flex items-center gap-1"
                        title="Replace with corrected PDF version (purges old index)"
                      >
                        <Replace className="w-3 h-3" /> Replace
                      </button>
                      <button
                        onClick={() => api.reindexDocument(d.id).then(fetchDocs)}
                        className="p-1.5 rounded border border-slate-300 hover:bg-slate-100 text-slate-600"
                        title="Re-index"
                      >
                        <RefreshCw className="w-3 h-3" />
                      </button>
                      <button
                        onClick={() => api.deleteDocument(d.id).then(fetchDocs)}
                        className="p-1.5 rounded border border-red-200 hover:bg-red-50 text-red-600"
                        title="Delete"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
