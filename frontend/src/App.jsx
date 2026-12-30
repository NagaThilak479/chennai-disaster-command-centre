import React, { useEffect, useState } from 'react';
import { api, getOfficerToken, setOfficerToken } from './services/api';
import CitizenPortal from './citizen/CitizenPortal';
import OfficerLoginGate from './components/OfficerLoginGate';
import OfficerCommandCenter from './officer/OfficerCommandCenter';

function detectInitialPortal() {
  const path = window.location.pathname.toLowerCase();
  if (path.startsWith('/officer') || path.startsWith('/command')) {
    return 'officer';
  }
  return 'citizen';
}

export default function App() {
  const [portal, setPortal] = useState(detectInitialPortal);
  const [officer, setOfficer] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(() => Boolean(getOfficerToken()));

  useEffect(() => {
    const onPopState = () => setPortal(detectInitialPortal());
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    if (!getOfficerToken()) {
      setCheckingAuth(false);
      return;
    }
    let active = true;
    api
      .getCurrentOfficer()
      .then((op) => {
        if (active) setOfficer(op);
      })
      .catch(() => {
        setOfficerToken('');
        if (active) setOfficer(null);
      })
      .finally(() => {
        if (active) setCheckingAuth(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const switchPortal = (target) => {
    setPortal(target);
    const nextPath = target === 'officer' ? '/officer' : '/';
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, '', nextPath);
    }
  };

  if (portal === 'citizen') {
    return <CitizenPortal onSwitchToOfficer={() => switchPortal('officer')} />;
  }

  if (checkingAuth) {
    return (
      <div className="min-h-screen bg-[#F8FAFC] text-[#64748B] flex items-center justify-center text-xs font-medium">
        Verifying Officer Session...
      </div>
    );
  }

  if (!officer) {
    return (
      <OfficerLoginGate
        onAuthenticated={(op) => setOfficer(op)}
        onBackToCitizen={() => switchPortal('citizen')}
      />
    );
  }

  return (
    <OfficerCommandCenter
      officer={officer}
      onSignOut={() => {
        setOfficerToken('');
        setOfficer(null);
      }}
      onSwitchToCitizen={() => switchPortal('citizen')}
    />
  );
}
