"""Review static source as plain text. Never render plugin markup."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from smanp.storage.inspection import CodeBlock
from smanp.storage.review import PRIVACY, export_review


def review_code(parent, items, *, export=None):
    sections = []
    for item in items:
        if isinstance(item, CodeBlock):
            sections.append(
                f"{item.role} {' / '.join(item.location)}\n{item.digest}\n{item.text}"
            )
        else:
            sections.append(
                f"{item.manifest['id']} {item.manifest['version']}\n{item.digest}"
            )
            sections.extend("Used by " + " / ".join(use) for use in item.uses)
            for name, content in item.files.items():
                sections.append(
                    f"{name}\n{content.decode('utf-8', errors='backslashreplace')}"
                )
    dialog = QMessageBox(parent)
    dialog.setWindowTitle("Review decision code")
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.setText(
        "Review the code under Show Details. It can run with your account's permissions. Approve all listed code for this decision only if you trust it."
    )
    dialog.setDetailedText("\n\n".join(sections))
    action = None
    if export:
        action = dialog.addButton(
            "Review with an AI agent…", QMessageBox.ButtonRole.ActionRole
        )
    approve = dialog.addButton("Approve all", QMessageBox.ButtonRole.AcceptRole)
    cancel = dialog.addButton(QMessageBox.StandardButton.Cancel)
    dialog.setDefaultButton(cancel)
    dialog.setEscapeButton(cancel)
    dialog.exec()
    if action is not None and dialog.clickedButton() == action:
        export()
        return False
    return dialog.clickedButton() == approve


def export_dialog(parent, path, store, snapshot=None):
    """Export a saved decision and leave the active workspace untouched."""
    if (
        QMessageBox.question(
            parent,
            "Export private decision data?",
            PRIVACY + " Export the saved model and its source to a new folder?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        != QMessageBox.StandardButton.Yes
    ):
        return
    destination, _ = QFileDialog.getSaveFileName(
        parent,
        "Name a new review folder",
        str(path.with_name(path.stem + "-review")),
        options=QFileDialog.Option.DontConfirmOverwrite,
    )
    if not destination:
        return
    try:
        folder = export_review(path, destination, store=store, expected=snapshot)
        prompt = (folder / "REVIEW.txt").read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        QMessageBox.warning(parent, "Review export failed", str(exc))
        return
    if (
        QMessageBox.question(
            parent,
            "Review exported",
            "Read REVIEW.txt in the new folder. No code was approved. "
            "Copy the prompt, including private paths and digests, to the clipboard?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        == QMessageBox.StandardButton.Yes
    ):
        QApplication.clipboard().setText(prompt)
