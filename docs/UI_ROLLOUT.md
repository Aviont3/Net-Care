# Flat illustration UI rollout

This plan splits the redesign into independently mergeable phases. Each phase should leave the app usable: migrated screens follow [`docs/UI_GUIDE.md`](UI_GUIDE.md); unmigrated screens stay readable inside the current shell.

Visual reference: the approved Flat illustration mockups (staff dashboard, desktop and phone). Mockup search, sample-data chips, and placeholder numbers are not product requirements.

**Phase 1 is merged.** Later phases are separate PRs. This update marks phase 2 in progress on its PR.

---

## Route inventory

Every route in `daycare-management-system/frontend/src/App.tsx`:

| Route | Surface | Who | Phase |
| --- | --- | --- | --- |
| `/dashboard` | Staff dashboard | admin, staff | **1 — this PR** |
| Staff shell (sidebar, header, drawer, bottom tabs) | Layout | admin, staff | **1 — this PR** |
| `/children` | Daily | admin, staff | 2 |
| `/attendance` | Daily | admin, staff | 2 |
| `/calendar` | Daily | admin, staff | 2 |
| `/activities` | Daily | admin, staff | 2 |
| `/kiosk` | Kiosk | admin, staff (kiosk lock) | 2 |
| `/messages` | Families | admin, staff | 3 |
| `/alerts` | Families | admin, staff | 3 |
| `/parents` | Families | admin, staff | 3 |
| `/parent` | Parent portal | parent | 3 |
| `/medications` | Health | admin, staff | 4 |
| `/incidents` | Health | admin, staff | 4 |
| `/compliance` | Health | admin | 4 |
| `/licensing-report` | Health | admin | 4 |
| `/enrollment` | Enrollment | admin, staff | 5 |
| `/waitlist` | Enrollment | admin, staff | 5 |
| `/enroll` | Enrollment | admin, staff | 5 |
| `/enrollment-settings` | Enrollment | admin | 5 |
| `/inquire` | Public enrollment | public | 5 |
| `/waitlist/status/:token` | Public enrollment | public | 5 |
| `/cacfp` | Admin & finance | admin, staff | 6 |
| `/billing` | Admin & finance | admin | 6 |
| `/reports` | Admin & finance | admin, staff | 6 |
| `/settings` | Admin & finance | admin | 6 |
| `/login` | Auth | public | 7 |
| `/register` | Auth | public | 7 |
| `/forgot-password` | Auth | public | 7 |
| `/reset-password` | Auth | public | 7 |
| `/pricing` | Public | public | 7 |
| `/start-trial` | Public | public | 7 |
| `/terms` | Legal | public | 7 |
| `/privacy` | Legal | public | 7 |
| `/` and `*` | Redirect to `/dashboard` | — | no UI |

Unused leftovers (`DashboardPage`, `DashboardLayout`, `PlaceholderPage`) are not routes. Do not revive them during the redesign.

---

## Phase 1 — Foundation, staff shell, dashboard

**Status:** delivered in the first redesign PR.

**Scope**

- UI guide, this rollout plan, and agent instructions (`AGENTS.md`).
- Tokens, Nunito, shared illustration set (`WelcomeScene`, `MealBowl`).
- Staff layout: grouped sidebar, header, mobile drawer, bottom tabs.
- Main dashboard, including mini calendar and CACFP card.
- Global changes limited to font and canvas so unmigrated pages stay readable. Legacy `primary` / `gray` classes stay for unmigrated screens.

**Acceptance**

- Guide covers principles, tokens, components, layouts, nav placement, responsive rules, accessibility, illustration, voice, do/don’t, and a new-feature checklist.
- Every staff destination, role filter, unread badge, and dashboard action still works.
- No global search box and no mockup placeholder data.
- Unmigrated pages (for example Children, Incidents, Medications, Login) remain readable at phone, tablet, and desktop.
- Typecheck, production build, and Playwright pass.

---

## Phase 2 — Daily operations and kiosk

**Status:** delivered in the phase 2 PR.

**Scope:** `/children`, `/attendance`, `/calendar`, `/activities`, `/kiosk`. Shared child, attendance, calendar, and activity components used by those pages.

**Acceptance**

- Pages use canvas, outlined cards, token buttons, and Nunito headings.
- Check-in / check-out, week view, quick log, calendar events, and kiosk password exit behave as before.
- Kiosk stays large-target and illustration-light.
- Phone layouts do not overflow; Add Child and pickup dialogs stay tappable.
- Playwright: usability phone paths, attendance check-in, quick log, kiosk, family calendar comms.

---

## Phase 3 — Families, messages, parent portal

**Status:** delivered in the phase 3 PR.

**Scope:** `/messages`, `/alerts`, `/parents`, `/parent` and parent components (feed, billing, calendar, messages, pickup passes, QR).

**Acceptance**

- Staff family pages match the guide. Unread message badges still show.
- Parent portal uses the same tokens, keeps Home / Calendar / Messages, and stays phone-first.
- Parents still cannot open staff routes.
- Playwright: parent portal, family comms, access control.

---

## Phase 4 — Health and safety

**Status:** delivered in the phase 4 PR.

**Scope:** `/medications`, `/incidents`, `/compliance`, `/licensing-report`.

**Acceptance**

- Plain, high-contrast layouts. **No playful illustrations.**
- Incident parent-notification alerts, dose logging, compliance dashboard, and licensing report keep their data and actions.
- Danger and warning states meet contrast and do not rely on color alone.
- Playwright: reports licensing link still reachable; existing incident/medication flows still usable.

---

## Phase 5 — Enrollment

**Status:** delivered in the phase 5 PR.

**Scope:** `/enrollment`, `/waitlist`, `/enroll`, `/enrollment-settings`, `/inquire`, `/waitlist/status/:token`.

**Acceptance**

- Pipeline, waitlist, enroll wizard, and public inquiry/status pages follow the guide.
- Wizard steps, two emergency contacts, and enroll-from-waitlist still work.
- Public pages use the auth/public layout, not the staff sidebar.
- Playwright: waitlist and enroll wizard.

---

## Phase 6 — Admin and finance

**Status:** delivered in the phase 6 PR.

**Scope:** `/cacfp`, `/billing`, `/reports`, `/settings`. Plan banner and settings cards.

**Acceptance**

- Claims, billing, reports tabs, export/import, staff accounts, and plan card match the guide.
- Admin-only tabs and routes stay hidden from staff.
- Money figures stay real; no mockup amounts.
- Playwright: CACFP, billing, reports, settings, plan.

---

## Phase 7 — Auth, public, legal, leftovers

**Status:** delivered in the phase 7 PR.

**Scope:** `/login`, `/register`, `/forgot-password`, `/reset-password`, `/pricing`, `/start-trial`, `/terms`, `/privacy`, `AuthCard`, `ErrorBoundary`, legal layout. Remove or restyle unused `DashboardLayout` if it is still in the tree. Align PWA `theme_color` with peach/action.

**Acceptance**

- Sign-in and password flows keep labels the tests use (“Email Address”, “Sign in”).
- Public pages share one calm auth layout.
- Error boundary stays plain.
- After this phase, no staff or public route still depends on the old blue shell.
- Full Playwright suite green.

---

## Rules for every later phase

1. One phase per PR unless a later task explicitly combines them.
2. Do not remap Tailwind `primary` globally until unmigrated screens no longer need the old blue.
3. Update this file’s phase status when a phase merges.
4. Follow the new-feature checklist in the UI guide.
5. Keep backend behavior unchanged unless the phase is not only visual.
