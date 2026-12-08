// Desktop auth: HTTP Basic credentials for the Jed backend, held in localStorage
// so the Electron app stays logged in across launches. Every API call attaches the
// header via authHeader(); a 401 bounces the user back to the login screen.

const CREDS_KEY = 'jed.creds';

export interface Creds {
  username: string;
  password: string;
  isAdmin: boolean;
}

export function getCreds(): Creds | null {
  try {
    const raw = localStorage.getItem(CREDS_KEY);
    return raw ? (JSON.parse(raw) as Creds) : null;
  } catch {
    return null;
  }
}

export function setCreds(c: Creds | null): void {
  try {
    if (c) localStorage.setItem(CREDS_KEY, JSON.stringify(c));
    else localStorage.removeItem(CREDS_KEY);
  } catch {
    /* ignore persistence failures */
  }
}

/** Basic auth header for the stored (or supplied) credentials, or {} when absent. */
export function authHeader(creds?: Creds | null): Record<string, string> {
  const c = creds ?? getCreds();
  if (!c) return {};
  // btoa is fine for the ASCII usernames/passwords the account form allows.
  return { Authorization: `Basic ${btoa(`${c.username}:${c.password}`)}` };
}

export interface WhoAmI {
  username: string;
  is_admin: boolean;
}
