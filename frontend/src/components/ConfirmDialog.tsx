import { Box, Button, Modal, ModalClose, ModalDialog, Typography } from "@mui/joy";

export default function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Confirm",
  danger = false,
  busy = false,
  onClose,
  onConfirm,
}: {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  danger?: boolean;
  busy?: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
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
        role="alertdialog"
        sx={{
          bgcolor: "#0f1115",
          borderColor: "rgba(255,255,255,0.1)",
          maxWidth: 400,
          width: "min(400px, calc(100vw - 32px))",
        }}
      >
        <ModalClose disabled={busy} />
        <Typography level="title-md" sx={{ pr: 3 }}>{title}</Typography>
        <Typography level="body-sm" sx={{ mt: 1, color: "neutral.300" }}>{message}</Typography>
        <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end", mt: 2 }}>
          <Button size="sm" variant="plain" color="neutral" disabled={busy} onClick={onClose}>
            Cancel
          </Button>
          <Button
            size="sm"
            variant="solid"
            color={danger ? "danger" : "primary"}
            loading={busy}
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </Box>
      </ModalDialog>
    </Modal>
  );
}
