/** Seeded by backend/scripts/seed_e2e.py. Keep the two files in step. */
export const ACCOUNTS = {
  admin: { email: 'admin@e2e.example.com', password: 'E2eAdmin!234' },
  staff: { email: 'staff@e2e.example.com', password: 'E2eStaff!234' },
  parentA: { email: 'parent.a@e2e.example.com', password: 'E2eParent!234' },
  parentB: { email: 'parent.b@e2e.example.com', password: 'E2eParent!234' },
} as const;

export type Role = keyof typeof ACCOUNTS;

/** Saved signed-in browser state per role, written by auth.setup.ts. */
export const authFile = (role: Role) => `e2e/.auth/${role}.json`;

/** Family A: parent.a, child Ava Anderson. Family B: parent.b, child Ben Brooks. */
export const FAMILY_A = { parent: 'Alice Anderson', child: { first: 'Ava', last: 'Anderson' } };
export const FAMILY_B = {
  parent: 'Brenda Brooks',
  child: { first: 'Ben', last: 'Brooks' },
  checkinCode: 'e2e-family-b-checkin-code',
};
