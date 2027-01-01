# AI Markdown Prioritizer

Open [src/ai_markdown/method.py](src/ai_markdown/method.py). The payload is one markdown document plus optional stored scores. `prioritize()` returns the stored scores when they exist, otherwise equal scores. It never calls a model.

If the markdown changes after scores were stored, the old scores stay in place. The editor marks them out of date. Survey participants return markdown only.

Version 1.1.0 declares get-markdown and set-scores through the public operation SDK. Use either prompt button with an agent that can run the SMAnp CLI. The generated commands read the current input and submit raw scores by option ID with a matching revision. A dirty desktop window keeps the update in memory until you save.
