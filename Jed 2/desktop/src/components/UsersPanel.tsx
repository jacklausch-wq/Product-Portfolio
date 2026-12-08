import { useCallback, useEffect, useState } from 'react';
import {
  listUsers,
  createUser,
  deleteUser,
  resetUserPassword,
  type ManagedUser,
} from '../api';
import { fmtUtc, isoToMs } from '../utils';

interface UsersPanelProps {
  apiBase: string;
  me: string;
  onClose: () => void;
}

/**
 * Admin-only dashboard for managing who can access Jed: create username/password
 * accounts for new users (e.g. a friend's phone), reset passwords, and revoke access.
 */
export default function UsersPanel({ apiBase, me, onClose }: UsersPanelProps) {
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [newName, setNewName] = useState('');
  const [newPass, setNewPass] = useState('');
  const [newAdmin, setNewAdmin] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setUsers(await listUsers(apiBase));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load users');
    } finally {
      setLoading(false);
    }
  }, [apiBase]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await createUser(apiBase, newName.trim(), newPass, newAdmin);
      setNotice(
        `Created “${newName.trim()}”. Give them this username + password to sign into the Jed app.`
      );
      setNewName('');
      setNewPass('');
      setNewAdmin(false);
      refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create user');
    }
  };

  const suggestPassword = () => {
    const bytes = new Uint8Array(9);
    crypto.getRandomValues(bytes);
    setNewPass(btoa(String.fromCharCode(...bytes)).replace(/[+/=]/g, '').slice(0, 12));
  };

  const remove = async (u: ManagedUser) => {
    if (!confirm(`Revoke access for “${u.username}”? Their detections stay on the map.`)) return;
    setError(null);
    try {
      await deleteUser(apiBase, u.username);
      refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to delete user');
    }
  };

  const reset = async (u: ManagedUser) => {
    const pw = prompt(`New password for “${u.username}” (min 8 chars):`);
    if (!pw) return;
    setError(null);
    setNotice(null);
    try {
      await resetUserPassword(apiBase, u.username, pw);
      setNotice(`Password reset for “${u.username}”.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to reset password');
    }
  };

  return (
    <div className="users-overlay" onClick={onClose}>
      <div className="users-modal" onClick={(e) => e.stopPropagation()}>
        <div className="users-head">
          <span className="users-title">User accounts</span>
          <button className="sel-clear" onClick={onClose} title="Close">
            ✕
          </button>
        </div>

        <p className="users-help">
          Anyone who signs into the Jed phone app or this dashboard needs an account here.
          Detections are shared — every user sees the same drones — and each drone is labelled
          with which user’s phone saw it.
        </p>

        <form className="users-add" onSubmit={add}>
          <input
            className="login-input"
            placeholder="new username"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
          />
          <div className="users-pass-row">
            <input
              className="login-input"
              placeholder="password (min 8)"
              value={newPass}
              onChange={(e) => setNewPass(e.target.value)}
            />
            <button type="button" className="users-gen" onClick={suggestPassword} title="Generate">
              🎲
            </button>
          </div>
          <label className="users-admin-check">
            <input
              type="checkbox"
              checked={newAdmin}
              onChange={(e) => setNewAdmin(e.target.checked)}
            />
            Admin (can manage users)
          </label>
          <button className="login-btn" type="submit" disabled={!newName.trim() || newPass.length < 8}>
            Create account
          </button>
        </form>

        {notice && <div className="users-notice">{notice}</div>}
        {error && <div className="login-error">{error}</div>}

        <div className="users-list">
          {loading && <div className="detection-empty">Loading…</div>}
          {!loading &&
            users.map((u) => (
              <div className="users-row" key={u.username}>
                <div className="users-row-main">
                  <span className="users-name">
                    {u.username}
                    {u.is_admin && <span className="users-badge">admin</span>}
                    {u.username === me && <span className="users-badge you">you</span>}
                  </span>
                  <span className="users-since">
                    {u.created_at ? `added ${fmtUtc(isoToMs(u.created_at))}` : ''}
                  </span>
                </div>
                <div className="users-row-actions">
                  <button className="users-action" onClick={() => reset(u)}>
                    Reset password
                  </button>
                  <button
                    className="users-action danger"
                    onClick={() => remove(u)}
                    disabled={u.username === me}
                    title={u.username === me ? 'You cannot remove yourself' : 'Revoke access'}
                  >
                    Revoke
                  </button>
                </div>
              </div>
            ))}
        </div>
      </div>
    </div>
  );
}
