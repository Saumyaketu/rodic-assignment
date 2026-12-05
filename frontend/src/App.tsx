import React, { useEffect, useState } from 'react';
import { BarChart3, FileText, LogOut, MessageSquare, Shield } from 'lucide-react';
import { api, getToken, setToken } from './api';
import { AdminDashboard } from './components/AdminDashboard';
import { ChatPanel } from './components/ChatPanel';
import { DocumentsPanel } from './components/DocumentsPanel';
import { LoginScreen } from './components/LoginScreen';
import { PdfCitationViewer } from './components/PdfCitationViewer';
import type { Citation, User } from './types';

type Tab = 'chat' | 'documents' | 'admin';

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [tab, setTab] = useState<Tab>('chat');
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setCheckingAuth(false);
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setCheckingAuth(false));
  }, []);

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-500 text-sm">
        Initializing Project Document Assistant...
      </div>
    );
  }

  if (!user) {
    return <LoginScreen onLogin={setUser} />;
  }

  const handleLogout = () => {
    setToken(null);
    setUser(null);
    setActiveCitation(null);
    setTab('chat');
  };

  return (
    <div className="h-screen flex flex-col bg-slate-50 overflow-hidden">
      {/* Top Navbar */}
      <header className="h-14 bg-slate-900 text-white px-4 flex items-center justify-between border-b border-slate-800 shrink-0">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2 font-bold text-sm tracking-wide">
            <Shield className="w-4 h-4 text-amber-400" />
            <span>NH-44 Document Assistant</span>
          </div>
          <nav className="flex items-center gap-1 text-xs">
            <button
              onClick={() => setTab('chat')}
              className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 transition ${
                tab === 'chat' ? 'bg-blue-600 text-white font-medium' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5" /> Chat Assistant
            </button>
            <button
              onClick={() => setTab('documents')}
              className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 transition ${
                tab === 'documents' ? 'bg-blue-600 text-white font-medium' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <FileText className="w-3.5 h-3.5" /> Documents
            </button>
            {user.role === 'admin' && (
              <button
                onClick={() => setTab('admin')}
                className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 transition ${
                  tab === 'admin' ? 'bg-blue-600 text-white font-medium' : 'text-slate-300 hover:bg-slate-800'
                }`}
              >
                <BarChart3 className="w-3.5 h-3.5" /> Admin Metrics & Feedback
              </button>
            )}
          </nav>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <div className="hidden sm:block text-right">
            <div className="font-medium text-slate-100">{user.full_name}</div>
            <div className="text-[11px] text-amber-400">
              {user.role} · {user.packages.join(', ')}
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 flex items-center gap-1"
          >
            <LogOut className="w-3.5 h-3.5" /> Switch User
          </button>
        </div>
      </header>

      {/* Main Content + Split PDF Viewer */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        <div className="flex-1 min-w-0 overflow-y-auto h-full">
          {tab === 'chat' && <ChatPanel user={user} onSelectCitation={setActiveCitation} />}
          {tab === 'documents' && (
            <DocumentsPanel user={user} onPreviewCitation={setActiveCitation} />
          )}
          {tab === 'admin' && user.role === 'admin' && <AdminDashboard />}
        </div>

        {activeCitation && (
          <div className="w-full md:w-[460px] lg:w-[540px] shrink-0 h-full">
            <PdfCitationViewer citation={activeCitation} onClose={() => setActiveCitation(null)} />
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
