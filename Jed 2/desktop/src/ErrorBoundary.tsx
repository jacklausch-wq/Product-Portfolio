import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
}
interface State {
  error: Error | null;
}

/**
 * Catches render errors so one broken component shows a readable message
 * instead of blank-screening the whole app.
 */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('App render error:', error, info);
  }

  render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div
        style={{
          padding: 24,
          height: '100vh',
          overflow: 'auto',
          background: '#0a0e14',
          color: '#e6edf3',
          fontFamily: 'system-ui, -apple-system, sans-serif',
        }}
      >
        <h2 style={{ color: '#ff6b8a', marginTop: 0 }}>Something broke while rendering</h2>
        <p style={{ color: '#9fb2c4' }}>
          The app hit an error instead of loading. Reload to try again — details below.
        </p>
        <pre
          style={{
            whiteSpace: 'pre-wrap',
            background: '#111826',
            padding: 16,
            borderRadius: 8,
            color: '#ffb3c1',
            fontSize: 12,
            lineHeight: 1.5,
          }}
        >
          {String(error.stack ?? error.message ?? error)}
        </pre>
        <button
          onClick={() => this.setState({ error: null })}
          style={{
            marginTop: 12,
            padding: '8px 14px',
            cursor: 'pointer',
            background: '#1b2735',
            color: '#e6edf3',
            border: '1px solid #2a3a4d',
            borderRadius: 7,
          }}
        >
          Retry render
        </button>
      </div>
    );
  }
}
