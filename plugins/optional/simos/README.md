# Revised Simos

Open [src/simos/method.py](src/simos/method.py). Ranks are stored best first. The calculation reverses ranks and white cards, then applies Figueira and Roy.

For A, then B and C tied, then D, one white card between A and the tied pair, and z = 4, the weights are 4/9, 2/9, 2/9, 1/9.

[src/simos/ui.py](src/simos/ui.py) is the card editor. [src/simos/survey.js](src/simos/survey.js) asks the same payload in the browser. [src/simos/analysis.py](src/simos/analysis.py) sweeps z.

Version 1.0.1 keeps each viewpoint's stored ratio within its own sweep. A single tied rank gives equal priorities and no ratio scenarios. When removing an interior rank leaves two formerly nonadjacent groups, enter the new white-card count before saving the revised judgment.
