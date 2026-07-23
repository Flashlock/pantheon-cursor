import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
  componentStack: string;
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null, componentStack: "" };

  static getDerivedStateFromError(error: Error): State {
    return { error, componentStack: "" };
  }

  componentDidCatch(_error: Error, info: ErrorInfo): void {
    this.setState({ componentStack: info.componentStack || "" });
  }

  private retry = () => {
    this.setState({ error: null, componentStack: "" });
  };

  render() {
    if (!this.state.error) return this.props.children;

    return (
      <main
        style={{
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          padding: "2rem",
          background: "#0b0c0f",
          color: "#e7e8ec",
          fontFamily: '"Inter", "Segoe UI", system-ui, sans-serif',
        }}
      >
        <section style={{ width: "min(42rem, 100%)" }}>
          <h1 style={{ margin: "0 0 .75rem", fontSize: "1.25rem" }}>
            Cursor UI encountered an error
          </h1>
          <pre
            style={{
              overflow: "auto",
              padding: "1rem",
              border: "1px solid #343741",
              borderRadius: ".6rem",
              background: "#111318",
              color: "#f3a5ad",
              whiteSpace: "pre-wrap",
            }}
          >
            {this.state.error.stack ||
              this.state.error.message ||
              this.state.error.name}
            {this.state.componentStack
              ? `\n\nReact component stack:${this.state.componentStack}`
              : ""}
          </pre>
          <button
            type="button"
            onClick={this.retry}
            style={{
              marginTop: "1rem",
              padding: ".55rem .9rem",
              border: 0,
              borderRadius: ".5rem",
              background: "#6e63e6",
              color: "white",
              cursor: "pointer",
            }}
          >
            Try again
          </button>
        </section>
      </main>
    );
  }
}
