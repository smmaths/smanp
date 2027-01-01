# AI Markdown Prioritizer

Open [src/ai_markdown/method.py](src/ai_markdown/method.py). The payload is one markdown document plus optional stored scores. `prioritize()` returns the stored scores when they exist, otherwise equal scores. It never calls a model.

If the markdown changes after scores were stored, the old scores stay in place. The editor marks them out of date. Survey participants return markdown only.
