# Net-Care UI guide

This is the design system for Netta's Bounce Around. Human designers and coding agents should use it whenever they add or restyle a screen.

The approved look is **Flat illustration**: warm, fun, and minimal. It is loosely inspired by Headspace — cream surfaces, simple outlined cards, a small set of original flat drawings — without copying another product.

Names, counts, and “Sample data” labels in mockups are placeholders. Match the visual language. Keep the real app’s data, routes, and controls.

**Code locations**

| What | Where |
| --- | --- |
| Tokens (Tailwind) | `daycare-management-system/frontend/tailwind.config.cjs` |
| Tokens (CSS variables), shared classes, fonts | `daycare-management-system/frontend/src/index.css` |
| Self-hosted Nunito | `daycare-management-system/frontend/public/fonts/` |
| Staff navigation groups | `daycare-management-system/frontend/src/components/layout/staffNav.tsx` |
| Staff shell | `AdminLayout.tsx`, `AdminSidebar.tsx`, `MobileBottomNav.tsx` |
| Illustrations | `daycare-management-system/frontend/src/components/illustrations/` |
| Rollout status | [`docs/UI_ROLLOUT.md`](UI_ROLLOUT.md) |

Until a screen is migrated, it may still use older `gray-*` / `primary-*` classes. New work on a migrated surface must use the tokens below. New work on an unmigrated surface should still use shared `.btn`, `.input`, `.card`, and `.badge` classes so it stays readable next to the new shell.

---

## 1. Principles

1. **Warm, not loud.** Cream canvas, white cards, one peach accent. Color marks meaning; it does not decorate every surface.
2. **Fun, then quiet.** Illustrations belong on welcome moments and empty daily views. Records, money, health, and errors stay plain.
3. **One job per screen.** A page has a title, the work, and the next action. Extra chrome (search that does not exist, sample-data chips, unused filters) stays out.
4. **Same map everywhere.** Staff destinations live in labeled sidebar groups. Phone users get the five daily tabs. Do not invent a second navigation.
5. **Real data only.** Show counts, notes, and empty states from the API. Never paste mockup numbers.
6. **Keep the product.** Role-based visibility, unread badges, kiosk lock, and existing flows stay intact when the look changes.
7. **Readable first.** WCAG AA contrast, visible focus, 44px touch targets, and 16px inputs on phones.

---

## 2. Design tokens

Use the Tailwind names in components. Hex values are the source of truth.

### 2.1 Color

| Token | Hex | Role |
| --- | --- | --- |
| `canvas` | `#FFF9F0` | App background |
| `surface` | `#FFFFFF` | Cards, sidebar, bottom tabs, inputs |
| `ink` | `#2E2A33` | Primary text, headings |
| `muted` | `#5F5968` | Secondary text, helper copy |
| `faint` | `#6C6478` | Icons at rest, timestamps. Use `muted` for body copy. |
| `line` | `#F0E6D8` | Card borders, dividers, sidebar edge |
| `line-soft` | `#F7F0E6` | Row dividers inside a card |
| `peach` | `#FF8A4C` | Brand mark, today chip, center tab. Pair with `peach-ink`, never white text. |
| `peach-ink` | `#3A1A06` | Text/icons on peach fills |
| `peach-deep` | `#B8500F` | Text links, active tab labels |
| `peach-active` | `#8A3B0E` | Active sidebar label |
| `peach-wash` | `#FFE3CC` | Active sidebar item background |
| `sun` | `#FFE8B8` | Welcome banner |
| `sun-ink` | `#5A4632` | Text on the welcome banner |
| `action` | `#2F5F8F` | Primary buttons, unread counts |
| `action-hover` | `#254C73` | Primary button hover |
| `sky` | `#3E7CB1` | Avatars, calendar event dots |
| `success` | `#1F6B40` | Positive status (“claim filed”) |
| `success-wash` | `#DDF1E3` | Success icon wells |
| `warn` | `#D9A441` | Needs-attention border |
| `warn-wash` | `#FFFBF2` | Needs-attention card fill |
| `warn-ink` | `#6E4706` | Needs-attention note |
| `danger` | `#9A2F22` | Destructive / incident emphasis |
| `danger-wash` | `#FBE1DC` | Incident icon well |
| `info-wash` | `#E3F0FB` | Compliance / info panels |
| `user-wash` | `#FFF3E2` | Sidebar user chip |

