import { Component } from "react";

import { Button } from "./Button";

interface Props {
  /** Changing this value (the route) clears a caught error, so Back and the sidebar keep working. */
  resetKey?: string;
  children: React.ReactNode;
}

interface State {
  error: Error | null;
}

// A lazily loaded page whose file cannot be fetched (restarted dev server, new deploy, network drop).
const LOAD_FAILURE = /dynamically imported module|module script failed|Loading chunk/i;

/** Without a boundary, one render error unmounts the whole app and leaves a blank screen. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error) {
    console.error("[ErrorBoundary]", error);
  }

  componentDidUpdate(previous: Props) {
    // eslint-disable-next-line @eslint-react/no-set-state-in-component-did-update
    if (this.state.error && previous.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const loadFailed = LOAD_FAILURE.test(error.message);

    return (
      <div role="alert" className="mx-auto my-8 max-w-lg rounded-lg border border-red-300 bg-red-50 p-5 text-sm text-red-900">
        <h1 className="text-lg font-semibold">{loadFailed ? "This page could not be loaded" : "This page hit an error"}</h1>
        <p className="mt-2">
          {loadFailed
            ? "The app may have been updated or the server restarted. Reload to get the latest version."
            : "Something went wrong while showing this page. Reload, or use the menu to open another page."}
        </p>
        <p className="mt-2 break-words font-mono text-xs">{error.message}</p>
        <div className="mt-4 flex gap-2">
          <Button onClick={() => window.location.reload()}>Reload</Button>
          <Button variant="secondary" onClick={() => window.location.assign("/")}>
            Go to Home
          </Button>
        </div>
      </div>
    );
  }
}
