import os

# Prefer offscreen for UI tests
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
