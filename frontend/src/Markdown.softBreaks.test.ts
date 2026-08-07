import { describe, expect, it } from "vitest";
import { unified } from "unified";
import remarkParse from "remark-parse";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";

describe("markdown soft breaks", () => {
  it("turns single newlines into break nodes when remark-breaks is enabled", async () => {
    const processor = unified().use(remarkParse).use(remarkGfm).use(remarkBreaks);
    const tree = processor.parse("line one\nline two");
    const transformed = await processor.run(tree);
    expect(JSON.stringify(transformed)).toContain('"type":"break"');
  });
});
