import { LexicalComposer } from "@lexical/react/LexicalComposer";
import { useLexicalComposerContext } from "@lexical/react/LexicalComposerContext";
import { ContentEditable } from "@lexical/react/LexicalContentEditable";
import { LexicalErrorBoundary } from "@lexical/react/LexicalErrorBoundary";
import { HistoryPlugin } from "@lexical/react/LexicalHistoryPlugin";
import { OnChangePlugin } from "@lexical/react/LexicalOnChangePlugin";
import { RichTextPlugin } from "@lexical/react/LexicalRichTextPlugin";
import {
  $getRoot,
  COMMAND_PRIORITY_LOW,
  KEY_DOWN_COMMAND,
  type LexicalEditor,
} from "lexical";
import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  type KeyboardEvent as ReactKeyboardEvent,
  type MutableRefObject,
} from "react";

import { externalValueAction } from "./externalValue";
import { MentionNode } from "./MentionNode";
import {
  $insertMention,
  $populateFromPrompt,
  $serializeEditorContent,
  getMentionQuery,
} from "./mentionUtils";

export type ComposerEditorHandle = {
  insertMention: (path: string) => void;
  focus: () => void;
  blur: () => void;
  getSerializedPrompt: () => string;
};

type ComposerEditorProps = {
  value: string;
  onChange: (value: string) => void;
  onMentionQuery?: (query: string | null) => void;
  onKeyDown?: (event: KeyboardEvent) => boolean | void;
  disabled?: boolean;
  placeholder?: string;
  minRows?: number;
  maxRows?: number;
};

const theme = {
  paragraph: "composer-editor-paragraph",
};

function MentionQueryPlugin({ onMentionQuery }: { onMentionQuery?: (query: string | null) => void }) {
  const [editor] = useLexicalComposerContext();
  const lastQuery = useRef<string | null>(null);
  useEffect(() => {
    if (!onMentionQuery) return;
    return editor.registerUpdateListener(({ editorState }) => {
      editorState.read(() => {
        const query = getMentionQuery(editor);
        if (query === lastQuery.current) return;
        lastQuery.current = query;
        onMentionQuery(query);
      });
    });
  }, [editor, onMentionQuery]);
  return null;
}

/**
 * Sync parent `value` into Lexical:
 * - hydrate non-empty value into an empty editor (ChatOverlay remount / Zustand restore)
 * - clear when parent clears after send
 * - ignore non-empty value while the editor already has text (live typing)
 */
function ExternalValuePlugin({
  value,
  hydratingRef,
}: {
  value: string;
  hydratingRef: MutableRefObject<boolean>;
}) {
  const [editor] = useLexicalComposerContext();
  const cleared = useRef(true);
  useEffect(() => {
    let editorText = "";
    editor.getEditorState().read(() => {
      editorText = $serializeEditorContent();
    });
    const action = externalValueAction({
      value,
      editorText,
      wasCleared: cleared.current,
    });
    if (action === "noop") {
      if (value === "") {
        if (editorText === "") cleared.current = true;
      } else {
        cleared.current = false;
        hydratingRef.current = false;
      }
      return;
    }
    hydratingRef.current = true;
    if (action === "hydrate") {
      cleared.current = false;
      editor.update(
        () => {
          $populateFromPrompt(value);
          $getRoot().selectEnd();
        },
        {
          onUpdate: () => {
            hydratingRef.current = false;
          },
        },
      );
      return;
    }
    editor.update(
      () => {
        $populateFromPrompt("");
        cleared.current = true;
        $getRoot().selectStart();
      },
      {
        onUpdate: () => {
          hydratingRef.current = false;
        },
      },
    );
  }, [editor, value, hydratingRef]);
  return null;
}

function DisabledPlugin({ disabled }: { disabled?: boolean }) {
  const [editor] = useLexicalComposerContext();
  useEffect(() => {
    editor.setEditable(!disabled);
  }, [disabled, editor]);
  return null;
}

