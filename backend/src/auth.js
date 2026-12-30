import bcrypt from 'bcryptjs';
import jwt from 'jsonwebtoken';
import { JWT_SECRET } from './config.js';
import { User } from './models.js';

export const hashPassword = (password) => bcrypt.hash(password, 12);
export const verifyPassword = (password, hash) => bcrypt.compare(password, hash);
export const makeToken = (user) => jwt.sign({ sub: user.username, role: user.role, uid: user.id }, JWT_SECRET, { expiresIn: '12h' });

export async function requireAuth(req, res, next) {
  try {
    const token = (req.headers.authorization || '').replace(/^Bearer\s+/i, '');
    if (!token) return res.status(401).json({ detail: 'Authentication required' });
    const payload = jwt.verify(token, JWT_SECRET);
    const user = await User.findById(payload.uid).select('+hashed_password');
    if (!user || !user.is_active) return res.status(401).json({ detail: 'Invalid or inactive account' });
    req.user = user;
    next();
  } catch {
    return res.status(401).json({ detail: 'Invalid or expired token' });
  }
}

export function requireRoles(...roles) {
  return (req, res, next) => {
    if (!req.user || !roles.includes(req.user.role)) return res.status(403).json({ detail: 'Not authorized for this action' });
    next();
  };
}

export function publicUser(user) {
  return {
    id: String(user._id), username: user.username, email: user.email,
    full_name: user.full_name, role: user.role, department: user.department,
    is_active: user.is_active, created_at: user.created_at,
  };
}