**Icon wells** (background / icon):

| Name | Wash | Icon |
| --- | --- | --- |
| blue | `#DCEBFA` | `#24578A` |
| green | `#DDF1E3` | `#1F6B40` |
| emerald | `#D5F0E2` | `#17603F` |
| lime | `#E1F2CF` | `#356314` |
| purple | `#EBE3FA` | `#553A8C` |
| amber | `#FBE7BE` | `#7A4E05` |
| red | `#FBE1DC` | `#9A2F22` |

**Activity dots:** meal `#E08A2E`, learning `#3D6FC4`, outdoor `#1F8A80`, diaper `#D0558A`, nap `#5B55C8`, play `#3D9A5F`.

**Do not** use peach (`#FF8A4C`) as a text color on white — it fails contrast. Use `peach-deep`.

**Do not** put white text on peach. Contrast is about 2.3:1.

Legacy `primary` (blue) and `secondary` (fuchsia) remain in Tailwind so unmigrated screens keep working. Do not use them on migrated screens.

### 2.2 Type

- Family: **Nunito**, weights 500 / 600 / 700 / 800. Fallback: `ui-sans-serif, system-ui, sans-serif`.
- Loaded from `src/index.css` (`@font-face`) and `public/fonts/`.

| Role | Size | Weight | Notes |
| --- | --- | --- | --- |
| Page title | 25px phone / 34px desktop | 800 | Tracking `-0.015em` |
| Section title | 17px phone / 20px desktop | 800 | |
| Card title | 15–16px | 700 | |
| Body | 14.5–16px | 500–600 | Line height ~1.45 |
| Helper | 12.5–13.5px | 600 | `muted` |
| Nav item | 14.5px | 600 | |
| Nav group label | 11.5px | 700 | Uppercase, tracking `0.09em` |
| Stat value | 28px phone / 42px desktop | 800 | Tracking `-0.02em` |
| Money | 28px phone / 36px desktop | 800 | |

On phones, focused `input`, `select`, and `textarea` stay at **16px** (already enforced in `index.css`) so iOS does not zoom.

### 2.3 Spacing

Use a 4px base. Common steps: 4, 8, 12, 16, 20, 24, 28, 36.

| Place | Phone | Desktop |
| --- | --- | --- |
| Page padding | 16px | 28–36px |
| Stack gap | 12px | 18–22px |
| Card padding | 14–16px | 20–26px |
| Sidebar width | drawer 264px | 264px |
| Header height | 56px | 72px |
| Bottom tabs | 64px + safe area | hidden from `md` |

### 2.4 Radius

| Token | Value | Use |
| --- | --- | --- |
| `rounded-control` | 14px | Buttons, inputs, nav items, icon wells |
| `rounded-card` | 22px | Cards, stat tiles, calendar |
| `rounded-banner` | 26px | Welcome banner |
| `rounded-full` | 999px | Avatars, badges, center tab |

### 2.5 Borders and shadows

- Cards: `2px solid` `line`, no drop shadow.
- Urgent cards: `2px solid` `warn`.
- Serious quick actions (incidents): `2px solid` `#EBC9C2`.
- Sidebar: `2px` right border `line`.
- Bottom tabs: `2px` top border `line`.
- Center tab: `4px` white ring and `0 4px 0` `line` (the “sticker” shadow).
- Avoid `shadow-md` / `shadow-lg` on migrated cards. A light overlay shadow is fine for the mobile drawer.

### 2.6 Motion

- Default transition: 150–200ms color/background.
- Honor `prefers-reduced-motion: reduce` — no bouncing, no sliding decoration.
- Do not animate illustrations on incidents, medications, or errors.

---

## 3. Components and states

Shared class names live in `src/index.css`. Prefer them for new forms. Migrated screens may use equivalent Tailwind token classes.

Migrated helpers: `.ui-page-title`, `.ui-section-title`, `.ui-card`, `.ui-btn-primary`, `.ui-btn-ghost`, `.ui-btn-danger`, `.ui-input`, `.ui-link`.

