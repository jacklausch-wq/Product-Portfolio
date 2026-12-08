import { useState } from 'react';
import { changeMyPassword, AuthError } from '../api';
import { getCreds, setCreds } from '../auth';

interface ChangePasswordProps {
  apiBase: string;
  /** Shown as a first-login nudge (dismissable) vs. a user-invoked dialog. */
  firstLogin?: boolean;
  onClose: () => void;
  onChanged: () => void;
}

/** Self-service password change for the signed-in account. */
export default function ChangePassword({
  apiBase,
  firstLogin,
  onClose,
  onChanged,
}: ChangePasswordProps) {
  const creds = getCreds();
  const [current, setCurrent] = useState(creds?.password ?? '');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (next !== confirm) {
      setError('New passwords don’t match.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await changeMyPassword(apiBase, current, next);
      // Keep the stored credentials usable for the next request.
      if (creds) setCreds({ ...creds, password: next });
      onChanged();
    } catch (err) {
      setError(
        err instanceof AuthError
          ? 'Session expired — sign in again.'
          : err instanceof Error
          ? err.message
          : 'Change failed.'
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="users-overlay" onClick={onClose}>
      <div className="users-modal narrow" onClick={(e) => e.stopPropagation()}>
        <div className="users-head">
          <span className="users-title">Change password</span>
          <button className="sel-clear" onClick={onClose} title="Close">
            ✕
          </button>
        </div>
        {firstLogin && (
          <p className="users-help">
            You’re signed in with the shared starter password. Set your own now to secure the account.
          </p>
        )}
        <form className="users-add" onSubmit={submit}>
          <label className="login-label">
            Current password
            <input
              className="login-input"
              type="password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              autoComplete="current-password"
            />
          </label>
          <label className="login-label">
            New password (min 8)
            <input
              className="login-input"
              type="password"
              value={next}
              onChange={(e) => setNext(e.target.value)}
              autoComplete="new-password"
            />
          </label>
          <label className="login-label">
            Confirm new password
            <input
              className="login-input"
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="new-password"
            />
          </label>
          {error && <div className="login-error">{error}</div>}
          <button
            className="login-btn"
            type="submit"
            disabled={busy || !current || next.length < 8}
          >
            {busy ? 'Saving…' : 'Update password'}
          </button>
        </form>
      </div>
    </div>
  );
}
