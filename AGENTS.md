# Agent instructions

Net-Care is a daycare management system. The frontend lives in `daycare-management-system/frontend` (React, TypeScript, Tailwind 3.4). The backend lives in `daycare-management-system/backend`.

## UI work

The product is being redesigned in a warm **Flat illustration** style. Before you add or restyle any screen, read and follow:

- [`docs/UI_GUIDE.md`](docs/UI_GUIDE.md) — design tokens, components, layout, navigation, accessibility, illustration, voice, and the new-feature checklist
- [`docs/UI_ROLLOUT.md`](docs/UI_ROLLOUT.md) — which routes are migrated, and the remaining independently mergeable phases

Rules that always apply:

- Use the tokens and shared classes named in the UI guide. Do not invent a second palette, type scale, or illustration style.
- Keep every existing destination, role check, badge, and behavior unless the task explicitly changes them.
- Do not add controls the product does not have (for example a global search box).
- Do not change backend behavior as part of a visual change.
- Screens that are not migrated yet must stay coherent and readable. Prefer scoped classes on migrated surfaces over sweeping palette remaps.
- Incidents, medications, errors, and other serious flows stay plain: no playful illustrations.

`ADMIN_UX_GUIDE.md` describes an older blue admin shell. Treat `docs/UI_GUIDE.md` as the source of truth for visual design.