### 3.1 Buttons

| Kind | Look | Use |
| --- | --- | --- |
| Primary | `action` fill, white text, 14px radius, min-height 44px | The one main action |
| Secondary / ghost | White fill, `2px` `action` inset border, `action` text | Alternate action |
| Danger | `danger` fill, white text | Delete, void, irreversible |
| Quiet | Text button, `peach-deep` | “View all activity →” |

States: hover darkens the fill; `focus-visible` shows a 2px `action` ring with offset; disabled is 50% opacity and `cursor-not-allowed`; loading keeps the label or swaps to a short verb (“Saving…”).

One primary button per cluster. Icon-only buttons need an `aria-label`.

### 3.2 Inputs and forms

- Label above the field, `ink` or `muted`, never placeholder-only.
- Field: white, `2px` `line` border, 14px radius, min-height 44px.
- Focus: `action` border + ring.
- Error: `danger` border, error text under the field, `role="alert"` for form-level errors.
- Helper text uses `muted`.
- Required fields say so in the label or with the native `required` attribute.

### 3.3 Cards

White surface, `2px` `line`, `rounded-card`, no heavy shadow. Title + optional action in the header. Nested wells use `line-soft` fills, not a second shadow.

Stat cards: label + icon well on top, large value, optional note. A card that needs attention uses `warn` border and `warn-ink` note.

### 3.4 Tables and lists

- Header row: `muted`, 12.5–13px, 700.
- Rows: 44px min height, `line-soft` dividers.
- Numeric columns align right.
- On phones, prefer stacked cards or a horizontal scroll inside the card — the page itself must not overflow (`document` scroll width = viewport).
- Empty list: short sentence + one action. No illustration on health, incident, or error lists.

### 3.5 Badges

- Count badges: `action` fill, white text, min 20px, 800 weight. `aria-label` like “3 unread”.
- Status badges: wash background + dark text (`badge-success`, `badge-warning`, `badge-danger`, `badge-info`).
- Do not rely on color alone; keep the word (“Out today”, “Checked in”).

### 3.6 Modals

Use `.modal-overlay` and `.modal-panel`. Overlay is dimmed ink, panel is white, `rounded-card`, max width appropriate to the form. Title is a heading. Escape and the overlay close when the existing hook already does that (`useEscape`). Focus stays in the dialog. Primary action on the right (or full width on phone). Destructive actions are labeled with the verb, not “OK”.

### 3.7 Tabs

Underline or pill, not both. Selected tab: `peach-deep` or `action` text and a 2px indicator. `role="tablist"` / `aria-selected` as on the parent portal. Tabs wrap or scroll; they do not shrink below 44px height.

### 3.8 Alerts

| Tone | Fill | Text | Use |
| --- | --- | --- | --- |
| Info | `#E3F0FB` | `ink` | Neutral status |
| Success | `#DDF1E3` | `success` | Saved, filed |
| Warning | `#FFFBF2` + `warn` border | `warn-ink` | Needs attention |
| Danger | `#FBE1DC` | `danger` | Failed save, incident pending |

Alerts include a sentence that says what happened and what to do. No illustration.

### 3.9 Empty, loading, error

- **Loading:** short “Loading…” in `muted`, or a simple spinner using `action`. Keep layout height stable.
- **Empty:** one sentence (“No activities logged today yet.”) and a link if there is a next step.
- **Error:** `danger` text, what failed, and a retry or back action. No cute art.
- **Crash:** `ErrorBoundary` — plain, with a way home.

---

## 4. Page layout patterns

### 4.1 Staff

`AdminLayout`: cream canvas, white 264px sidebar from `lg`, top header, main column, footer with legal links.

- Desktop (`lg+`): sidebar always visible. Header shows messages + user chip. No global search.
- Tablet (`md`–`lg`): hamburger opens the same sidebar as a drawer. No bottom tabs.
- Phone (`< md`): hamburger + title, bottom tabs, extra bottom padding so content clears the tabs.

Page content: title, optional intro, then cards. Keep `PlanBanner` at the top of the main column.

### 4.2 Parent portal