function AutoFocusPlugin({ enabled }: { enabled?: boolean }) {
  const [editor] = useLexicalComposerContext();
  useEffect(() => {
    if (!enabled) return;
    editor.focus(undefined, { defaultSelection: "rootEnd" });
  }, [editor, enabled]);
  return null;
}

function KeyDownPlugin({ onKeyDown }: { onKeyDown?: (event: KeyboardEvent) => boolean | void }) {
  const [editor] = useLexicalComposerContext();
  const onKeyDownRef = useRef(onKeyDown);
  onKeyDownRef.current = onKeyDown;
  useEffect(() => {
    return editor.registerCommand(
      KEY_DOWN_COMMAND,
      (event: KeyboardEvent) => onKeyDownRef.current?.(event) === true,
      COMMAND_PRIORITY_LOW,
    );
  }, [editor]);
  return null;
}

function ComposerEditorInner({
  editorRef,
  hydratingRef,
  value,
  onChange,
  onMentionQuery,
  onKeyDown,
  disabled,
  placeholder,
  minRows,
  maxRows,
}: ComposerEditorProps & {
  editorRef: MutableRefObject<LexicalEditor | null>;
  hydratingRef: MutableRefObject<boolean>;
}) {
  const [editor] = useLexicalComposerContext();
  useEffect(() => {
    editorRef.current = editor;
  }, [editor, editorRef]);

  return (
    <div className="composer-editor-root">
      <RichTextPlugin
        contentEditable={
          <ContentEditable
            className="composer-editor"
            aria-placeholder={placeholder ?? ""}
            placeholder={<div className="composer-editor-placeholder">{placeholder}</div>}
            style={{
              minHeight: `${(minRows ?? 2) * 1.5}em`,
              maxHeight: `${(maxRows ?? 7) * 1.5}em`,
            }}
          />
        }
        ErrorBoundary={LexicalErrorBoundary}
      />
      <HistoryPlugin />
      <OnChangePlugin
        onChange={(editorState) => {
          if (hydratingRef.current) return;
          editorState.read(() => {
            onChange($serializeEditorContent());
          });
        }}
      />
      <ExternalValuePlugin value={value} hydratingRef={hydratingRef} />
      <MentionQueryPlugin onMentionQuery={onMentionQuery} />
      <DisabledPlugin disabled={disabled} />
      <AutoFocusPlugin enabled={!disabled} />
      <KeyDownPlugin onKeyDown={onKeyDown} />
    </div>
  );
}

const ComposerEditor = forwardRef<ComposerEditorHandle, ComposerEditorProps>(function ComposerEditor(
  props,
  ref,
) {
  const editorRef = useRef<LexicalEditor | null>(null);
  // Suppress empty OnChange before hydrate effect runs when remounting with a stored draft.
  const hydratingRef = useRef(props.value !== "");
  const { disabled } = props;

  useImperativeHandle(ref, () => ({
    insertMention(path: string) {
      if (!editorRef.current) return;
      $insertMention(editorRef.current, path);
      props.onMentionQuery?.(null);
    },
    focus() {
      editorRef.current?.focus(undefined, { defaultSelection: "rootEnd" });
    },
    blur() {
      editorRef.current?.blur();
    },
    getSerializedPrompt() {
      if (!editorRef.current) return "";
      let text = "";
      editorRef.current.getEditorState().read(() => {
        text = $serializeEditorContent();
      });
      return text.trim();
    },
  }));

  return (
    <LexicalComposer
      initialConfig={{
        namespace: "PantheonComposer",
        theme,
        editable: !disabled,
        nodes: [MentionNode],
        onError(error: Error) {
          console.error("ComposerEditor:", error);
        },
      }}
    >
      <ComposerEditorInner {...props} editorRef={editorRef} hydratingRef={hydratingRef} />
    </LexicalComposer>
  );
});

export default ComposerEditor;
