import { Box, Link } from "@mui/joy";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import FileLink from "./FileLink";
import { linkMentions, normalizePath } from "./mentions";

export { linkMentions } from "./mentions";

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
        remarkPlugins={[remarkGfm]}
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
        }}
      >
        {children}
      </ReactMarkdown>
    </Box>
  );
}
