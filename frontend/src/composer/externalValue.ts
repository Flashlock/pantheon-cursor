/** Decide how ComposerEditor should apply an external `value` prop to Lexical. */

export type ExternalValueAction = "hydrate" | "clear" | "noop";

export function externalValueAction(options: {
  value: string;
  editorText: string;
  wasCleared: boolean;
}): ExternalValueAction {
  const { value, editorText, wasCleared } = options;
  if (value === "") {
    if (wasCleared || editorText === "") return "noop";
    return "clear";
  }
  // Restore stored draft into a fresh/empty editor; never fight live typing.
  if (editorText === "") return "hydrate";
  return "noop";
}
