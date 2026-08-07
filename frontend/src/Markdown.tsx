import { Box, Link } from "@mui/joy";
import { Children, isValidElement } from "react";
import ReactMarkdown from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import FileLink from "./FileLink";
import { linkMentions, normalizePath } from "./mentions";
import MermaidBlock, { isMermaidLanguage, mermaidSourceFromChildren } from "./MermaidBlock";

export { linkMentions } from "./mentions";
export { isMermaidLanguage, mermaidSourceFromChildren } from "./MermaidBlock";

export default function Markdown({
  children,
  openFile,
}: {
  children: string;
  openFile: (path: string) => void;
}) {
  return (
    <Box className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkBreaks]}
        components={{
          a: ({ href, children: content }) => {
            if (href?.startsWith("file:")) {
              const path = normalizePath(decodeURIComponent(href.slice(5)));
              return <FileLink path={path} onOpen={openFile} />;
            }
            return (
              <Link href={href} target="_blank" rel="noreferrer">
                {content}
              </Link>
            );
          },
          p: ({ children: content }) => (
            <p>
              {Array.isArray(content)
                ? content.map((part, index) =>
                    typeof part === "string" ? <span key={index}>{linkMentions(part, openFile)}</span> : part,
                  )
                : content}
            </p>
          ),
          code: ({ className, children: content }) => {
            if (isMermaidLanguage(className)) {
              return <MermaidBlock source={mermaidSourceFromChildren(content)} />;
            }
            return <code className={className}>{content}</code>;
          },
          pre: ({ children: content }) => {
            const child = Children.toArray(content)[0];
            if (isValidElement(child) && child.type === MermaidBlock) {
              return child;
            }
            return <pre>{content}</pre>;
          },
        }}
      >
        {children}
      </ReactMarkdown>
    </Box>
  );
}
