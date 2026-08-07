import { describe, expect, it } from "vitest";
import { unified } from "unified";
import remarkParse from "remark-parse";
import remarkGfm from "remark-gfm";

import { isMermaidLanguage, mermaidSourceFromChildren } from "./MermaidBlock";

const FLOWCHART = `flowchart LR
  A --> B`;

const SEQUENCE = `sequenceDiagram
  Alice->>Bob: Hello`;

function fencedMermaid(body: string): string {
  return ["```mermaid", body, "```"].join("\n");
}

function codeBlocksFromMarkdown(markdown: string): Array<{ lang: string | null | undefined; value: string }> {
  const tree = unified().use(remarkParse).use(remarkGfm).parse(markdown);
  const blocks: Array<{ lang: string | null | undefined; value: string }> = [];
  const visit = (node: { type?: string; lang?: string | null; value?: string; children?: unknown[] }) => {
    if (node.type === "code") {
      blocks.push({ lang: node.lang, value: node.value ?? "" });
    }
    for (const child of node.children ?? []) {
      visit(child as typeof node);
    }
  };
  visit(tree as { type?: string; lang?: string | null; value?: string; children?: unknown[] });
  return blocks;
}

describe("mermaid fence routing", () => {
  it("detects language-mermaid class from react-markdown", () => {
    expect(isMermaidLanguage("language-mermaid")).toBe(true);
    expect(isMermaidLanguage("language-mermaid extra")).toBe(true);
    expect(isMermaidLanguage("language-js")).toBe(false);
    expect(isMermaidLanguage(undefined)).toBe(false);
  });

  it("passes flowchart and sequenceDiagram bodies through unchanged", () => {
    for (const source of [FLOWCHART, SEQUENCE]) {
      const [block] = codeBlocksFromMarkdown(fencedMermaid(source));
      expect(block.lang).toBe("mermaid");
      expect(block.value).toBe(source);
      expect(mermaidSourceFromChildren(`${block.value}\n`)).toBe(source);
      expect(isMermaidLanguage(`language-${block.lang}`)).toBe(true);
    }
  });

  it("does not treat non-mermaid fences as diagrams", () => {
    const [block] = codeBlocksFromMarkdown("```ts\nconst x = 1;\n```");
    expect(block.lang).toBe("ts");
    expect(isMermaidLanguage(`language-${block.lang}`)).toBe(false);
  });
});
