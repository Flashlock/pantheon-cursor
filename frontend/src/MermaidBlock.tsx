import { useEffect, useId, useState } from "react";

export function isMermaidLanguage(className?: string | null): boolean {
  return Boolean(className?.split(/\s+/).some((token) => token === "language-mermaid"));
}

export function mermaidSourceFromChildren(children: unknown): string {
  return String(children).replace(/\n$/, "");
}

let mermaidReady: Promise<typeof import("mermaid").default> | null = null;

function loadMermaid() {
  if (!mermaidReady) {
    mermaidReady = import("mermaid").then((mod) => {
      const mermaid = mod.default;
      mermaid.initialize({
        startOnLoad: false,
        theme: "dark",
        securityLevel: "strict",
      });
      return mermaid;
    });
  }
  return mermaidReady;
}

export default function MermaidBlock({ source }: { source: string }) {
  const reactId = useId().replace(/:/g, "");
  const [svg, setSvg] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setSvg(null);
    setFailed(false);

    void (async () => {
      try {
        const mermaid = await loadMermaid();
        const { svg: rendered } = await mermaid.render(`mermaid-${reactId}`, source);
        if (!cancelled) setSvg(rendered);
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [reactId, source]);

  if (failed) {
    return (
      <pre>
        <code className="language-mermaid">{source}</code>
      </pre>
    );
  }

  if (!svg) {
    return <div className="mermaid mermaid-loading" aria-busy="true" />;
  }

  return <div className="mermaid" dangerouslySetInnerHTML={{ __html: svg }} />;
}
