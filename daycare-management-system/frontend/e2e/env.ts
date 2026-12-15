import path from 'path';
import { fileURLToPath } from 'url';

/** Ports differ from the dev servers (8000/5173) so a running dev setup is never touched. */
export const API_URL = process.env.E2E_API_URL ?? 'http://localhost:8001';
export const APP_URL = process.env.E2E_APP_URL ?? 'http://localhost:5174';
export const DATABASE_URL =
  process.env.E2E_DATABASE_URL ?? 'postgresql://netcare:netcare@localhost:5432/netcare_e2e';
/** Python with the backend requirements installed (e.g. your venv's python). */
export const PYTHON = process.env.E2E_PYTHON ?? 'python';
export const BACKEND_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../backend');
