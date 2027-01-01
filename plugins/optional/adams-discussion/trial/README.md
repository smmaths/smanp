# Morning commute

Open Morning commute.smanp. It embeds the standalone plugin. The five numbered requests and responses match the original viewpoints in this order.

| Viewpoint | Bicycle | Express train | Electric car | Local bus |
| --- | ---: | ---: | ---: | ---: |
| 1. Maya | 100 | 40 | 0 | 20 |
| 2. Elliot | 10 | 95 | 5 | 0 |
| 3. Jordan | 0 | 0 | 95 | 0 |
| 4. Sam | 0 | 0 | 0 | 95 |
| 5. Riley | 85 | 90 | 75 | 60 |

These are the raw AI judgments. Divide each row by its sum to obtain the priorities in SMAnp. The model context explains each assessment.

To recreate the example in a new folder from the parent source directory, review the code first. Run `python -B demo.py OUTPUT` and then `python -B score_demo.py OUTPUT` with SMAnp installed. These scripts use disposable profiles. Run the second script only on this unmodified, locally generated example. It replays the scores above for the new option IDs. Never reuse them for changed inputs.

The saved model in this folder can be edited. The ZIP in the build folder retains the original for comparison. The score files are examples, so keep them unchanged if you want to try stale-reply rejection.
