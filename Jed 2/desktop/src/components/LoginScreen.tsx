import { useState } from 'react';
import { login, AuthError } from '../api';
import { setCreds, type Creds } from '../auth';

interface LoginScreenProps {
  apiBase: string;
  onApiBaseChange: (v: string) => void;
  onAuthed: (creds: Creds) => void;
}

/** Full-screen gate shown until valid credentials are stored. */
export default function LoginScreen({ apiBase, onApiBaseChange, onAuthed }: LoginScreenProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [base, setBase] = useState(apiBase);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onApiBaseChange(base);
      const creds: Creds = { username: username.trim(), password, isAdmin: false };
      const me = await login(base.replace(/\/+$/, ''), creds);
      creds.isAdmin = me.is_admin;
      setCreds(creds);
      onAuthed(creds);
    } catch (err) {
      setError(
        err instanceof AuthError
          ? 'Wrong username or password.'
          : err instanceof Error
          ? err.message
          : 'Login failed.'
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-screen">
      <form className="login-card" onSubmit={submit}>
        <div className="login-brand">
          <span className="brand-mark" aria-hidden />
          <div>
            <div className="login-title">JED</div>
            <div className="login-sub">Signal &amp; Drone Tracking · Desktop</div>
          </div>
        </div>

        <label className="login-label">
          Username
          <input
            className="login-input"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoFocus
            autoComplete="username"
          />
        </label>
        <label className="login-label">
          Password
          <input
            className="login-input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
        </label>

        {showAdvanced && (
          <label className="login-label">
            Backend URL
            <input
              className="login-input"
              value={base}
              onChange={(e) => setBase(e.target.value)}
              placeholder="http://localhost:8000"
            />
          </label>
        )}

        {error && <div className="login-error">{error}</div>}

        <button className="login-btn" type="submit" disabled={busy || !username || !password}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
        <button
          type="button"
          className="login-advanced"
          onClick={() => setShowAdvanced((v) => !v)}
        >
          {showAdvanced ? 'Hide' : 'Server settings'}
        </button>
      </form>
    </div>
  );
}
