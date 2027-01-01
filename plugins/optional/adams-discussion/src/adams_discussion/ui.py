"""A shared questionnaire, individual responses, and a reviewed JSON handoff."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)
from smanp.plugin import Incomplete, Invalid
from smanp.plugin.ui import Editor

from .harness import read_reply, request
from .method import Settings


def label(text):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    return widget


class DiscussionEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        configure = QPushButton("Edit shared prompt and questions…")
        configure.clicked.connect(self.configure)
        layout.addWidget(configure)
        layout.addWidget(label("Answers for this viewpoint"))
        self.fields = {}
        for question in self.ctx.settings.items:
            layout.addWidget(label(question))
            field = QPlainTextEdit()
            field.setAccessibleName(question)
            field.setMaximumHeight(85)
            field.setPlaceholderText("Write your answer here…")
            field.textChanged.connect(self.save_answer)
            self.fields[question] = field
            layout.addWidget(field)

        self.status = label("")
        layout.addWidget(self.status)
        layout.addWidget(
            label(
                "Copying shares this viewpoint’s answers, the shared prompt and option details with your clipboard. Review before sending to an external AI."
            )
        )
        layout.addWidget(
            label(
                "For an AI with SMAnp CLI access, copy an update prompt. It can write scores directly."
            )
        )
        commands = QHBoxLayout()
        self.single = QPushButton("Update this viewpoint")
        self.single.clicked.connect(lambda: self.copy_command(False))
        batch = QPushButton("Update all outdated")
        batch.clicked.connect(lambda: self.copy_command(True))
        commands.addWidget(self.single)
        commands.addWidget(batch)
        layout.addLayout(commands)
        layout.addWidget(label("Manual JSON exchange"))
        actions = QHBoxLayout()
        self.copy_button = QPushButton("Copy AI request")
        self.copy_button.clicked.connect(self.copy_request)
        self.reply_button = QPushButton("Review AI reply…")
        self.reply_button.clicked.connect(self.review_reply)
        actions.addWidget(self.copy_button)
        actions.addWidget(self.reply_button)
        layout.addLayout(actions)

    def load(self, payload):
        self.payload = payload or {"answers": {}}
        for question, field in self.fields.items():
            field.blockSignals(True)
            field.setPlainText(self.payload["answers"].get(question, ""))
            field.blockSignals(False)
        self.refresh_status()

    def refresh_status(self):
        preview = self.preview(self.payload)
        ready = preview.status == "ready"
        if ready:
            text = "Current priorities" + self.summary(preview.priorities)
        else:
            text = preview.diagnostics[0].message + " Equal weights are provisional."
        self.status.setText(text)
        complete = all(field.toPlainText().strip() for field in self.fields.values())
        self.single.setEnabled(complete)
        self.copy_button.setEnabled(complete)
        self.reply_button.setEnabled(complete)

    def summary(self, weights):
        return "".join(
            f"\n{option.name}  {weights[option.id]:.1%}" for option in self.ctx.options
        )

    def save_answer(self):
        answers = dict(self.payload["answers"])
        answers.update({q: f.toPlainText() for q, f in self.fields.items()})
        updated = {**self.payload, "answers": answers}
        if self.commit(updated):
            self.payload = updated
            self.refresh_status()

    def configure(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Shared discussion settings")
        dialog.resize(540, 460)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            label(
                "Applies to every viewpoint in this comparison. Changes require fresh AI scores. Answers are matched by exact question text. Removed answers remain in the model but are excluded from requests."
            )
        )
        layout.addWidget(label("Context for the AI"))
        prompt = QPlainTextEdit(self.ctx.settings.prompt)
        layout.addWidget(prompt)
        layout.addWidget(label("Questions, one per line"))
        questions = QPlainTextEdit(self.ctx.settings.questions)
        layout.addWidget(questions)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        layout.addWidget(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        while dialog.exec():
            try:
                settings = Settings(prompt.toPlainText(), questions.toPlainText())
                self.commit_settings(settings)
                return
            except Invalid as exc:
                QMessageBox.warning(self, "Check shared settings", str(exc))

    def copy_command(self, all_stale):
        try:
            text = self.agent_prompt(all_stale=all_stale)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if "plugin invoke" not in text:
            self.status.setText(text)
            return
        QApplication.clipboard().setText(text)
        self.status.setText(
            "CLI prompt copied. Give it to an AI with access to this model."
        )

    def copy_request(self):
        try:
            text = request(self.ctx, self.payload["answers"])
        except Incomplete as exc:
            self.status.setText(str(exc))
            return
        QApplication.clipboard().setText(text)
        self.refresh_status()
        self.status.setText(
            "Request copied. Paste it into your AI harness.\n" + self.status.text()
        )

    def review_reply(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Review AI scores")
        dialog.resize(480, 400)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            label(
                "Paste the JSON from the AI. Check the resulting priorities before applying."
            )
        )
        reply = QPlainTextEdit()
        layout.addWidget(reply)
        status = label("")
        layout.addWidget(status)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        apply = buttons.button(QDialogButtonBox.StandardButton.Ok)
        apply.setText("Apply scores")
        apply.setEnabled(False)
        layout.addWidget(buttons)

        def candidate():
            answers = self.payload["answers"]
            result = read_reply(self.ctx, answers, reply.toPlainText())
            return {"answers": answers, "result": result}

        def preview():
            apply.setEnabled(False)
            try:
                priorities = self.preview(candidate()).priorities
            except (ValueError, Incomplete, RecursionError) as exc:
                status.setText(str(exc))
                return
            status.setText("Proposed priorities" + self.summary(priorities))
            apply.setEnabled(True)

        reply.textChanged.connect(preview)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec():
            updated = candidate()
            if self.commit(updated):
                self.payload = updated
                self.refresh_status()
