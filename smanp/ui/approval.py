"""Review static source as plain text. Never render plugin markup."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from smanp.storage.inspection import CodeBlock


def review_code(parent, items):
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
    approve = dialog.addButton("Approve all", QMessageBox.ButtonRole.AcceptRole)
    cancel = dialog.addButton(QMessageBox.StandardButton.Cancel)
    dialog.setDefaultButton(cancel)
    dialog.setEscapeButton(cancel)
    dialog.exec()
    return dialog.clickedButton() == approve
