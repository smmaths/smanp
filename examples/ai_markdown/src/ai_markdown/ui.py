"""Markdown field, stale status, and a copied agent prompt."""

from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from smanp.plugin.ui import Editor

from .method import markdown_hash


class MarkdownEditor(Editor):
    def build(self):
        layout = QVBoxLayout(self)
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        self.text = QPlainTextEdit(self)
        self.text.textChanged.connect(self._changed)
        self.prompt = QPushButton("Give a prompt to update the priorities", self)
        self.prompt.clicked.connect(self._copy_prompt)
        layout.addWidget(self.status)
        layout.addWidget(self.text)
        layout.addWidget(self.prompt)
        all_stale = QPushButton("Copy prompt for all stale judgments", self)
        all_stale.clicked.connect(lambda: self._copy_prompt(True))
        layout.addWidget(all_stale)

    def load(self, payload):
        payload = payload if isinstance(payload, dict) else {"markdown": payload or ""}
        self._payload = dict(payload)
        self.text.setPlainText(str(payload.get("markdown") or ""))
        self._refresh_status()

    def _refresh_status(self):
        markdown = self.text.toPlainText()
        scores = self._payload.get("scores") if isinstance(self._payload, dict) else None
        scores_for = self._payload.get("scores_for") if isinstance(self._payload, dict) else None
        if not markdown.strip():
            self.status.setText("Enter markdown. Scores stay equal until an agent stores them.")
        elif not scores:
            self.status.setText("This markdown still needs to be evaluated by an AI agent.")
        elif set(scores) != set(self.ctx.option_ids):
            self.status.setText("Options changed. Generate a new set of scores.")
        elif scores_for != markdown_hash(markdown):
            self.status.setText("The markdown changed after the stored scores. Those scores stay in place and are out of date.")
        else:
            self.status.setText("Stored scores match the current markdown.")

    def _changed(self):
        payload = dict(self._payload or {})
        payload["markdown"] = self.text.toPlainText()
        self._payload = payload
        self._refresh_status()
        self.commit(payload)

    def _copy_prompt(self, all_stale=False):
        from PySide6.QtWidgets import QApplication

        try:
            text = self.agent_prompt(all_stale=all_stale)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        QApplication.clipboard().setText(text)
