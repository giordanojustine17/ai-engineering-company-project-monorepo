export type UserRole = 'admin' | 'manager' | 'user';

/** Public user fields returned by the FastAPI /users and /auth/me endpoints. */
export interface User {
  id: string;
  email: string;
  is_active: boolean;
  role: UserRole;
  created_at: string;
  profile?: Profile | null;
}

/** Public profile fields returned by /auth/me and /profiles/me. */
export interface Profile {
  id: string;
  user_id: string;
  name: string | null;
  phone: string | null;
  address: string | null;
}

/** Registration payload accepted by POST /users. */
export interface UserRegistrationPayload {
  email: string;
  password: string;
  name?: string;
  phone?: string;
  address?: string;
}

/** Partial profile payload accepted by PUT /profiles/me. */
export interface ProfileUpdatePayload {
  name?: string | null;
  phone?: string | null;
  address?: string | null;
}
