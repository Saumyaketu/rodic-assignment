import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ExternalLink, Highlighter, X, ZoomIn, ZoomOut } from 'lucide-react';
import { api } from '../api';
import type { Citation } from '../types';

interface Props {
  citation: Citation;
  onClose: () => void;
}

export const PdfCitationViewer: React.FC<Props> = ({ citation, onClose }) => {
  const [page, setPage] = useState<number>(citation.page_number);
  const [imgUrl, setImgUrl] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string>('');
  const [zoom, setZoom] = useState<number>(1);
  const [showHighlights, setShowHighlights] = useState<boolean>(true);

  useEffect(() => {
    setPage(citation.page_number);
  }, [citation.document_id, citation.page_number, citation.chunk_id]);

  useEffect(() => {
    let active = true;
    let prevUrl = '';
    setLoading(true);
    setError('');

    const chunkParam = page === citation.page_number ? citation.chunk_id : undefined;
    api
      .fetchPageImageBlobUrl(citation.document_id, page, chunkParam)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        prevUrl = url;
        setImgUrl(url);
      })
      .catch((err: any) => {
        if (active) setError(err.message || 'Could not load PDF page');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      if (prevUrl) URL.revokeObjectURL(prevUrl);
    };
  }, [citation.document_id, citation.page_number, citation.chunk_id, page]);

  const rects = page === citation.page_number ? citation.highlight_rects || [] : [];

  return (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100 border-l border-slate-700">
      <div className="px-4 py-3 bg-slate-800 border-b border-slate-700 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="text-xs font-semibold text-amber-400 uppercase tracking-wider">
            Verified Citation · Page {page}
          </div>
          <div className="text-sm font-medium truncate" title={citation.doc_title}>
            {citation.doc_title}
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 rounded-lg hover:bg-slate-700 text-slate-300"
          title="Close viewer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="px-4 py-2 bg-slate-800/70 border-b border-slate-700 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page <= 1}
            className="px-2 py-1 rounded bg-slate-700 hover:bg-slate-600 disabled:opacity-40 flex items-center gap-1"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Prev
          </button>
          <span className="px-2 text-slate-300 font-medium">Page {page}</span>
          <button
            onClick={() => setPage((p) => p + 1)}
            className="px-2 py-1 rounded bg-slate-700 hover:bg-slate-600 flex items-center gap-1"
          >
            Next <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setShowHighlights((s) => !s)}
            className={`px-2 py-1 rounded flex items-center gap-1 ${
              showHighlights ? 'bg-amber-500 text-slate-950 font-semibold' : 'bg-slate-700 text-slate-300'
            }`}
          >
            <Highlighter className="w-3.5 h-3.5" /> Highlight
          </button>
          <button
            onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.15).toFixed(2)))}
            className="p-1 rounded bg-slate-700 hover:bg-slate-600"
            title="Zoom out"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="w-10 text-center">{Math.round(zoom * 100)}%</span>
          <button
            onClick={() => setZoom((z) => Math.min(2.0, +(z + 0.15).toFixed(2)))}
            className="p-1 rounded bg-slate-700 hover:bg-slate-600"
            title="Zoom in"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <a
            href={api.pdfDirectUrl(citation.document_id, page)}
            target="_blank"
            rel="noreferrer"
            className="px-2 py-1 rounded bg-blue-600 hover:bg-blue-500 text-white flex items-center gap-1"
          >
            PDF <ExternalLink className="w-3 h-3" />
          </a>
        </div>
      </div>

      <div className="px-4 py-2 bg-amber-950/40 border-b border-amber-800/40 text-xs text-amber-100">
        <span className="font-semibold text-amber-300">Cited Passage ({citation.chunk_type.toUpperCase()}):</span>{' '}
        <span className="line-clamp-3">{citation.snippet}</span>
      </div>

      <div className="flex-1 overflow-auto p-4 flex justify-center items-start bg-slate-950">
        {loading && <div className="text-sm text-slate-400 py-12">Rendering page {page}...</div>}
        {error && (
          <div className="text-sm text-red-400 py-8 px-4 bg-red-950/40 rounded-lg border border-red-800">
            {error}
          </div>
        )}
        {!loading && !error && imgUrl && (
          <div
            className="relative shadow-2xl bg-white"
            style={{ width: `${Math.round(520 * zoom)}px` }}
          >
            <img src={imgUrl} alt={`${citation.doc_title} Page ${page}`} className="w-full h-auto block" />
            {showHighlights &&
              rects.map((r, idx) => {
                if (!r || r.length < 4) return null;
                const [x0, y0, x1, y1] = r;
                return (
                  <div
                    key={idx}
                    style={{
                      left: `${x0 * 100}%`,
                      top: `${y0 * 100}%`,
                      width: `${Math.max((x1 - x0) * 100, 2)}%`,
                      height: `${Math.max((y1 - y0) * 100, 1.5)}%`,
                    }}
                    className="absolute bg-amber-300/35 border-2 border-amber-500 rounded-sm pointer-events-none animate-pulse"
                  />
                );
              })}
          </div>
        )}
      </div>
    </div>
  );
};
