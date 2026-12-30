import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  AlertCircle,
  Clock,
  Inbox,
  CheckSquare,
  Flame,
  Crosshair,
  Route,
  Flag,
  Truck,
  Navigation as NavIcon,
  ClipboardCheck,
  ShieldAlert,
  Cpu,
  Sliders,
  Building2,
  Workflow,
  Users,
  GraduationCap,
  Stethoscope,
  Satellite,
  FlaskConical,
  ChevronDown,
  ChevronRight,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';

export const NAV_GROUPS = [
  {
    id: 'dashboard',
    label: 'Dashboard',
    items: [
      { id: 'overview', label: 'Command Overview', icon: LayoutDashboard },
      { id: 'emergencies', label: 'Active Emergencies', icon: AlertCircle },
      { id: 'activity', label: 'Recent Activity', icon: Clock },
    ],
  },
  {
    id: 'complaints_incidents',
    label: 'Complaints & Incidents',
    items: [
      { id: 'complaints', label: 'Incoming Complaints', icon: Inbox },
      { id: 'verification', label: 'Complaint Verification', icon: CheckSquare },
      { id: 'incidents', label: 'Incident Management', icon: Flame },
      { id: 'pipeline', label: 'Six-Agent Pipeline', icon: Workflow },
    ],
  },
  {
    id: 'map_evacuation',
    label: 'Map & Evacuation',
    items: [
      { id: 'map', label: 'Live Chennai Map', icon: Crosshair },
      { id: 'satellite', label: 'Satellite & Intelligence', icon: Satellite },
      { id: 'institutions', label: 'Schools & Colleges', icon: GraduationCap },
      { id: 'planner', label: 'Evacuation Planner', icon: Route },
      { id: 'assembly', label: 'Assembly Points', icon: Flag },
    ],
  },
  {
    id: 'response_mgmt',
    label: 'Response Management',
    items: [
      { id: 'troops', label: 'Troops & Units', icon: Users },
      { id: 'resources', label: 'Equipment & Stock', icon: Truck },
      { id: 'tracking', label: 'Officer Live Tracking', icon: NavIcon },
      { id: 'accountability', label: 'Student Accountability', icon: ClipboardCheck },
    ],
  },
  {
    id: 'ai_simulation',
    label: 'AI, Simulation & Debug',
    items: [
      { id: 'risk', label: 'Disaster Risk Analysis', icon: ShieldAlert },
      { id: 'agents', label: 'AI Agent Activity', icon: Cpu },
      { id: 'simlab', label: 'Disaster Simulation Lab', icon: FlaskConical },
      { id: 'simulation', label: 'Scenario Simulation', icon: Sliders },
      { id: 'config', label: 'School Configuration', icon: Building2 },
      { id: 'diagnostics', label: 'System Diagnostics', icon: Stethoscope },
    ],
  },
];

