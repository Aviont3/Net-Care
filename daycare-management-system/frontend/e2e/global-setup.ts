import { execSync } from 'child_process';
import { BACKEND_DIR, DATABASE_URL, PYTHON } from './env';

/** Wipe the E2E database and load the fixed accounts and families before every run. */
export default function globalSetup() {
  execSync(`${PYTHON} scripts/seed_e2e.py`, {
    cwd: BACKEND_DIR,
    stdio: 'inherit',
    env: {
      ...process.env,
      DATABASE_URL,
      SECRET_KEY: 'e2e-only-secret-key-not-used-anywhere-else',
      OPENAI_API_KEY: 'e2e-dummy',
      SENDGRID_API_KEY: 'e2e-dummy',
      DEBUG: 'false',
    },
  });
}
