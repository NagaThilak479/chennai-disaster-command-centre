import React from 'react';
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { ActionButton } from './CommandPrimitives';

export default function ConfirmDialog({
  isOpen,
  title = 'Confirm Action',
  message = '',
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'primary',
  busy = false,
  onConfirm,
  onCancel,
}) {
  if (!isOpen) return null;

  const isDanger = variant === 'danger';
  const isSafe = variant === 'safe';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-[1px] p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
    >
      <div className="bg-[#FFFFFF] border border-[#E2E8F0] rounded-xl w-full max-w-md shadow-lg overflow-hidden">
        <div className="px-5 py-4 border-b border-[#E2E8F0] bg-[#F8FAFC] flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div
              className={`p-1.5 rounded-lg border ${
                isDanger
                  ? 'bg-[#DC2626]/10 border-[#DC2626]/25 text-[#DC2626]'
                  : isSafe
                    ? 'bg-[#15803D]/10 border-[#15803D]/25 text-[#15803D]'
                    : 'bg-[#0F766E]/10 border-[#0F766E]/25 text-[#0F766E]'
              }`}
            >
              {isDanger ? (
                <AlertTriangle className="w-4 h-4" />
              ) : isSafe ? (
                <CheckCircle2 className="w-4 h-4" />
              ) : (
                <Info className="w-4 h-4" />
              )}
            </div>
            <h3 id="confirm-dialog-title" className="text-sm font-semibold text-[#1E293B]">
              {title}
            </h3>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="p-1 rounded-lg text-[#64748B] hover:text-[#1E293B] hover:bg-[#E2E8F0]/60 cursor-pointer disabled:opacity-50"
            aria-label="Close confirmation dialog"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 text-xs text-[#64748B] leading-relaxed">
          {message}
        </div>

        <div className="px-5 py-3.5 bg-[#F8FAFC] border-t border-[#E2E8F0] flex items-center justify-end gap-2.5">
          <ActionButton variant="secondary" size="sm" disabled={busy} onClick={onCancel}>
            {cancelLabel}
          </ActionButton>
          <ActionButton variant={variant} size="sm" disabled={busy} onClick={onConfirm}>
            {busy ? 'Processing...' : confirmLabel}
          </ActionButton>
        </div>
      </div>
    </div>
  );
}
