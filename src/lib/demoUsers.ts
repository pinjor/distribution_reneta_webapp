export interface DemoUser {
  id: string;
  label: string;
  role: string;
  email: string;
  password: string;
  description: string;
}

/**
 * Demo accounts are not offered on the login screen any more (real users only).
 * Local demo logins are listed in CLAUDE.md for developers.
 */
export const DEMO_USERS: DemoUser[] = [];
