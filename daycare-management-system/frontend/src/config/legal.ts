/**
 * Settings for the Terms of Service (/terms) and Privacy Policy (/privacy).
 *
 * DRAFTS: these pages were written as a starting point and have not been
 * reviewed by a lawyer. Keep `draft: true` (shows a banner on both pages)
 * until counsel signs off, then fill in the blanks below and set it to false.
 *
 * The open decisions from issue #31 live here so a choice is a one-line edit:
 *   - accessLogRetentionYears: 3 (matches CACFP record retention, and the
 *     backend default ACCESS_LOG_RETENTION_DAYS=1095) or 1 (#31's text).
 *     Keep it in step with ACCESS_LOG_RETENTION_DAYS on the server.
 *   - coppaConsent: how parental consent for children's information works.
 *   - mfa: whether staff accounts get an extra sign-in check.
 */

export type CoppaConsent =
  /** The provider collects consent on its own enrollment paperwork (today). */
  | 'provider_collects'
  /** Parents confirm consent in the parent portal before photos/notes are shared. */
  | 'in_app_consent';

export const LEGAL = {
  draft: true,
  effectiveDate: '[effective date]',
  lastUpdated: '2026-12-16',

  /** Legal name of the company that runs Net Care. */
  companyName: 'Net Care',
  /** e.g. "Net Care LLC, an Illinois limited liability company". */
  companyDescription: '[legal business name and entity type]',
  mailingAddress: '[mailing address], Illinois',
  /** Inbox for privacy requests and legal notices. */
  contactEmail: '[privacy contact email]',
  governingState: 'Illinois',
  /** County for court venue in the Terms. */
  venueCounty: 'Cook County',

  // Decisions still open in issue #31
  accessLogRetentionYears: 3,
  coppaConsent: 'provider_collects' as CoppaConsent,
  mfa: false,

  /** Days after a child's withdrawal before their photos are deleted (backend PURGE_AFTER_DAYS). */
  photoPurgeDays: 90,
  /** Days a provider has to download an export after cancelling. */
  exportWindowDaysAfterCancel: 30,
  /** Days after cancellation before the provider's data is deleted. */
  deleteAfterCancelDays: 90,
  /** Minutes of inactivity before automatic sign-out (VITE_IDLE_TIMEOUT_MINUTES). */
  idleSignOutMinutes: Number(import.meta.env.VITE_IDLE_TIMEOUT_MINUTES) || 15,
};

