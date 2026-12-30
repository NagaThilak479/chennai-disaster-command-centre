import React from 'react';
import {
  ShieldCheck,
  PlusCircle,
  Wifi,
  WifiOff,
  Menu,
  Building2,
  MapPin,
  LogOut,
  Users,
} from 'lucide-react';
import { ActionButton } from './ui/CommandPrimitives';

export default function Header({
  onReportClick,
  onOpenMobileNav,
  onSwitchToCitizen,
  onSignOut,
  officer = null,
  backendOnline = false,
  wsStatus = 'disconnected',
  focusedLocationLabel = null,
  lastSyncedAt = null,
}) {
  const syncLabel = lastSyncedAt
    ? new Date(lastSyncedAt).toLocaleTimeString('en-US', { hour12: false })
    : 'Syncing';

  return (
    <header className="bg-[#FFFFFF] border-b border-[#E2E8F0] px-4 sm:px-6 py-2.5 sticky top-0 z-40">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          {onOpenMobileNav && (
            <button
              type="button"
              onClick={onOpenMobileNav}
              className="lg:hidden p-1.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] text-[#1E293B] cursor-pointer"
              aria-label="Open navigation menu"
            >
              <Menu className="w-4 h-4" />
            </button>
          )}

          <div className="flex items-center gap-2.5 pr-3 border-r border-[#E2E8F0]">
            <div className="p-1.5 rounded-lg bg-[#0F766E] text-white">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-[#1E293B] leading-tight">
                Chennai DCC Officer Portal
              </h1>
              <p className="text-[11px] text-[#64748B] leading-tight">
                {officer ? `${officer.name} (${officer.badge_number})` : 'Authorized Officer'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
              <MapPin className="w-3.5 h-3.5 text-[#0F766E] shrink-0" />
              <span className="text-[#1E293B] font-semibold max-w-[240px] truncate" title={focusedLocationLabel || 'Chennai Command (GCC)'}>
                {focusedLocationLabel || 'Chennai Command (GCC)'}
              </span>
            </div>

            <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
              <span
                className={`w-2 h-2 rounded-full ${
                  backendOnline ? 'bg-[#15803D]' : 'bg-[#DC2626]'
                }`}
              />
              <span className="font-semibold text-[#1E293B]">
                {backendOnline ? 'System Online' : 'Offline'}
              </span>
              <span className="text-[#CBD5E1]">•</span>
              <span
                className={`inline-flex items-center gap-1 font-medium ${
                  wsStatus === 'connected' ? 'text-[#15803D]' : 'text-[#D97706]'
                }`}
              >
                {wsStatus === 'connected' ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
                {wsStatus === 'connected' ? 'Live' : 'Reconnecting'}
              </span>
              <span className="hidden md:inline text-[#CBD5E1]">•</span>
              <span className="hidden md:inline text-[#64748B] tabular-nums">{syncLabel}</span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {onReportClick && (
            <ActionButton variant="danger" size="xs" onClick={onReportClick}>
              <PlusCircle className="w-3.5 h-3.5" />
              <span>Log Emergency</span>
            </ActionButton>
          )}

          {onSwitchToCitizen && (
            <ActionButton variant="secondary" size="xs" onClick={onSwitchToCitizen}>
              <Users className="w-3.5 h-3.5 text-[#0F766E]" />
              <span>Citizen Portal</span>
            </ActionButton>
          )}

          {onSignOut && (
            <ActionButton variant="secondary" size="xs" onClick={onSignOut} title="Sign Out">
              <LogOut className="w-3.5 h-3.5 text-[#64748B]" />
              <span className="hidden sm:inline">Sign Out</span>
            </ActionButton>
          )}
        </div>
      </div>
    </header>
  );
}
