import type { ReactNode } from "react";
import FileLink from "./FileLink";

export const MENTION_PATTERN =
  /@(?:file:)?((?:[A-Za-z]:[\\/]|\.{0,2}[\\/])?[\w.@()\-+[\]\\/]+(?:\.[A-Za-z0-9]{1,12})?)/g;

export const normalizePath = (path: string) => path.replace(/\\/g, "/").replace(/^\.\/+/, "");

export function smartLabels(paths: string[]) {
  const labels = new Map<string, string>();
  for (const path of paths) {
    const parts = normalizePath(path).split("/");
    let depth = 1;
    let label = parts.at(-1) ?? path;
    while (
      paths.some(
        (other) =>
          other !== path &&
          (normalizePath(other).split("/").slice(-depth).join("/") === label ||
            normalizePath(other).split("/").at(-1) === label),
      ) &&
      depth < parts.length
    ) {
      depth += 1;
      label = parts.slice(-depth).join("/");
    }
    labels.set(path, label);
  }
  return labels;
}

export function collectMentionPaths(text: string): string[] {
  const paths: string[] = [];
  for (const match of text.matchAll(MENTION_PATTERN)) {
    paths.push(normalizePath(match[1].trim()));
  }
  return paths;
}

export function fileLabel(path: string, labelPaths?: string[]) {
  const normalized = normalizePath(path);
  if (labelPaths?.length) {
    return smartLabels([...new Set([...labelPaths, normalized])]).get(normalized) ?? normalized.split("/").pop() ?? normalized;
  }
  return normalized.split("/").pop() ?? normalized;
}

export function linkMentions(
  text: string,
  openFile: (path: string) => void,
  labelPaths?: string[],
): ReactNode[] {
  const paths = labelPaths ?? collectMentionPaths(text);
  const labels = smartLabels(paths);
  const nodes: ReactNode[] = [];
  let cursor = 0;
  for (const match of text.matchAll(MENTION_PATTERN)) {
    const index = match.index ?? 0;
    const path = normalizePath(match[1].trim());
    nodes.push(text.slice(cursor, index));
    nodes.push(
      <FileLink key={`${index}-${path}`} path={path} label={labels.get(path)} onOpen={openFile} />,
    );
    cursor = index + match[0].length;
  }
  nodes.push(text.slice(cursor));
  return nodes;
}
