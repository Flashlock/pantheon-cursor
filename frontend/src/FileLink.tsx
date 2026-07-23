import { File } from "lucide-react";
import { fileLabel } from "./mentions";

export default function FileLink({
  path,
  label,
  onOpen,
}: {
  path: string;
  label?: string;
  onOpen: (path: string) => void;
}) {
  const name = label ?? fileLabel(path);
  return (
    <button
      type="button"
      className="file-link"
      title={path}
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        onOpen(path);
      }}
    >
      <File size={12} aria-hidden />
      <span>{name}</span>
    </button>
  );
}
