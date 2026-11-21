import React, { useEffect, useState, useCallback } from 'react';
import {
  ShieldCheck,
  ShieldAlert,
  Activity,
  Lock,
  RefreshCw,
  LogOut,
  Search,
  Send,
  AlertTriangle,
  CheckCircle2,
  SlidersHorizontal,
  Cpu,
} from 'lucide-react';
import { apiClient } from './api/client';

const DECISION_STYLES = {
  APPROVE: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  REVIEW: 'bg-amber-50 text-amber-700 border-amber-200',
  BLOCK: 'bg-rose-50 text-rose-700 border-rose-200',
};

function formatCurrency(amount) {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
  }).format(Number(amount || 0));
}

function formatTimestamp(ts) {
  if (!ts) return '—';
  const d = new Date(ts);
  return d.toLocaleTimeString('en-US', {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function AuthGate({ onAuthenticated }) {
  const [username, setUsername] = useState('service_client');
  const [password, setPassword] = useState('gateway_client_pass_2026');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await apiClient.login(username.trim(), password);
      onAuthenticated();
    } catch (err) {
      setError(err.message || 'Unable to authenticate with gateway');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] flex items-center justify-center px-4">
      <div className="w-full max-w-md bg-white border border-slate-200 rounded-xl p-8 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-9 h-9 rounded-lg bg-slate-900 text-white flex items-center justify-center">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight text-slate-900">
              VigilGuard Enterprise
            </h1>
            <p className="text-xs text-slate-500">
              Cognitive Fraud Defense & Telemetry Desk
            </p>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-5">
          <p className="text-xs font-medium text-slate-600 mb-4">
            Authenticate via OAuth2 to acquire a scoped JWT Bearer session for gateway telemetry access.
          </p>

          {error && (
            <div className="mb-4 px-3 py-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Operator / Service Principal
              </label>
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:border-slate-900 transition-colors"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Access Credential
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:border-slate-900 transition-colors"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full mt-2 py-2.5 px-4 bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-sm font-medium rounded-lg flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              <Lock className="w-4 h-4" />
              {loading ? 'Issuing Bearer Token...' : 'Initialize Analyst Session'}
            </button>
          </form>
        </div>

        <div className="mt-6 pt-4 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-400 font-mono-tabular">
          <span>GATEWAY: :8001</span>
          <span>TLS / HS256 BEARER</span>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(apiClient.isAuthenticated());
  const [overview, setOverview] = useState({ kpis: {}, models: [], audits: [] });
  const [transactions, setTransactions] = useState([]);
  const [selectedTx, setSelectedTx] = useState(null);
  const [decisionFilter, setDecisionFilter] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [gatewayOnline, setGatewayOnline] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [loading, setLoading] = useState(false);
  const [injecting, setInjecting] = useState(false);
  const [overrideReason, setOverrideReason] = useState('Confirmed legitimate activity after review');
  const [overriding, setOverriding] = useState(false);
  const [overrideNotice, setOverrideNotice] = useState('');
  const [bannerError, setBannerError] = useState('');

  const fetchDeckData = useCallback(async () => {
    if (!apiClient.isAuthenticated()) {
      setAuthenticated(false);
      return;
    }
    setLoading(true);
    setBannerError('');
    try {
      const [ovRes, txRes] = await Promise.all([
        apiClient.getOverview(),
        apiClient.getTransactions({ limit: 50, decision: decisionFilter }),
      ]);
      setGatewayOnline(true);
      setOverview({
        kpis: ovRes.kpis || {},
        models: ovRes.models || [],
        audits: ovRes.audits || [],
      });
      const txList = txRes.transactions || [];
      setTransactions(txList);
      setSelectedTx((prev) => {
        if (!txList.length) return null;
        if (prev) {
          const updated = txList.find((t) => t.transaction_id === prev.transaction_id);
          return updated || txList[0];
        }
        return txList[0];
      });
    } catch (err) {
      if (err.message === 'SESSION_EXPIRED' || err.message === 'NO_ACTIVE_SESSION') {
        setAuthenticated(false);
      } else {
        setGatewayOnline(false);
        setBannerError(err.message);
      }
    } finally {
      setLoading(false);
    }
  }, [decisionFilter]);

  useEffect(() => {
    if (authenticated) {
      fetchDeckData();
    }
  }, [authenticated, fetchDeckData]);

  useEffect(() => {
    if (!authenticated || !autoRefresh) return;
    const interval = setInterval(fetchDeckData, 5000);
    return () => clearInterval(interval);
  }, [authenticated, autoRefresh, fetchDeckData]);

  const handleInjectSample = async () => {
    setInjecting(true);
    setBannerError('');
    setOverrideNotice('');
    try {
      const isHighRisk = Math.random() > 0.55;
      const samplePayload = {
        transaction_id: `txn_deck_${Math.random().toString(16).slice(2, 10)}`,
        user_id: `usr_deck_${Math.floor(Math.random() * 15) + 1}`,
        amount: isHighRisk
          ? Number((8400 + Math.random() * 3200).toFixed(2))
          : Number((45 + Math.random() * 420).toFixed(2)),
        currency: 'USD',
        merchant_id: isHighRisk ? 'merch_lux_exchange' : 'merch_cloud_retail',
        merchant_category: isHighRisk ? 'digital_goods' : 'electronics',
        timestamp: new Date().toISOString(),
        ip_address: `192.168.10.${Math.floor(Math.random() * 200) + 10}`,
        user_agent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) VigilGuardDeck/2.9',
        device_fingerprint: `fp_deck_${Math.floor(Math.random() * 50) + 1}`,
        geolocation: { lat: 28.6139, lon: 77.209, country: isHighRisk ? 'SG' : 'IN' },
      };
      await apiClient.simulateLiveTransaction(samplePayload);
      setTimeout(fetchDeckData, 650);
    } catch (err) {
      setBannerError(err.message);
    } finally {
      setInjecting(false);
    }
  };

  const handleOverrideDecision = async (newDecision, analystLabel) => {
    if (!selectedTx) return;
    setOverriding(true);
    setBannerError('');
    setOverrideNotice('');
    try {
      const res = await apiClient.submitOverride({
        transaction_id: selectedTx.transaction_id,
        new_decision: newDecision,
        analyst_label: analystLabel,
        reason: overrideReason.trim() || 'Investigator manual override',
      });
      setOverrideNotice(
        `Overrode ${res.transaction_id}: ${res.previous_decision} → ${res.new_decision} (label=${res.analyst_label})`
      );
      await fetchDeckData();
    } catch (err) {
      setBannerError(err.message);
    } finally {
      setOverriding(false);
    }
  };

  const handleLogout = () => {
    apiClient.clearSession();
    setAuthenticated(false);
    setSelectedTx(null);
  };

  if (!authenticated) {
    return <AuthGate onAuthenticated={() => setAuthenticated(true)} />;
  }

  const activeModel = overview.models.find((m) => m.is_active) || overview.models[0];
  const psiScore = activeModel?.psi_score != null ? Number(activeModel.psi_score) : 0.024;
  const psiHealthy = psiScore <= 0.25;

  const filteredTransactions = transactions.filter((tx) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      tx.transaction_id?.toLowerCase().includes(q) ||
      tx.user_id?.toLowerCase().includes(q) ||
      tx.merchant_id?.toLowerCase().includes(q) ||
      tx.ip_address?.toLowerCase().includes(q)
    );
  });

  const renderShapEntries = (shapRaw) => {
    if (!shapRaw) {
      return (
        <p className="text-xs text-slate-400 py-4">
          SHAP attribution vector pending or deterministic rule triggered prior to tree inference.
        </p>
      );
    }
    const parsed = typeof shapRaw === 'string' ? JSON.parse(shapRaw) : shapRaw;
    const contributions = parsed.top_features || parsed.feature_contributions || parsed;
    const entries = Array.isArray(contributions)
      ? contributions.map((item) => [
          item.feature || item.name,
          Number(item.shap_value ?? item.impact ?? 0),
        ])
      : Object.entries(contributions).filter(([, v]) => typeof v === 'number');

    if (!entries.length) {
      return (
        <pre className="text-[11px] font-mono-tabular bg-slate-50 border border-slate-200 rounded-lg p-3 overflow-x-auto text-slate-700">
          {JSON.stringify(parsed, null, 2)}
        </pre>
      );
    }

    const maxAbs = Math.max(...entries.map(([, v]) => Math.abs(v)), 0.01);

    return (
      <div className="space-y-2.5">
        {entries.slice(0, 6).map(([feat, val]) => {
          const widthPct = Math.min(100, Math.round((Math.abs(val) / maxAbs) * 100));
          const isRiskDriver = val >= 0;
          return (
            <div key={feat} className="space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="font-mono-tabular text-slate-700">{feat}</span>
                <span
                  className={`font-mono-tabular font-medium ${
                    isRiskDriver ? 'text-rose-600' : 'text-emerald-600'
                  }`}
                >
                  {isRiskDriver ? `+${val.toFixed(4)}` : val.toFixed(4)}
                </span>
              </div>
              <div className="h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full ${isRiskDriver ? 'bg-rose-500' : 'bg-emerald-500'}`}
                  style={{ width: `${widthPct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900 flex flex-col">
      <header className="bg-white border-b border-slate-200 sticky top-0 z-20">
        <div className="max-w-[1440px] mx-auto px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-slate-900 text-white flex items-center justify-center">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div className="flex items-baseline gap-2.5">
              <span className="text-sm font-semibold tracking-tight text-slate-900">
                VigilGuard Enterprise
              </span>
              <span className="text-xs text-slate-400 hidden sm:inline">
                Risk Operations Deck
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden md:flex items-center gap-2 px-2.5 py-1 rounded-md bg-slate-50 border border-slate-200 text-xs">
              <span
                className={`w-2 h-2 rounded-full ${
                  gatewayOnline ? 'bg-emerald-500' : 'bg-rose-500'
                }`}
              />
              <span className="text-slate-600 font-medium">
                {gatewayOnline ? 'Gateway :8001' : 'Gateway Unreachable'}
              </span>
            </div>

            <div
              className={`hidden lg:flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-xs font-mono-tabular ${
                psiHealthy
                  ? 'bg-emerald-50/70 border-emerald-200 text-emerald-700'
                  : 'bg-amber-50 border-amber-200 text-amber-800'
              }`}
            >
              <Cpu className="w-3.5 h-3.5" />
              <span>PSI {psiScore.toFixed(4)}</span>
            </div>

            <button
              onClick={() => setAutoRefresh((v) => !v)}
              className={`px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer ${
                autoRefresh
                  ? 'bg-slate-900 text-white border-slate-900'
                  : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
              }`}
              title="Toggle 5s live telemetry polling"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">{autoRefresh ? 'Live 5s' : 'Paused'}</span>
            </button>

            <button
              onClick={handleInjectSample}
              disabled={injecting}
              className="px-3 py-1.5 rounded-lg bg-white hover:bg-slate-50 border border-slate-300 text-xs font-medium text-slate-800 flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{injecting ? 'Sending...' : 'Send Probe Tx'}</span>
            </button>

            <div className="h-4 w-px bg-slate-200" />
            <span className="text-xs font-mono-tabular text-slate-500 hidden sm:inline">
              {apiClient.getUsername()}
            </span>
            <button
              onClick={handleLogout}
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors cursor-pointer"
              title="Revoke local JWT session"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-[1440px] w-full mx-auto px-6 py-6 space-y-6 flex-1">
        {bannerError && (
          <div className="px-4 py-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{bannerError}</span>
            </div>
            <button
              onClick={fetchDeckData}
              className="underline font-medium hover:text-rose-900 cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="flex items-center justify-between text-xs text-slate-500 mb-2">
              <span>Evaluated Stream</span>
              <Activity className="w-4 h-4 text-slate-400" />
            </div>
            <div className="text-2xl font-semibold tracking-tight font-mono-tabular text-slate-900">
              {Number(overview.kpis.total_transactions || 0).toLocaleString()}
            </div>
            <div className="mt-1.5 text-xs text-slate-500">
              <span className="text-emerald-600 font-medium font-mono-tabular">
                {overview.kpis.approved_count || 0}
              </span>{' '}
              approved ·{' '}
              <span className="text-amber-600 font-medium font-mono-tabular">
                {overview.kpis.review_count || 0}
              </span>{' '}
              in review
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="flex items-center justify-between text-xs text-slate-500 mb-2">
              <span>Blocked Fraud Volume</span>
              <ShieldAlert className="w-4 h-4 text-rose-500" />
            </div>
            <div className="text-2xl font-semibold tracking-tight font-mono-tabular text-slate-900">
              {formatCurrency(overview.kpis.prevented_fraud_volume)}
            </div>
            <div className="mt-1.5 text-xs text-slate-500">
              <span className="text-rose-600 font-medium font-mono-tabular">
                {overview.kpis.blocked_count || 0}
              </span>{' '}
              high-risk events intercepted
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="flex items-center justify-between text-xs text-slate-500 mb-2">
              <span>Cost Matrix Ratio</span>
              <SlidersHorizontal className="w-4 h-4 text-slate-400" />
            </div>
            <div className="text-2xl font-semibold tracking-tight font-mono-tabular text-slate-900">
              33.33×
            </div>
            <div className="mt-1.5 text-xs text-slate-500 font-mono-tabular">
              FN $5,000 vs FP $150 penalty
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="flex items-center justify-between text-xs text-slate-500 mb-2">
              <span>Champion Model & Drift</span>
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            </div>
            <div className="text-2xl font-semibold tracking-tight font-mono-tabular text-slate-900">
              {activeModel?.version || 'xgb-v2.3'}
            </div>
            <div className="mt-1.5 text-xs text-slate-500 font-mono-tabular">
              AUC {Number(activeModel?.auc_roc || 0.989).toFixed(3)} · PSI {psiScore.toFixed(4)}
            </div>
          </div>
        </section>

        <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-8 bg-white border border-slate-200 rounded-xl overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Live Telemetry Decision Ledger
                </h2>
                <p className="text-xs text-slate-500">
                  Real-time Redpanda → XGBoost + deterministic rule evaluations
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    placeholder="Filter ID, user, IP..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-900 placeholder:text-slate-400 focus:outline-none focus:bg-white focus:border-slate-400 w-44"
                  />
                </div>

                <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
                  {['ALL', 'BLOCK', 'REVIEW', 'APPROVE'].map((tab) => (
                    <button
                      key={tab}
                      onClick={() => setDecisionFilter(tab)}
                      className={`px-2.5 py-1 rounded-md font-medium transition-colors cursor-pointer ${
                        decisionFilter === tab
                          ? 'bg-white text-slate-900 shadow-2xs'
                          : 'text-slate-500 hover:text-slate-800'
                      }`}
                    >
                      {tab}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50/70 text-[11px] font-medium uppercase tracking-wider text-slate-500">
                    <th className="py-2.5 px-4">Transaction</th>
                    <th className="py-2.5 px-4">Entity / IP</th>
                    <th className="py-2.5 px-4 text-right">Amount</th>
                    <th className="py-2.5 px-4 text-right">Risk Score</th>
                    <th className="py-2.5 px-4">Verdict</th>
                    <th className="py-2.5 px-4 text-right">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {filteredTransactions.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-10 text-center text-slate-400">
                        No transactions match the current filter. Click{' '}
                        <span className="font-medium text-slate-600">Send Probe Tx</span> to
                        stream a live event.
                      </td>
                    </tr>
                  ) : (
                    filteredTransactions.map((tx) => {
                      const isSelected = selectedTx?.transaction_id === tx.transaction_id;
                      const badgeStyle =
                        DECISION_STYLES[tx.decision] ||
                        'bg-slate-100 text-slate-700 border-slate-200';
                      return (
                        <tr
                          key={tx.transaction_id}
                          onClick={() => setSelectedTx(tx)}
                          className={`transition-colors cursor-pointer ${
                            isSelected ? 'bg-slate-100/80' : 'hover:bg-slate-50'
                          }`}
                        >
                          <td className="py-3 px-4 font-mono-tabular font-medium text-slate-900">
                            {tx.transaction_id}
                            <div className="text-[11px] text-slate-400 font-sans">
                              {tx.merchant_category || tx.merchant_id || 'general'}
                            </div>
                          </td>
                          <td className="py-3 px-4">
                            <div className="font-mono-tabular text-slate-700">{tx.user_id}</div>
                            <div className="font-mono-tabular text-[11px] text-slate-400">
                              {tx.ip_address || '0.0.0.0'}
                            </div>
                          </td>
                          <td className="py-3 px-4 text-right font-mono-tabular font-medium text-slate-900">
                            {formatCurrency(tx.amount)}
                          </td>
                          <td className="py-3 px-4 text-right font-mono-tabular text-slate-700">
                            {tx.risk_score != null ? Number(tx.risk_score).toFixed(4) : '—'}
                          </td>
                          <td className="py-3 px-4">
                            <span
                              className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-medium ${badgeStyle}`}
                            >
                              {tx.decision || 'PENDING'}
                            </span>
                          </td>
                          <td className="py-3 px-4 text-right font-mono-tabular text-slate-400">
                            {formatTimestamp(tx.timestamp || tx.created_at)}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="lg:col-span-4 space-y-4">
            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    SHAP Risk Attribution
                  </h3>
                  <p className="text-xs text-slate-500">
                    Local feature impact weights for selected event
                  </p>
                </div>
                {selectedTx && (
                  <span
                    className={`px-2 py-0.5 rounded-md border text-[11px] font-medium ${
                      DECISION_STYLES[selectedTx.decision] ||
                      'bg-slate-100 text-slate-700 border-slate-200'
                    }`}
                  >
                    {selectedTx.decision}
                  </span>
                )}
              </div>

              {!selectedTx ? (
                <p className="text-xs text-slate-400 py-8 text-center">
                  Select a transaction row to inspect SHAP feature weights and device telemetry.
                </p>
              ) : (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-2.5 p-3 rounded-lg bg-slate-50 border border-slate-200/80 text-xs">
                    <div>
                      <span className="text-slate-400 block text-[11px]">Transaction ID</span>
                      <span className="font-mono-tabular font-medium text-slate-800">
                        {selectedTx.transaction_id}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[11px]">Probability</span>
                      <span className="font-mono-tabular font-medium text-slate-800">
                        {selectedTx.risk_score != null
                          ? `${(Number(selectedTx.risk_score) * 100).toFixed(2)}%`
                          : '—'}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[11px]">Device Fingerprint</span>
                      <span className="font-mono-tabular text-slate-700 truncate block">
                        {selectedTx.device_fingerprint || '—'}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[11px]">Client IP</span>
                      <span className="font-mono-tabular text-slate-700">
                        {selectedTx.ip_address || '—'}
                      </span>
                    </div>
                  </div>

                  <div>
                    <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400 mb-2">
                      Feature Impact Breakdown
                    </div>
                    {renderShapEntries(selectedTx.shap_values)}
                  </div>

                  <div className="pt-4 border-t border-slate-100 space-y-3">
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <span className="font-medium text-slate-700">Investigator Decision Override</span>
                      <span className="font-mono-tabular text-slate-400">Feeds Retraining Log</span>
                    </div>

                    <input
                      type="text"
                      value={overrideReason}
                      onChange={(e) => setOverrideReason(e.target.value)}
                      placeholder="Override audit note / investigation reason..."
                      className="w-full px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-800 focus:outline-none focus:bg-white focus:border-slate-400"
                    />

                    <div className="grid grid-cols-3 gap-2">
                      <button
                        type="button"
                        disabled={overriding}
                        onClick={() => handleOverrideDecision('APPROVE', 0)}
                        className="py-1.5 px-2 rounded-lg border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 text-xs font-medium disabled:opacity-50 cursor-pointer"
                      >
                        Approve (0)
                      </button>
                      <button
                        type="button"
                        disabled={overriding}
                        onClick={() => handleOverrideDecision('REVIEW', 1)}
                        className="py-1.5 px-2 rounded-lg border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800 text-xs font-medium disabled:opacity-50 cursor-pointer"
                      >
                        Review (1)
                      </button>
                      <button
                        type="button"
                        disabled={overriding}
                        onClick={() => handleOverrideDecision('BLOCK', 1)}
                        className="py-1.5 px-2 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-medium disabled:opacity-50 cursor-pointer"
                      >
                        Block (1)
                      </button>
                    </div>

                    {overrideNotice && (
                      <div className="px-2.5 py-2 rounded-lg bg-slate-900 text-white text-[11px] font-mono-tabular">
                        {overrideNotice}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-1">
                System & Security Audit Log
              </h3>
              <p className="text-xs text-slate-500 mb-3">
                Recent drift scans, quarantine blocks & registry events
              </p>

              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {overview.audits.length === 0 ? (
                  <p className="text-xs text-slate-400 py-4">No audit events recorded yet.</p>
                ) : (
                  overview.audits.slice(0, 8).map((item, idx) => (
                    <div
                      key={item.log_id || idx}
                      className="p-2.5 rounded-lg bg-slate-50 border border-slate-200/70 flex items-center justify-between gap-2 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="font-mono-tabular font-medium text-slate-800 truncate">
                          {item.event_type}
                        </div>
                        <div className="font-mono-tabular text-[11px] text-slate-400 truncate">
                          {item.transaction_id}
                        </div>
                      </div>
                      <span className="font-mono-tabular text-[11px] text-slate-400 shrink-0">
                        {formatTimestamp(item.created_at)}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}