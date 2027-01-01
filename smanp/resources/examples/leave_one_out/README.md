# Leave-One-Out

Open [src/leave_one_out/analysis.py](src/leave_one_out/analysis.py). `LeaveOneOut.run` removes one positively weighted view point at a time, keeps the remaining weights in proportion, and reruns the same synthesis path as the Synthesis stage.

The heat map in [src/leave_one_out/ui.py](src/leave_one_out/ui.py) only draws the JSON result.

With Goal → X, Y, Z and equal view-point weights, removing Ann changes the winner from X to Y. The largest absolute change is 13/120 and Kendall tau-b is −1/3.