`/parent` is a single-column, phone-first home (`max-w-lg`). Header, three tabs (Home, Calendar, Messages), then the child’s day. Same tokens once migrated: canvas, Nunito, outlined cards. No staff sidebar.

### 4.3 Public and auth

Login, register, password reset, pricing, trial, inquiry, waitlist status, terms, privacy: centered card on canvas (after migration). Brand mark + title, then the form. Legal links under the card. No staff navigation.

### 4.4 Kiosk

`/kiosk` is a tablet check-in surface. Large child tiles, large tap targets, almost no chrome. Leaving requires a password. Keep it calm and high-contrast. A small brand mark is enough; no welcome illustration competing with children’s names.

---

## 5. Navigation rules

Staff destinations are defined in `staffNav.tsx` and rendered by `AdminSidebar`. Groups, in order:

1. **Daily** — Dashboard, Children, Attendance, Check-In Kiosk, Calendar
2. **Families & communication** — Messages, Parent Alerts, Activities, Parents
3. **Health & safety** — Medications, Incidents, Compliance
4. **Enrollment** — Enrollment, Waitlist, Enrollment Settings
5. **Admin & finance** — CACFP Claims, Billing, Reports, Settings

**Where a new sidebar item goes**

1. Pick the group whose job matches the work (daily care, family comms, health, enrollment, or admin/money).
2. Place it after the closest existing item in that group. Do not add a sixth group without updating this guide.
3. Set `roles` to the same rule as the route’s `ProtectedRoute`. Hide the item when the role cannot open it.
4. If the item can carry a count (unread, overdue), put the badge on the row and keep the accessible name.
5. Add the route in `App.tsx`, a phone overflow check if the page is dense, and a line in `docs/UI_ROLLOUT.md`.

Phone bottom tabs stay: Home (`/dashboard`), Check In (`/attendance`), Activity (`/activities`, center button), Calendar, Children. Other destinations stay in the drawer.

Active state: current path or a child path. Check-In Kiosk is `/kiosk`.

Logout stays at the bottom of the sidebar.

Role rules today:

- Staff and admin: all Daily, Families, Health (except Compliance), Enrollment and Waitlist, CACFP, Reports.
- Admin only: Compliance, Enrollment Settings, Billing, Settings.
- Parents never see this shell; they use `/parent`.

---

## 6. Responsive behavior

| Width | Shell | Dashboard |
| --- | --- | --- |
| &lt; 768px | Drawer + bottom tabs | 2-column stats, stacked quick actions, stacked calendar/activity |
| 768–1023px | Drawer, no bottom tabs | 2-column stats, wrapping actions |
| ≥ 1024px | Persistent sidebar | 4-column stats, 5 quick actions, calendar beside activity |

Rules:

- No horizontal page overflow at 390px.
- Touch targets ≥ 44×44px.
- Bottom tabs respect `safe-area-inset-bottom`.
- Illustrations may shrink or hide on phone (CACFP bowl hides on small screens).
- Do not hide a destination on phone; move it to the drawer.

---

## 7. Accessibility

- Contrast: body text and UI labels meet **WCAG AA** (4.5:1 for normal text, 3:1 for large text and UI boundaries). Token pairs in §2.1 were chosen for this. Recheck any new pair.
- Focus: every control has a visible `focus-visible` ring. Do not use `outline-none` without a replacement.
- Keyboard: sidebar, tabs, dialogs, and menus work without a pointer. Dialogs trap focus.
- Names: icon buttons have `aria-label`. Decorative SVGs are `aria-hidden`.
- Status: do not use color as the only signal.
- Motion: respect reduced motion.
- Language: `html lang="en"`.
- Hit areas: 44px minimum on phone.

---

## 8. Illustration rules

There is **one shared set** in `src/components/illustrations/`. Do not paste random clip art, emoji scenes, or a second drawing style.

### How to draw a new one

1. Flat fills only. No gradients, no drop shadows, no outlines thicker than the shapes need.
2. Palette from the tokens: peach `#FF8A4C`, hill orange `#F6B26B`, leaf `#7FB069`, sky `#3E7CB1`, sun-ink `#3A1A06`, white, meal red/green/gold from the bowl drawing.
3. Simple geometry: circles, rounded hills, short strokes with round caps.
4. Faces, if any, are two dots and a small smile. No realistic children, no photos of kids.
5. Export as an inline SVG React component. `aria-hidden="true"`. No text inside the drawing.
6. Keep file size small (a few paths). Reuse `WelcomeScene` or `MealBowl` when they already fit.

