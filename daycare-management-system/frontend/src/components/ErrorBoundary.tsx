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
      <div role="alert" className="flex min-h-screen items-center justify-center bg-gray-50 p-6">
        <div className="max-w-sm text-center">
          <h1 className="text-xl font-bold text-gray-900">Something went wrong</h1>
          <p className="mt-2 text-gray-600">This screen stopped working. Anything you already saved is safe.</p>
          <button type="button" onClick={() => window.location.assign('/')}
            className="mt-5 rounded-lg bg-primary-600 px-5 py-2.5 font-medium text-white hover:bg-primary-700">
            Go to the home screen
          </button>
        </div>
      </div>
    );
  }
}
