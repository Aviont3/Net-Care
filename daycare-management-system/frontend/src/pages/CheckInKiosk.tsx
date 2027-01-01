import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { childrenService } from '@/services/childrenService';
import { attendanceService } from '@/services/attendanceService';
import { errorText } from '@/utils/errors';
import { authService } from '@/services/authService';
import { kioskLock } from '@/services/kioskLock';
import { useAuth } from '@/context/AuthContext';
import { PickupDialog } from '@/components/checkin/PickupDialog';
import { QRCheckIn } from '@/components/checkin/QRCheckIn';
import { CheckInInitials, initialsPayload, useCheckinInitialsRequired } from '@/components/checkin/CheckInInitials';

interface Child {
  id: string;
  first_name: string;
  last_name: string;
  photo_url?: string;
  is_checked_in: boolean;
  picked_up: boolean;
  attendance_id?: string; // Store attendance ID for check-out
}

export const CheckInKiosk: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [children, setChildren] = useState<Child[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [showExitModal, setShowExitModal] = useState(false);
  const [passcode, setPasscode] = useState('');
  const [passcodeError, setPasscodeError] = useState('');
  const [unlocking, setUnlocking] = useState(false);
  const [selectedChild, setSelectedChild] = useState<Child | null>(null);
  const [showConfirmModal, setShowConfirmModal] = useState(false);

  const [showScanner, setShowScanner] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [saving, setSaving] = useState(false);
  // Open while someone is picking up; without a child, they start from their pickup code.
  const [pickup, setPickup] = useState<{ child?: Child } | null>(null);
  const needCheckinInitials = useCheckinInitialsRequired();
  const [askCheckinInitials, setAskCheckinInitials] = useState(false);

  // Fetch children and today's attendance
  const fetchData = async () => {
      try {
        // Fetch both children and today's attendance in parallel
        const [childrenResponse, attendanceRecords] = await Promise.all([
          childrenService.getAllActive(),
          attendanceService.getTodayAttendance()
        ]);

        // Create a map of child_id to attendance record
        const attendanceMap = new Map(
          attendanceRecords.map(record => [record.child_id, record])
        );

        // Map children with check-in status
        const childrenWithCheckInStatus = childrenResponse.map(child => {
          const attendance = attendanceMap.get(child.id);
          return {
            id: child.id,
            first_name: child.first_name,
            last_name: child.last_name,
            photo_url: child.photo_url,
            is_checked_in: attendance ? !attendance.check_out_time : false,
            picked_up: !!attendance?.check_out_time,
            attendance_id: attendance?.id,
          };
        });

        setChildren(childrenWithCheckInStatus);
        setLoadError('');
      } catch (error) {
        setLoadError(errorText(error, 'Could not load the children.'));
      } finally {
        setLoading(false);
      }
  };

  useEffect(() => {
    fetchData();
  }, []);

  // From here on, the staff pages need the signed-in person's password.
  // Set at once, before the profile loads, so there is no gap to slip through.
  useEffect(() => {
    if (authService.isAuthenticated()) kioskLock.on();
  }, []);

  const filteredChildren = children.filter(child =>
    `${child.first_name} ${child.last_name}`.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleChildClick = (child: Child) => {
    if (child.picked_up) return;
    setSaveError('');
    if (child.is_checked_in) {
      setPickup({ child });
      return;
    }
    setSelectedChild(child);
    setShowConfirmModal(true);
  };

  const handleCheckIn = async (initials?: import('@/components/pickup/InitialsPad').InitialsValue) => {
    if (!selectedChild || saving) return;
    if (needCheckinInitials && !initials) { setAskCheckinInitials(true); return; }

    setSaving(true);
    setSaveError('');
    try {
      const currentTime = new Date().toTimeString().split(' ')[0]; // HH:MM:SS format

      // Leaving goes through PickupDialog; this is arrival only.
      const response = await attendanceService.checkIn({
        child_id: selectedChild.id,
        check_in_time: currentTime,
        check_in_by_name: 'Kiosk User', // In production, get actual name
        ...(initials ? initialsPayload(initials) : {}),
      });
      setAskCheckinInitials(false);

      // Update local state with new attendance ID
      setChildren(prev =>
        prev.map(child =>
          child.id === selectedChild.id
            ? { ...child, is_checked_in: true, attendance_id: response.id }
            : child
        )
      );

      // Close modal
      setShowConfirmModal(false);
      setSelectedChild(null);
    } catch (error) {
      // The pop-up stays open so they can try again.
      setSaveError(errorText(error, 'Could not save. Please try again.'));
    } finally {
      setSaving(false);
    }
  };

  const handleExitAttempt = () => {
    setShowExitModal(true);
    setPasscode('');
    setPasscodeError('');
  };

  const handlePasscodeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setUnlocking(true);
    try {
      await kioskLock.unlock(passcode);
      navigate('/dashboard');
    } catch (error: any) {
      const status = error.response?.status;
      setPasscodeError(
        status === 403
          ? 'That password is not right.'
          : status === 429
            ? 'Too many tries. Wait a few minutes and try again.'
            : 'Could not check the password. Check the connection and try again.'
      );
      setPasscode('');
    } finally {
      setUnlocking(false);
    }
  };

  const getInitials = (firstName: string, lastName: string) => {
    return `${firstName[0]}${lastName[0]}`.toUpperCase();
  };

  return (
    <div className="min-h-screen bg-canvas flex flex-col">
      {/* Header */}
      <header className="bg-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="ui-page-title">
                Netta's Bounce Around
              </h1>
              <p className="text-sm text-muted mt-1">Child Check-In/Out Station</p>
            </div>
            <button
              onClick={handleExitAttempt}
              aria-label="Exit kiosk"
              className="p-2 text-faint hover:text-muted rounded-lg hover:bg-canvas"
            >
              <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          {/* QR scan: fastest path for families with the parent portal */}
          <button
            type="button"
            onClick={() => setShowScanner(true)}
            className="mt-4 w-full py-4 rounded-xl bg-action text-white text-xl font-semibold shadow hover:bg-action-hover"
          >
            Scan QR code
          </button>
          <button
            type="button"
            onClick={() => setPickup({})}
            className="mt-3 w-full py-3 rounded-xl border border-action bg-white text-action text-lg font-semibold hover:bg-info-wash"
          >
            I have a pickup code
          </button>

          {/* Search Bar (manual fallback) */}
          <div className="mt-4">
            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <svg className="h-5 w-5 text-faint" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                </svg>
              </div>
              <input
                type="text"
                aria-label="Search for a child"
                placeholder="Search for a child"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="block w-full pl-10 pr-3 py-3 border border-line rounded-lg leading-5 bg-white placeholder:text-faint focus:outline-none focus:placeholder:text-faint focus:ring-2 focus:ring-action focus:border-action text-lg"
              />
            </div>
          </div>
        </div>
      </header>

      {/* Children Grid */}
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          {loading ? (
            <div className="flex items-center justify-center py-12">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-action"></div>
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
              {filteredChildren.map((child) => (
              <button
                key={child.id}
                onClick={() => handleChildClick(child)}
                disabled={child.picked_up}
                className={`
                  relative p-6 rounded-card border-2 border-line transition-colors
                  ${child.is_checked_in
                    ? 'bg-success text-white'
                    : child.picked_up
                      ? 'bg-canvas text-muted'
                      : 'bg-white text-ink hover:border-peach'
                  }
                `}
              >
                {/* Status Badge */}
                <div className="absolute top-2 right-2">
                  <div className={`
                    w-3 h-3 rounded-full
                    ${child.is_checked_in ? 'bg-white' : 'bg-line'}
                  `} />
                </div>

                {/* Avatar */}
                <div className={`
                  w-20 h-20 mx-auto rounded-full flex items-center justify-center text-2xl font-bold mb-3
                  ${child.is_checked_in ? 'bg-success-wash text-success' : 'bg-sky text-white'}
                `}>
                  {getInitials(child.first_name, child.last_name)}
                </div>

                {/* Name */}
                <div className="text-center">
                  <p className="font-semibold text-lg">{child.first_name}</p>
                  <p className="font-semibold text-lg">{child.last_name}</p>
                  <p className={`text-sm mt-2 ${child.is_checked_in ? 'text-white' : 'text-muted'}`}>
                    {child.is_checked_in ? 'Checked In' : child.picked_up ? 'Picked up' : 'Tap to Check In'}
                  </p>
                </div>
              </button>
              ))}
            </div>
          )}

          {loadError && (
            <div role="alert" className="py-12 text-center">
              <p className="text-lg text-red-700">{loadError}</p>
              <button type="button" onClick={() => { setLoading(true); fetchData(); }} className="mt-4 rounded-lg bg-action px-6 py-3 text-lg font-semibold text-white">Try again</button>
            </div>
          )}

          {!loading && !loadError && filteredChildren.length === 0 && (
            <div className="text-center py-12">
              <svg className="mx-auto h-12 w-12 text-faint" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z" />
              </svg>
              <h3 className="mt-2 text-sm font-medium text-ink">No children found</h3>
              <p className="mt-1 text-sm text-muted">Try a different search term.</p>
            </div>
          )}
        </div>
      </main>

      {/* Confirm Check-In Modal */}
      {showConfirmModal && selectedChild && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Confirm">
          <div className="modal-panel max-w-md">
            <div className="p-6">
              <h3 className="text-lg font-medium text-ink mb-4">
                Confirm Check-In
              </h3>
              <p className="text-sm text-muted mb-6">
                Check in{' '}
                <span className="font-semibold">{selectedChild.first_name} {selectedChild.last_name}</span>?
              </p>
              {saveError && <p role="alert" className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{saveError}</p>}
              <div className="flex space-x-3">
                <button
                  onClick={() => {
                    setShowConfirmModal(false);
                    setSelectedChild(null);
                  }}
                  className="flex-1 px-4 py-2 border border-line rounded-md text-sm font-medium text-ink bg-white hover:bg-canvas"
                >
                  Cancel
                </button>
                <button
                  onClick={() => handleCheckIn()}
                  disabled={saving}
                  className="disabled:opacity-50 flex-1 px-4 py-2 rounded-md text-sm font-medium text-white bg-green-600 hover:bg-green-700"
                >
                  Check In
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Exit password modal */}
      {showExitModal && (
        <div className="fixed inset-0 bg-gray-600 bg-opacity-75 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg max-w-md w-full mx-4">
            <div className="p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-medium text-ink">
                  Enter your password to exit
                </h3>
                <button
                  onClick={() => setShowExitModal(false)}
                  className="text-faint hover:text-muted"
                >
                  <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>

              <form onSubmit={handlePasscodeSubmit}>
                <div className="mb-4">
                  <label htmlFor="passcode" className="block text-sm font-medium text-ink mb-2">
                    {user ? `Password for ${user.email}` : 'Password'}
                  </label>
                  <input
                    type="password"
                    id="passcode"
                    value={passcode}
                    onChange={(e) => {
                      setPasscode(e.target.value);
                      setPasscodeError('');
                    }}
                    className="block w-full px-3 py-2 border border-line rounded-md focus:outline-none focus:ring-action focus:border-action text-lg"
                    autoComplete="off"
                    required
                    autoFocus
                  />
                  {passcodeError && (
                    <p role="alert" className="mt-2 text-sm text-red-600">{passcodeError}</p>
                  )}
                </div>

                <div className="flex space-x-3">
                  <button
                    type="button"
                    onClick={() => setShowExitModal(false)}
                    className="flex-1 px-4 py-2 border border-line rounded-md text-sm font-medium text-ink bg-white hover:bg-canvas"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={unlocking}
                    className="flex-1 px-4 py-2 border border-transparent rounded-md text-sm font-medium text-white bg-action hover:bg-action-hover disabled:opacity-60"
                  >
                    Exit Kiosk
                  </button>
                </div>
              </form>

              <p className="mt-4 text-xs text-muted text-center">
                Use the password of the person signed in on this tablet.
              </p>
            </div>
          </div>
        </div>
      )}
      {askCheckinInitials && selectedChild && (
        <CheckInInitials childName={selectedChild.first_name} onCancel={() => setAskCheckinInitials(false)}
          onConfirm={initials => handleCheckIn(initials)} />
      )}
      {pickup && <PickupDialog child={pickup.child} onClose={() => setPickup(null)} onChanged={fetchData} />}
      {showScanner && <QRCheckIn onClose={() => setShowScanner(false)} onChanged={fetchData} />}
    </div>
  );
};
