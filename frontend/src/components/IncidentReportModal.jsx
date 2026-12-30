import React, { useState } from 'react';
import {
  X,
  AlertTriangle,
  MapPin,
  Users,
  FileText,
  Send,
  CheckCircle2,
  ShieldAlert,
  Loader2,
} from 'lucide-react';

const DISASTER_OPTIONS = [
  'Chemical Leak',
  'Fire',
  'Flood',
  'Building Collapse',
  'Earthquake',
  'Storm',
  'Medical Emergency',
];

export default function IncidentReportModal({ isOpen, onClose, onSubmit }) {
  const [formData, setFormData] = useState({
    disaster_type: 'Chemical Leak',
    location: '',
    people_affected: 10,
    latitude: '',
    longitude: '',
    description: '',
  });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [apiError, setApiError] = useState(null);
  const [result, setResult] = useState(null);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setApiError(null);
    setIsSubmitting(true);

    try {
      const payload = {
        disaster_type: formData.disaster_type,
        location: formData.location.trim(),
        people_affected: Math.max(0, parseInt(formData.people_affected, 10) || 0),
        description: formData.description.trim(),
      };
      if (formData.latitude !== '' && formData.longitude !== '') {
        const lat = parseFloat(formData.latitude);
        const lng = parseFloat(formData.longitude);
        if (Number.isFinite(lat) && Number.isFinite(lng)) {
          payload.latitude = lat;
          payload.longitude = lng;
        }
      }

      const response = await onSubmit(payload);
      if (!response) {
        throw new Error('Backend did not return a created incident response.');
      }
      setResult(response);
    } catch (err) {
      setApiError(err?.message || 'Failed to submit incident to backend.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const resetAndClose = () => {
    setResult(null);
    setApiError(null);
    setFormData({
      disaster_type: 'Chemical Leak',
      location: '',
      people_affected: 10,
      latitude: '',
      longitude: '',
      description: '',
    });
    onClose();
  };

  const createdIncident = result?.incident || result;
  const workflow = result?.workflow || null;
  const primaryTeam =
    createdIncident?.team_assignments?.find((t) => t.role === 'PRIMARY')?.team?.name ||
    createdIncident?.team_assignments?.[0]?.team?.name;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-[1px] p-4">
      <div className="bg-white border border-[#E2E8F0] rounded-xl w-full max-w-xl shadow-lg overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3.5 bg-[#F8FAFC] border-b border-[#E2E8F0]">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-red-50 border border-red-200 text-[#DC2626]">
              <AlertTriangle className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#1E293B]">
                Report Campus Hazard / Emergency
              </h2>
              <p className="text-[11px] text-[#64748B]">
                Saved to the command database and run through all six Chennai agents
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            className="p-1.5 rounded-lg text-[#64748B] hover:text-[#1E293B] hover:bg-[#E2E8F0]/60 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 max-h-[82vh] overflow-y-auto">
          {apiError && (
            <div className="mb-4 p-3 rounded-lg bg-red-50 border border-red-200 text-[#991B1B] text-xs flex items-start gap-2">
              <ShieldAlert className="w-4 h-4 text-[#DC2626] shrink-0 mt-0.5" />
              <div>
                <div className="font-semibold">Submission Failed</div>
                <div>{apiError}</div>
              </div>
            </div>
          )}

          {!result ? (
            <form onSubmit={handleSubmit} className="space-y-3.5 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[10px] font-semibold text-[#64748B] uppercase mb-1">
                    Hazard / Disaster Type *
                  </label>
                  <select
                    value={formData.disaster_type}
                    onChange={(e) => setFormData({ ...formData, disaster_type: e.target.value })}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                  >
                    {DISASTER_OPTIONS.map((opt) => (
                      <option key={opt} value={opt}>{opt}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[10px] font-semibold text-[#64748B] uppercase mb-1 flex items-center gap-1">
                    <Users className="w-3 h-3 text-[#0F766E]" />
                    Occupants Affected *
                  </label>
                  <input
                    type="number"
                    min="0"
                    required
                    value={formData.people_affected}
                    onChange={(e) => setFormData({ ...formData, people_affected: e.target.value })}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[10px] font-semibold text-[#64748B] uppercase mb-1 flex items-center gap-1">
                  <MapPin className="w-3 h-3 text-[#0F766E]" />
                  Building / Campus Zone *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Science & Chemistry Wing / Lab B-102"
                  value={formData.location}
                  onChange={(e) => setFormData({ ...formData, location: e.target.value })}
                  className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[10px] font-medium text-[#64748B] uppercase mb-1">
                    Latitude (Optional)
                  </label>
                  <input
                    type="number"
                    step="any"
                    placeholder="e.g. 13.0827"
                    value={formData.latitude}
                    onChange={(e) => setFormData({ ...formData, latitude: e.target.value })}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-medium text-[#64748B] uppercase mb-1">
                    Longitude (Optional)
                  </label>
                  <input
                    type="number"
                    step="any"
                    placeholder="e.g. 80.2707"
                    value={formData.longitude}
                    onChange={(e) => setFormData({ ...formData, longitude: e.target.value })}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B] focus:outline-none focus:border-[#0F766E]"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[10px] font-semibold text-[#64748B] uppercase mb-1 flex items-center gap-1">
                  <FileText className="w-3 h-3 text-[#0F766E]" />
                  Situation Description *
                </label>
                <textarea
                  required
                  rows={3}
                  placeholder="Describe hazards, blocked stairwells, trapped occupants, or smoke..."
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg px-3 py-2 text-[#1E293B] resize-none focus:outline-none focus:border-[#0F766E]"
                />
              </div>

              <div className="flex justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  onClick={resetAndClose}
                  className="px-3.5 py-2 rounded-lg bg-[#F8FAFC] hover:bg-[#E2E8F0]/60 text-[#1E293B] border border-[#E2E8F0] font-semibold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="px-4 py-2 rounded-lg bg-[#DC2626] hover:bg-red-700 disabled:opacity-60 text-white font-semibold flex items-center gap-2 cursor-pointer"
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Coordinating...
                    </>
                  ) : (
                    <>
                      <Send className="w-3.5 h-3.5" />
                      Submit & Coordinate
                    </>
                  )}
                </button>
              </div>
            </form>
          ) : (
            <div className="space-y-3.5 text-xs">
              <div className="p-3.5 rounded-lg bg-green-50 border border-green-200 flex items-center gap-3">
                <CheckCircle2 className="w-5 h-5 text-[#15803D] shrink-0" />
                <div>
                  <div className="font-semibold text-[#15803D]">
                    Incident #{createdIncident?.id} Recorded & Coordinated
                  </div>
                  <div className="text-[#1E293B]">
                    {createdIncident?.disaster_type} at {createdIncident?.location}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2.5">
                <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <div className="text-[10px] text-[#64748B] uppercase">Severity</div>
                  <div className="text-sm font-semibold text-[#1E293B] mt-0.5">
                    {createdIncident?.severity || 'PENDING'}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <div className="text-[10px] text-[#64748B] uppercase">Risk Score</div>
                  <div className="text-sm font-semibold text-[#0F766E] mt-0.5 tabular-nums">
                    {createdIncident?.risk_score ?? 0} / 100
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <div className="text-[10px] text-[#64748B] uppercase">Status</div>
                  <div className="text-sm font-semibold text-[#15803D] mt-0.5">
                    {createdIncident?.status || 'REPORTED'}
                  </div>
                </div>
              </div>

              {primaryTeam && (
                <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <div className="text-[10px] text-[#64748B] uppercase">Primary Assigned Unit</div>
                  <div className="text-[#1E293B] font-semibold mt-0.5">{primaryTeam}</div>
                </div>
              )}

              {createdIncident?.recommendations && (
                <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
                  <div className="text-[10px] font-semibold text-[#64748B] uppercase">
                    Agent Coordination Directive
                  </div>
                  <p className="text-[#1E293B] leading-relaxed">{createdIncident.recommendations}</p>
                </div>
              )}

              {workflow && (
                <div className="text-[11px] text-[#64748B]">
                  Executed agents: {Object.keys(workflow).join(' → ')}
                </div>
              )}

              <div className="flex justify-end pt-1">
                <button
                  type="button"
                  onClick={resetAndClose}
                  className="px-4 py-2 rounded-lg bg-[#0F766E] hover:bg-[#0D655E] text-white font-semibold cursor-pointer"
                >
                  View on Command Overview
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
