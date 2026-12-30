import React, { useState } from 'react';
import { Shield, Lock, ArrowLeft, Loader2, AlertTriangle } from 'lucide-react';
import { api } from '../services/api';
import { ActionButton } from './ui/CommandPrimitives';

export default function OfficerLoginGate({ onAuthenticated, onBackToCitizen }) {
  const [badgeNumber, setBadgeNumber] = useState('GCC-EOC-101');
  const [pin, setPin] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.officerLogin(badgeNumber.trim(), pin);
      if (res?.operator) {
        onAuthenticated(res.operator);
      }
    } catch (err) {
      setError(err?.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#1E293B] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#FFFFFF] border border-[#E2E8F0] rounded-2xl overflow-hidden shadow-xs">
        <div className="px-6 py-4 bg-[#F8FAFC] border-b border-[#E2E8F0] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-[#0F766E] text-white">
              <Shield className="w-4 h-4" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-[#1E293B]">Officer Command Center</h1>
              <p className="text-[11px] text-[#64748B]">Chennai Disaster Command Centre — authorised officers</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onBackToCitizen}
            className="inline-flex items-center gap-1 text-xs font-semibold text-[#64748B] hover:text-[#1E293B] cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Citizen Portal
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4 text-xs">
          {error && (
            <div className="p-3 rounded-lg bg-[#DC2626]/10 border border-[#DC2626]/30 text-[#DC2626] flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#64748B] mb-1">
              Officer Badge ID
            </label>
            <input
              type="text"
              required
              value={badgeNumber}
              onChange={(e) => setBadgeNumber(e.target.value)}
              placeholder="e.g. GCC-EOC-101"
              className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3.5 py-2.5 text-sm text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#64748B] mb-1">
              Command PIN / Password
            </label>
            <input
              type="password"
              required
              value={pin}
              onChange={(e) => setPin(e.target.value)}
              placeholder="Enter officer PIN"
              className="w-full bg-[#FFFFFF] border border-[#E2E8F0] rounded-lg px-3.5 py-2.5 text-sm text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
            />
          </div>

          <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-[11px] text-[#64748B] space-y-0.5">
            <div className="font-semibold text-[#1E293B]">Authorized Demo Officer Account</div>
            <div>
              Badge: <code className="text-[#0F766E] font-semibold">GCC-EOC-101</code> • PIN:{' '}
              <code className="text-[#0F766E] font-semibold">Officer@2026</code>
            </div>
          </div>

          <ActionButton
            type="submit"
            variant="primary"
            size="md"
            disabled={loading}
            className="w-full py-2.5"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}
            <span>{loading ? 'Verifying Credentials...' : 'Sign In to Command Center'}</span>
          </ActionButton>
        </form>
      </div>
    </div>
  );
}
