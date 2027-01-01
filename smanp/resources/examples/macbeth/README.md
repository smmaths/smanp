# MACBETH

Open [src/macbeth/scale.py](src/macbeth/scale.py) for the linear programs: category bounds, feasibility, and the representative scale. [src/macbeth/method.py](src/macbeth/method.py) `Macbeth.prioritize` calls that solver and returns the scores. SMAnp normalizes them.

The worked case is A over B weak, B over C weak, A over C strong. An extreme A–B with a weak A–C is inconsistent.

The editor is [src/macbeth/ui.py](src/macbeth/ui.py). The browser module is [src/macbeth/survey.js](src/macbeth/survey.js). Consistency analysis is [src/macbeth/analysis.py](src/macbeth/analysis.py).

This example uses fixed category intervals. For ranks L through H, the gap is
at least L − 1 + 0.000001 and at most H, with no upper bound for H = 6.
Equal pairs have gap zero. Minimize the largest nonnegative score, which
anchors the worst option at zero. On that optimal face, find each score's
range and minimize total absolute distance to the range midpoints jointly.
Check the resulting gaps to 0.00000001 before normalization. All ties give equal weights.

In the worked case the minimum A–C span is 3.000001. With C at zero, B
ranges from 1.000001 to 2. Its midpoint is 1.5000005, giving normalized
weights 2/3, 1/3 and 0. In the conflicting case A–B alone exceeds 5
while A–C cannot exceed 2 and B is above C.
