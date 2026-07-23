import type { JSX } from "react";
import { File } from "lucide-react";
import {
  $applyNodeReplacement,
  DecoratorNode,
  type DOMConversionMap,
  type DOMExportOutput,
  type EditorConfig,
  type LexicalNode,
  type NodeKey,
  type SerializedLexicalNode,
  type Spread,
} from "lexical";

import { fileLabel, normalizePath } from "../mentions";

export type SerializedMentionNode = Spread<
  {
    path: string;
    type: "mention";
    version: 1;
  },
  SerializedLexicalNode
>;

export class MentionNode extends DecoratorNode<JSX.Element> {
  __path: string;

  static getType(): string {
    return "mention";
  }

  static clone(node: MentionNode): MentionNode {
    return new MentionNode(node.__path, node.__key);
  }

  constructor(path: string, key?: NodeKey) {
    super(key);
    this.__path = normalizePath(path);
  }

  getPath(): string {
    return this.__path;
  }

  createDOM(_config: EditorConfig): HTMLElement {
    const span = document.createElement("span");
    span.className = "composer-mention-host";
    return span;
  }

  updateDOM(): false {
    return false;
  }

  exportDOM(): DOMExportOutput {
    const element = document.createElement("span");
    element.textContent = `@${this.__path}`;
    return { element };
  }

  static importDOM(): DOMConversionMap | null {
    return null;
  }

  exportJSON(): SerializedMentionNode {
    return {
      type: "mention",
      path: this.__path,
      version: 1,
    };
  }

  static importJSON(serialized: SerializedMentionNode): MentionNode {
    return $createMentionNode(serialized.path);
  }

  getTextContent(): string {
    return `@${this.__path}`;
  }

  isInline(): boolean {
    return true;
  }

  isKeyboardSelectable(): boolean {
    return true;
  }

  decorate(): JSX.Element {
    return (
      <span className="file-link composer-mention-chip" title={this.__path} contentEditable={false}>
        <File size={12} aria-hidden />
        <span>{fileLabel(this.__path)}</span>
      </span>
    );
  }
}

export function $createMentionNode(path: string): MentionNode {
  return $applyNodeReplacement(new MentionNode(path));
}

export function $isMentionNode(node: LexicalNode | null | undefined): node is MentionNode {
  return node instanceof MentionNode;
}