export default function Navigation({
  activeTab,
  setActiveTab,
  collapsed = false,
  onToggleCollapse,
  mobileOpen = false,
  onCloseMobile,
  activeHazardCount = 0,
  pendingComplaintCount = 0,
  ongoingResponseCount = 0,
}) {
  const [expandedGroups, setExpandedGroups] = useState({
    dashboard: true,
    complaints_incidents: true,
    map_evacuation: true,
    response_mgmt: true,
    ai_simulation: false,
  });

  // Ensure the group owning the active tab stays expanded
  useEffect(() => {
    const owner = NAV_GROUPS.find((g) => g.items.some((it) => it.id === activeTab));
    if (owner) {
      setExpandedGroups((prev) => (prev[owner.id] ? prev : { ...prev, [owner.id]: true }));
    }
  }, [activeTab]);

  const toggleGroup = (groupId) => {
    setExpandedGroups((prev) => ({ ...prev, [groupId]: !prev[groupId] }));
  };

  const handleSelect = (id) => {
    setActiveTab(id);
    if (onCloseMobile) onCloseMobile();
  };

  const getBadge = (itemId) => {
    if (itemId === 'complaints' && pendingComplaintCount > 0) {
      return (
        <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[#D97706]/15 text-[#B45309] border border-[#D97706]/30 tabular-nums">
          {pendingComplaintCount}
        </span>
      );
    }
    if ((itemId === 'incidents' || itemId === 'emergencies') && activeHazardCount > 0) {
      return (
        <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[#DC2626]/10 text-[#DC2626] border border-[#DC2626]/25 tabular-nums">
          {activeHazardCount}
        </span>
      );
    }
    if (itemId === 'tracking' && ongoingResponseCount > 0) {
      return (
        <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[#0F766E]/10 text-[#0F766E] border border-[#0F766E]/25 tabular-nums">
          {ongoingResponseCount}
        </span>
      );
    }
    return null;
  };

  const renderNavList = (isCompact) => (
    <div className="flex flex-col h-full">
      <div className="px-3.5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between gap-2">
        {!isCompact && (
          <div className="min-w-0">
            <div className="text-xs font-bold uppercase tracking-wider text-[#0F766E] truncate">
              Chennai DCC
            </div>
            <div className="text-[11px] text-[#64748B] truncate">
              Officer Command
            </div>
          </div>
        )}
        {onToggleCollapse && (
          <button
            type="button"
            onClick={onToggleCollapse}
            title={isCompact ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden lg:inline-flex p-1.5 rounded-lg text-[#64748B] hover:text-[#1E293B] hover:bg-[#F8FAFC] cursor-pointer transition-colors"
          >
            {isCompact ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
          </button>
        )}
        {onCloseMobile && (
          <button
            type="button"
            onClick={onCloseMobile}
            className="lg:hidden p-1.5 rounded-lg text-[#64748B] hover:text-[#1E293B] hover:bg-[#F8FAFC] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto py-3 px-2.5 space-y-3" aria-label="Officer Command Navigation">
        {NAV_GROUPS.map((group) => {
          const isOpen = isCompact ? true : Boolean(expandedGroups[group.id]);
          return (
            <div key={group.id} className="space-y-1">
              {!isCompact && (
                <button
                  type="button"
                  onClick={() => toggleGroup(group.id)}
                  className="w-full flex items-center justify-between px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#64748B] hover:text-[#1E293B] cursor-pointer"
                >
                  <span>{group.label}</span>
                  {isOpen ? (
                    <ChevronDown className="w-3.5 h-3.5" />
                  ) : (
                    <ChevronRight className="w-3.5 h-3.5" />
                  )}
                </button>
              )}

              {isOpen && (
                <div className="space-y-0.5">
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    const isActive = activeTab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleSelect(item.id)}
                        title={isCompact ? `${group.label}: ${item.label}` : undefined}
                        className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs font-medium transition-colors cursor-pointer border ${
                          isActive
                            ? 'bg-[#0F766E]/10 border-[#0F766E]/25 text-[#0F766E] font-semibold'
                            : 'border-transparent text-[#64748B] hover:text-[#1E293B] hover:bg-[#F8FAFC]'
                        } ${isCompact ? 'justify-center' : ''}`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#0F766E]' : 'text-[#64748B]'}`} />
                        {!isCompact && (
                          <span className="truncate flex-1 text-left">{item.label}</span>
                        )}
                        {!isCompact && getBadge(item.id)}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </nav>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden lg:flex flex-col shrink-0 bg-[#FFFFFF] border-r border-[#E2E8F0] transition-all duration-150 ${
          collapsed ? 'w-[64px]' : 'w-[244px]'
        }`}
      >
        {renderNavList(collapsed)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/40" onClick={onCloseMobile} aria-hidden="true" />
          <aside className="relative w-64 max-w-[80vw] bg-[#FFFFFF] border-r border-[#E2E8F0] z-10 flex flex-col">
            {renderNavList(false)}
          </aside>
        </div>
      )}
    </>
  );
}