### Where illustrations belong

- Dashboard welcome banner (`WelcomeScene`)
- CACFP estimate card on desktop (`MealBowl`)
- Later: parent home welcome, public marketing/pricing hero, empty *daily* states such as “no activities yet” — still quiet, never silly

### Where they do not belong

- **Incidents** — reporting, lists, parent notification
- **Medications** — authorizations, dose logs
- **Errors, crashes, failed payments, access denied**
- Compliance alerts, custody, pickup disputes
- Tables of children’s records
- Kiosk check-in tiles

Serious quick actions (Record Incident) use a plain icon well, not a drawing.

---

## 9. Voice and copy

- Speak like a calm center director: short, specific, kind.
- Use the child’s or family’s name when you have it.
- Buttons are verbs: “Check in”, “Save”, “Record incident”.
- Errors say what happened and what to do next. Do not blame the user.
- Do not joke on health, incidents, billing failures, or legal pages.
- Do not add “Sample data”, lorem, or mockup names (Maya, 42 children) in the real UI.
- Keep existing product terms: CACFP, Check-In Kiosk, Parent Alerts, Licensing visit report.

Examples:

| Do | Don't |
| --- | --- |
| “2 incidents: tell the parents” | “Oopsie! Something wild happened 🎉” |
| “No activities logged today yet.” | “It's quiet… too quiet.” |
| “Could not save the dose. Try again.” | “Error 500” alone |

---

## 10. Do / don't

**Do**

- Use cream canvas, white cards, 2px warm borders.
- Group the sidebar and keep role filters.
- Put the welcome drawing on the dashboard banner only.
- Keep unmigrated pages readable inside the new shell.
- Match spacing and type from this guide on every new feature.

**Don't**

- Bring back the dark blue gradient sidebar on new work.
- Add a global search field because the mockup showed one.
- Restyle only desktop and leave phone overflowing.
- Drop a destination, badge, or admin-only rule during a visual pass.
- Mix a second illustration style or a neon accent.
- Change API contracts to make a mockup number appear.

---

## 11. Checklist for a new feature

Copy this into the PR description and tick it.

- [ ] Read this guide and `docs/UI_ROLLOUT.md`.
- [ ] Tokens only (`canvas`, `ink`, `line`, `peach`, `action`, …). No new hex values unless the guide is updated in the same PR.
- [ ] Nunito type roles; page title and section title match §2.2.
- [ ] Staff pages use `AdminLayout`. Parent pages stay in the parent shell. Kiosk stays kiosk.
- [ ] New staff destination added to the correct `staffNav` group with the correct roles.
- [ ] Existing routes, badges, and role checks still work.
- [ ] Shared button / input / card / modal patterns; 44px targets; visible focus.
- [ ] Empty, loading, and error states written in the product voice.
- [ ] Illustration only if §8 allows it; incidents, medications, and errors stay plain.
- [ ] Phone (390), tablet (768), and desktop (1280+) checked. No horizontal overflow.
- [ ] Contrast and labels checked. Icon-only controls named.
- [ ] Unmigrated neighboring screens still readable.
- [ ] No backend behavior change unless the feature requires it.
- [ ] `docs/UI_ROLLOUT.md` updated if a route moved from pending to migrated.

---

## 12. Implementation notes for agents

1. Start from `staffNav.tsx`, `AdminLayout`, and the page file. Do not fork a second layout.
2. Prefer extending tokens in `tailwind.config.cjs` and `index.css` over one-off hex in JSX. If a one-off is unavoidable, add it to this guide.
3. Keep Playwright selectors stable: visible names (“Sign in”, “Add Child”, “Open menu”, “Logout”) stay the same unless the task is a copy change.
4. After UI changes run `npm run build` and the Playwright suite in `daycare-management-system/frontend`.
5. If a mockup and this guide disagree, this guide plus the real product behavior win. Mockups are visual reference.
