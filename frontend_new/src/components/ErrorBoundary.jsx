import React from 'react';
import { Button } from './ui';

export class ErrorBoundary extends React.Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error, info) {
    console.error('A page stopped working:', error, info);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="grid h-screen place-content-center justify-items-center gap-3 text-center">
        <h1>This page stopped working</h1>
        <p className="max-w-md text-muted">Nothing on your PC was changed by this. Reload to continue.</p>
        <Button variant="primary" className="mt-2" onClick={() => window.location.assign('/')}>Reload JOC</Button>
      </div>
    );
  }
}
