import { Box, Button, FormControl, FormLabel, Input, Modal, ModalClose, ModalDialog, Typography } from "@mui/joy";
import { useEffect, useId, useRef, useState } from "react";

export default function NameDialog({
  open,
  title,
  label = "Name",
  confirmLabel = "Save",
  initialValue = "",
  busy = false,
  onClose,
  onSubmit,
}: {
  open: boolean;
  title: string;
  label?: string;
  confirmLabel?: string;
  initialValue?: string;
  busy?: boolean;
  onClose: () => void;
  onSubmit: (value: string) => void;
}) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(initialValue);

  useEffect(() => {
    if (!open) return;
    setValue(initialValue);
    const frame = window.requestAnimationFrame(() => {
      inputRef.current?.focus();
      inputRef.current?.select();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [open, initialValue]);

  const submit = () => {
    if (busy) return;
    onSubmit(value);
  };

  return (
    <Modal
      open={open}
      onClose={(_event, reason) => {
        if (busy && reason === "backdropClick") return;
        onClose();
      }}
    >
      <ModalDialog
        variant="outlined"
        sx={{
          bgcolor: "#0f1115",
          borderColor: "rgba(255,255,255,0.1)",
          maxWidth: 400,
          width: "min(400px, calc(100vw - 32px))",
        }}
      >
        <ModalClose disabled={busy} />
        <Typography level="title-md" sx={{ pr: 3 }}>{title}</Typography>
        <FormControl sx={{ mt: 1.5 }}>
          <FormLabel htmlFor={inputId}>{label}</FormLabel>
          <Input
            id={inputId}
            size="sm"
            value={value}
            disabled={busy}
            slotProps={{ input: { ref: inputRef } }}
            onChange={(event) => setValue(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                submit();
              }
            }}
          />
        </FormControl>
        <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end", mt: 2 }}>
          <Button size="sm" variant="plain" color="neutral" disabled={busy} onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" variant="solid" loading={busy} onClick={submit}>
            {confirmLabel}
          </Button>
        </Box>
      </ModalDialog>
    </Modal>
  );
}
