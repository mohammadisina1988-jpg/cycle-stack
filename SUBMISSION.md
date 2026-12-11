# CycleStack

**Category** · Intelligent Contracts

CycleStack is a streaming rainflow counter for independently verified hourly temperature data. Each deployment sets a site and date window. Anyone can append the next UTC day. Unresolved turning points survive transaction boundaries, and the final write flushes the remaining half cycles into an onchain range spectrum.

The leader and every validator independently fetch the ERA5 records and check the grid, units, timestamps and all 24 temperature readings. Each node recomputes that day's cycles and new accumulator. The exact comparison covers the evidence and the entire transition. A separate replay reconstructs the extrema from both full prefixes and verifies the per-day cycle records and final spectrum.

The StudioNet deployment and both Berlin appends finalized. The second day's temperatures close a 0.6°C full cycle with both endpoints on the first day. The final spectrum includes a 10.0°C half cycle crossing the day boundary.

[Source and method](README.md) · [StudioNet contract](https://explorer-studio.genlayer.com/address/0xfC407eeeFbebd80551ecC1b2dd41dB11b09218f6) · [Final append](https://explorer-studio.genlayer.com/tx/0x1087680060b70d381265c207c9031203419d35a637e2ed305af33e11893e1a6e) · [Proof journal](proofs/studionet.json)
