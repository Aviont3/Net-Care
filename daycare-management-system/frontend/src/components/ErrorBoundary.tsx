import React from 'react';

/** Shows a way back instead of a blank white page when a screen crashes. */
export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    console.error('Screen crashed:', error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="flex min-h-screen items-center justify-center bg-canvas p-6">
        <div className="max-w-sm text-center">
          <h1 className="text-xl font-extrabold text-ink">Something went wrong</h1>
          <p className="mt-2 text-muted">This screen stopped working. Anything you already saved is safe.</p>
          <button type="button" onClick={() => window.location.assign('/')}
            className="ui-btn-primary mt-5">
            Go to the home screen
          </button>
        </div>
      </div>
    );
  }
}
