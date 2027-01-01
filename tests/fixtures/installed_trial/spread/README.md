In src/spread/analysis.py, Summary.run subtracts the lowest local priority from the highest. Priorities 0.2 and 0.8 give 0.6. A tie gives zero. Empty priorities give null.
