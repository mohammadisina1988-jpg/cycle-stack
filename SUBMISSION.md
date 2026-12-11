# CycleStack

**Category** · Intelligent Contracts

CycleStack is a streaming rainflow counter for independently verified hourly temperature data. Each deployment sets a site and date window. Anyone can append the next UTC day. Unresolved turning points survive transaction boundaries, and the final write flushes the remaining half cycles into an onchain range spectrum.

The leader and every validator independently fetch the ERA5 records and check the grid, units, timestamps and all 24 temperature readings. Each node recomputes that day's cycles and new accumulator. The exact comparison covers the evidence and the entire transition. A separate replay reconstructs the extrema from both full prefixes and verifies the per-day cycle records and final spectrum.

In the Berlin example, the second day's temperatures close a 0.6°C full cycle with both endpoints on the first day. The final spectrum includes a 10.0°C half cycle crossing the day boundary. [Source and method](README.md)
