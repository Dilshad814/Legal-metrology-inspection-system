import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
export const BACKEND_DIR = path.resolve(here, '..');
export const ROOT_DIR = path.resolve(BACKEND_DIR, '..');
export const UPLOAD_DIR = path.resolve(BACKEND_DIR, process.env.UPLOAD_DIR || 'uploads');
export const RULES_PATH = path.join(BACKEND_DIR, 'rules.json');
export const PORT = Number(process.env.PORT || 8000);
export const MONGODB_URI = process.env.MONGODB_URI || 'mongodb://127.0.0.1:27017/legalmetro';
export const JWT_SECRET = process.env.JWT_SECRET || 'local-development-only-change-me';
export const CORS_ORIGINS = (process.env.CORS_ORIGINS || 'http://localhost:5173,http://localhost:3000')
  .split(',').map((origin) => origin.trim()).filter(Boolean);

fs.mkdirSync(UPLOAD_DIR, { recursive: true });

export function loadRules() {
  return JSON.parse(fs.readFileSync(RULES_PATH, 'utf8'));
}
