import {
  $createParagraphNode,
  $createTextNode,
  $getRoot,
  $getSelection,
  $isParagraphNode,
  $isRangeSelection,
  $isTextNode,
  type LexicalEditor,
} from "lexical";

import { $createMentionNode } from "./MentionNode";
import { parsePromptToSegments } from "./serialize";

export function $serializeEditorContent(): string {
  const root = $getRoot();
  const parts: string[] = [];
  for (const block of root.getChildren()) {
    if (!$isParagraphNode(block)) continue;
    let line = "";
    for (const child of block.getChildren()) {
      line += child.getTextContent();
    }
    parts.push(line);
  }
  return parts.join("\n");
}

export function $populateFromPrompt(text: string): void {
  const root = $getRoot();
  root.clear();
  const paragraph = $createParagraphNode();
  for (const segment of parsePromptToSegments(text)) {
    if (segment.type === "text") {
      if (segment.text) paragraph.append($createTextNode(segment.text));
    } else {
      paragraph.append($createMentionNode(segment.path));
    }
  }
  if (paragraph.getChildrenSize() === 0) {
    paragraph.append($createTextNode(""));
  }
  root.append(paragraph);
}

export function getMentionQuery(editor: LexicalEditor): string | null {
  return editor.getEditorState().read(() => {
    const selection = $getSelection();
    if (!$isRangeSelection(selection) || !selection.isCollapsed()) return null;
    const anchor = selection.anchor;
    const node = anchor.getNode();
    if (!$isTextNode(node)) return null;
    const textBeforeCursor = node.getTextContent().slice(0, anchor.offset);
    const match = textBeforeCursor.match(/(?:^|\s)@([^\s@]*)$/);
    if (!match) return null;
    // Empty string means "@" with no filter yet — parent should not open a full-file search.
    return match[1];
  });
}

export function $insertMention(editor: LexicalEditor, path: string): void {
  editor.update(() => {
    const selection = $getSelection();
    if (!$isRangeSelection(selection) || !selection.isCollapsed()) return;
    const anchor = selection.anchor;
    const node = anchor.getNode();
    if (!$isTextNode(node)) return;

    const textContent = node.getTextContent();
    const cursorOffset = anchor.offset;
    const textBeforeCursor = textContent.slice(0, cursorOffset);
    const match = textBeforeCursor.match(/(?:^|\s)@([^\s@]*)$/);
    if (!match) return;

    const replaceable = match[0].trimStart();
    const atIndex = textBeforeCursor.length - replaceable.length;
    const mention = $createMentionNode(path);
    const space = $createTextNode(" ");

    if (atIndex === 0) {
      const tail = textContent.slice(cursorOffset);
      node.setTextContent(tail);
      node.insertBefore(mention);
      mention.insertAfter(space);
      space.select(1, 1);
      return;
    }

    const [leading] = node.splitText(atIndex);
    const tailNode = leading.getNextSibling();
    if ($isTextNode(tailNode)) {
      const tailText = tailNode.getTextContent();
      tailNode.setTextContent(tailText.slice(replaceable.length));
    }
    leading.insertAfter(mention);
    mention.insertAfter(space);
    space.select(1, 1);
  });
}
