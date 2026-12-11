# CycleStack

**Count temperature cycles across separately verified days.**

[![GenVM checks](https://github.com/mohammadisina1988-jpg/cycle-stack/actions/workflows/checks.yml/badge.svg)](https://github.com/mohammadisina1988-jpg/cycle-stack/actions/workflows/checks.yml)
[Contract](contracts/cycle_stack.py) · [Direct tests](tests/direct) · [Submission](SUBMISSION.md)

[StudioNet contract](https://explorer-studio.genlayer.com/address/0xfC407eeeFbebd80551ecC1b2dd41dB11b09218f6) · [Proof journal](proofs/studionet.json) · [Hosted deployment](https://github.com/mohammadisina1988-jpg/cycle-stack/actions/runs/48785140136)

CycleStack builds a rainflow range spectrum from an hourly ERA5 temperature series. A deployment fixes the site, first date, and duration. Anyone can append the next day. The contract carries unresolved reversals across writes, so nested excursions and cycles that cross midnight contribute to one continuous spectrum.

```mermaid
flowchart LR
    A[ERA5 hourly temperatures] --> L[Leader fetches and normalizes the next day]
    A --> V[Validators independently fetch and normalize]
    S[Pending reversal and stack] --> L
    S --> V
    L --> C{Exact samples, cycles and state agree}
    V --> C
    C --> N[Store day evidence and new stack]
    N --> F[Flush residual half cycles on the final day]
```

## Evidence and state

Each node independently fetches all 24 UTC hours from Open-Meteo's historical ERA5 API. It checks timestamp order, the unit, the grid cell, and every temperature. Values normalize to signed tenths of a degree Celsius. Subsequent days must use the same grid cell. Equivalence compares the normalized observations, newly counted cycles, and the complete proposed state. Any source disagreement on a normalized temperature rejects equivalence, even if both inputs produce the same cycle count. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) · [GenLayer equivalence](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle)

The accumulator keeps the pending endpoint, its direction, the unresolved reversal stack, and the histogram of counted ranges. A plateau keeps its last hour. On a new reversal, the newest range competes with the preceding range. An enclosed range counts as a full cycle. A range reaching the beginning of the current stack counts as a half cycle. The final append counts the remaining adjacent ranges as half cycles and empties the stack. Hour indices start at zero on the first day. [Cycle-counting reference, ASTM E1049](https://store.astm.org/standards/e1049)

The histogram keys are **ranges**, in tenths of a degree Celsius. Counts are integer half-cycle units. A count of two is one full cycle. The result describes sampled ambient temperatures at the archive grid cell.

| Method | Result |
| --- | --- |
| Constructor `(site, start, days)` | Fix `BER`, `PHX`, or `OSL`, a Gregorian UTC start date, and 1–7 days. |
| `append_day(day)` | Verify and apply the next day. The last day seals the spectrum. |
| `get_day(day)` | Read the source, all samples and cycles emitted by an accepted day. |
| `get_summary()` | Read progress, unresolved points and the cumulative spectrum. |

## StudioNet demonstration

For Berlin on June 1–2, 2024, four unresolved reversals carry forward after day one. Day two resolves a 0.6°C full cycle whose endpoints are both on day one. The completed spectrum also includes a 10.0°C half cycle from hour 12 to hour 27, which crosses the upload boundary.

| Range °C | 0.3 | 0.6 | 0.7 | 6.9 | 7.1 | 10.0 | 10.2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Half-cycle units | 2 | 2 | 1 | 1 | 1 | 1 | 1 |

| Finalized StudioNet transaction | Agree votes |
| --- | ---: |
| [Deploy](https://explorer-studio.genlayer.com/tx/0x334006960f5e12288bdd0647ea9696c2b5d003c73f152d9dc23f88cb485ee86b) | 4/5 |
| [Append June 1](https://explorer-studio.genlayer.com/tx/0xae60dbd8c09b546ea8d42d515bc1e33eb67b62a3230c86fa0458d2893d175664) | 3/5 |
| [Append June 2](https://explorer-studio.genlayer.com/tx/0x1087680060b70d381265c207c9031203419d35a637e2ed305af33e11893e1a6e) | 3/5 |

## Reproduce

```sh
python -m pip install -r requirements-dev.txt
genvm-lint download --version v0.2.16
genvm-lint check contracts/cycle_stack.py
python -m pytest tests/direct -q
npm ci
npm run preflight
npm run verify
```

`npm run verify` reads StudioNet without submitting transactions. It checks the deployed bytecode, finality, votes, day records and spectrum against a separate batch reconstruction. [GenVM lint and seven tests](https://github.com/mohammadisina1988-jpg/cycle-stack/actions/runs/48784787764)
