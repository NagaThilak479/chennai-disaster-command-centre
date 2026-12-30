import React, { useCallback } from 'react';
import LiveMap from '../components/LiveMap';

export default function MapView({
  selectedIncident,
  focusedComplaint = null,
  incidents = [],
  complaints = [],
  teams = [],
  sensors = [],
  school = null,
  positioningStatus = null,
  isBlocked = false,
  onSimulateBlockage,
  onPlanEvacuation,
  onCaptureBrowserGps,
  onSimulateCors,
}) {
  const selectedIncidentId = selectedIncident?.id;
  const handleToggleBlockage = useCallback(
    (blocked) => {
      if (selectedIncidentId && onSimulateBlockage) {
        onSimulateBlockage(selectedIncidentId, blocked);
      }
    },
    [selectedIncidentId, onSimulateBlockage]
  );

  return (
    <div className="space-y-4">
      <LiveMap
        incident={selectedIncident}
        focusedComplaint={focusedComplaint}
        incidents={incidents}
        complaints={complaints}
        teams={teams}
        sensors={sensors}
        school={school}
        positioningStatus={positioningStatus}
        isBlocked={isBlocked}
        heightClass="h-[640px]"
        onPlanEvacuation={onPlanEvacuation}
        onCaptureBrowserGps={onCaptureBrowserGps}
        onSimulateCors={onSimulateCors}
        onSimulateBlockage={selectedIncidentId && onSimulateBlockage ? handleToggleBlockage : undefined}
      />
    </div>
  );
}
