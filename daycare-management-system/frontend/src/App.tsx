import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from '@/context/AuthContext';
import { LoginPage } from '@/pages/LoginPage';
import { RegisterPage } from '@/pages/RegisterPage';
import { AdminDashboard } from '@/pages/AdminDashboard';
import { PlaceholderPage } from '@/pages/PlaceholderPage';
import { CheckInKiosk } from '@/pages/CheckInKiosk';
import { ChildrenPage } from '@/pages/ChildrenPage';
import { AttendanceCalendar } from '@/pages/AttendanceCalendar';
import { ParentsPage } from '@/pages/ParentsPage';
import { ActivitiesPage } from '@/pages/ActivitiesPage';
import { IncidentsPage } from '@/pages/IncidentsPage';
import { MedicationsPage } from '@/pages/MedicationsPage';
import { CalendarPage } from '@/pages/CalendarPage';
import { MessagesPage } from '@/pages/MessagesPage';
import { AnnouncementsPage } from '@/pages/AnnouncementsPage';
import { ParentDashboard } from '@/pages/parent/ParentDashboard';
import { CompliancePage } from '@/pages/CompliancePage';
import { CACFPClaimsPage } from '@/pages/CACFPClaimsPage';
import { SettingsPage } from '@/pages/SettingsPage';
import { BillingPage } from '@/pages/BillingPage';
import { LicensingReportPage } from '@/pages/LicensingReportPage';
import { PricingPage } from '@/pages/PricingPage';
import { EnrollFamilyWizard } from '@/pages/EnrollFamilyWizard';
import { EnrollmentSettingsPage } from '@/pages/EnrollmentSettingsPage';
import { EnrollmentPipelinePage } from '@/pages/EnrollmentPipelinePage';
import { InquiryPage } from '@/pages/InquiryPage';
import { WaitlistPage } from '@/pages/WaitlistPage';
import { WaitlistStatusPage } from '@/pages/WaitlistStatusPage';
import { ProtectedRoute } from '@/components/auth/ProtectedRoute';
import { IdleTimeout } from '@/components/auth/IdleTimeout';

function App() {
  return (
    <Router>
      <AuthProvider>
        <IdleTimeout />
        <Routes>
          {/* Public Routes */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/kiosk" element={<CheckInKiosk />} />
          <Route path="/inquire" element={<InquiryPage />} />
          <Route path="/waitlist/status/:token" element={<WaitlistStatusPage />} />
          <Route path="/pricing" element={<PricingPage />} />

          {/* Protected Routes */}
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <AdminDashboard />
              </ProtectedRoute>
            }
          />

          <Route
            path="/children"
            element={
              <ProtectedRoute>
                <ChildrenPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/attendance"
            element={
              <ProtectedRoute>
                <AttendanceCalendar />
              </ProtectedRoute>
            }
          />

          <Route
            path="/calendar"
            element={
              <ProtectedRoute>
                <CalendarPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/messages"
            element={
              <ProtectedRoute>
                <MessagesPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/alerts"
            element={
              <ProtectedRoute>
                <AnnouncementsPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/activities"
            element={
              <ProtectedRoute>
                <ActivitiesPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/parents"
            element={
              <ProtectedRoute>
                <ParentsPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/medications"
            element={
              <ProtectedRoute>
                <MedicationsPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/incidents"
            element={
              <ProtectedRoute>
                <IncidentsPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/compliance"
            element={
              <ProtectedRoute requiredRole="admin">
                <CompliancePage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/cacfp"
            element={
              <ProtectedRoute>
                <CACFPClaimsPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/billing"
            element={
              <ProtectedRoute requiredRole="admin">
                <BillingPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/reports"
            element={
              <ProtectedRoute>
                <PlaceholderPage
                  title="Reports & Analytics"
                  description="Generate and view attendance, activity, and financial reports."
                  icon={<svg className="w-10 h-10" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>}
                />
              </ProtectedRoute>
            }
          />

          <Route
            path="/licensing-report"
            element={
              <ProtectedRoute requiredRole="admin">
                <LicensingReportPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/settings"
            element={
              <ProtectedRoute requiredRole="admin">
                <SettingsPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/enrollment"
            element={
              <ProtectedRoute>
                <EnrollmentPipelinePage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/waitlist"
            element={
              <ProtectedRoute>
                <WaitlistPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/enrollment-settings"
            element={
              <ProtectedRoute requiredRole="admin">
                <EnrollmentSettingsPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/enroll"
            element={
              <ProtectedRoute>
                <EnrollFamilyWizard />
              </ProtectedRoute>
            }
          />

          <Route
            path="/parent"
            element={
              <ProtectedRoute requiredRole="parent">
                <ParentDashboard />
              </ProtectedRoute>
            }
          />

          {/* Default redirect to dashboard */}
          <Route path="/" element={<Navigate to="/dashboard" replace />} />

          {/* 404 - Redirect to dashboard */}
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AuthProvider>
    </Router>
  );
}

export default App;
