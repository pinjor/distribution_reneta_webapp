/**
 * Temporary dev/staging demo account types (remove when development is complete).
 * Accounts are served dynamically by GET /api/auth/demo-accounts when DEMO_LOGIN_ENABLED is on.
 */
export interface DemoAccount {
  id: number;
  role: string;
  role_label: string;
  description: string;
  name: string;
  email?: string | null;
  depot_name?: string | null;
}

export interface DemoAccountsResponse {
  enabled: boolean;
  accounts: DemoAccount[];
}
