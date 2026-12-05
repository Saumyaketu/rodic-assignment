import React, { useEffect, useState } from 'react';
import { ShieldCheck, FileSearch, Lock, ArrowRight } from 'lucide-react';
import { api } from '../api';
import type { DemoUser, User } from '../types';

interface Props {
  onLogin: (user: User) => void;
}

export const LoginScreen: React.FC<Props> = ({ onLogin }) => {
  const [username, setUsername] = useState('eng_pkg1');
  const [password, setPassword] = useState('password123');
  const [demoUsers, setDemoUsers] = useState<DemoUser[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.getDemoUsers().then(setDemoUsers).catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const user = await api.login(username, password);
      onLogin(user);
    } catch (err: any) {
      setError(err.message || 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  const quickLogin = async (u: DemoUser) => {
    setError('');
    setLoading(true);
    try {
      const user = await api.login(u.username, u.password);
      onLogin(user);
    } catch (err: any) {
      setError(err.message || 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-950 to-slate-900 flex items-center justify-center p-4">
      <div className="max-w-4xl w-full grid md:grid-cols-2 bg-white rounded-2xl shadow-2xl overflow-hidden">
        <div className="bg-slate-900 text-white p-8 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 text-amber-400 font-semibold text-sm uppercase tracking-wider mb-3">
              <FileSearch className="w-4 h-4" /> NH-44 Highway Project
            </div>
            <h1 className="text-2xl font-bold leading-snug mb-4">
              Project Document Assistant
            </h1>
            <p className="text-slate-300 text-sm leading-relaxed">
              Grounded RAG assistant for contracts, technical specifications, quality manuals,
              amending circulars, and package-restricted meeting minutes.
            </p>
            <div className="mt-6 space-y-3 text-xs text-slate-300">
              <div className="flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>Retrieval-level package access control — restricted docs never reach the LLM.</span>
              </div>
              <div className="flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>Latest amended rule wins with clickable page-level PDF highlights.</span>
              </div>
              <div className="flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>Supports Clause lookup, Table precision, As-On Date, & Same-Rank conflicts.</span>
              </div>
            </div>
          </div>
          <div className="text-xs text-slate-400 pt-6 border-t border-slate-800">
            Rodic Case Study Assignment 3
          </div>
        </div>

        <div className="p-8">
          <h2 className="text-xl font-semibold text-slate-800 mb-1">Sign In</h2>
          <p className="text-sm text-slate-500 mb-5">Enter credentials or use a demo role below</p>

          {error && (
            <div className="mb-4 p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Username</label>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
                required
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 bg-blue-700 hover:bg-blue-800 text-white rounded-lg text-sm font-medium flex items-center justify-center gap-2 transition disabled:opacity-50"
            >
              <Lock className="w-4 h-4" /> {loading ? 'Signing in...' : 'Sign In'}
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-slate-200">
            <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2.5">
              1-Click Demo Role Switcher
            </div>
            <div className="grid grid-cols-1 gap-2">
              {demoUsers.map((du) => (
                <button
                  key={du.username}
                  type="button"
                  disabled={loading}
                  onClick={() => quickLogin(du)}
                  className="text-left px-3 py-2 rounded-lg border border-slate-200 hover:border-blue-400 hover:bg-blue-50/50 transition flex items-center justify-between group"
                >
                  <div>
                    <div className="text-sm font-medium text-slate-800">{du.full_name}</div>
                    <div className="text-xs text-slate-500">
                      @{du.username} · Role: <span className="font-medium">{du.role}</span> · Packages:{' '}
                      <span className="font-medium text-blue-700">{du.packages.join(', ')}</span>
                    </div>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-blue-600" />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
