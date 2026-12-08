# SubnetPayLens: Checkpoint #1 project proposal

2026 Bittensor Global Hackathon · Track: **Bittensor Developer Tools & Infrastructure**

**Project name:** SubnetPayLens

**Project description:**
SubnetPayLens shows who actually gets paid on every Bittensor subnet, read straight from finney: owner-key capture, coldkey concentration, newcomer share and a new miner's break-even days. One command, no API keys, static HTML report and CSV.

## Problem
Subnet owners tune incentive mechanisms blind. Emission-share dashboards show how much each subnet earns, not where the miner half of that emission ends up. Three questions have no tool today:
- How much of my miner emission goes back to my own keys (burn UID or owner coldkey)?
- How many independent operators, counted by coldkey and not by UID, are actually being paid?
- Can a new miner still get in, or are the paid slots locked by incumbents?

Miners and investors ask the same questions before spending a registration burn or buying alpha.

## Proposed solution
A read-only command-line tool and static report:
1. **Chain reader.** Batched `state_queryStorageAt` against public finney RPC at 1 request/second, with no SDK and no API key. It reads Incentive (mechanisms 0 and 1), Emission, Dividends, Keys, Owner (hotkey→coldkey), BlockAtRegistration, Burn, ImmunityPeriod, pool reserves and identities for all subnets.
2. **Pay model.** Per UID, miner emission per epoch has the validator part removed. Pay per day = epoch pay × 7200/(tempo+1). TAO value uses the subnet's own pool price (SubnetTAO/SubnetAlphaIn).
3. **Metrics per subnet:**
   - owner-key capture %
   - paid coldkeys and the effective number of operators (1/HHI)
   - top-1 and top-5 coldkey share
   - UIDs per top coldkey
   - newcomer share (pay to operators whose first UID is less than 30 days old)
   - zero-pay UID share
   - median paid UID TAO/day against the registration burn (break-even days)
   - flags: CAPTURED, WINNER-TAKES-ALL, OPEN-DOOR
4. **Outputs:**
   - `subnets.csv` and `subnets.json`
   - a sortable single-file `report.html`
   - a per-subnet "report card" (`--netuid N`) that subnet teams can attach to governance posts or README badges
   - a `--diff` mode that compares two saved snapshots, to see a mechanism change's effect

## Technical architecture
- `paylens/chain.py`: storage-key hashing (twox128/xxhash64, Blake2_128Concat), SCALE decoding, ss58 encoding, and a polite RPC client with endpoint fallback.
- `paylens/snapshot.py`: a full-network snapshot pinned to one finalized block hash, so every number is consistent and reproducible.
- `paylens/metrics.py`: the pay model and metrics, numpy only.
- `paylens/report.py`: CSV, JSON and static HTML writers.
- `run.py`: the single entry point.
- Python 3 standard library + numpy. Runs on any laptop in about 6–7 minutes for all 135 subnets (measured on 2026-12-08: 196 RPC calls, 387 s).

## Bittensor integration plan
- Reads live finney state directly.
- Self-checks against chain-level invariants: subnet count equals `TotalNetworks` minus root, and per-UID vectors have equal lengths.
- Every report is stamped with the block number and hash, so anyone can re-run at the same block on an archive node and get the same numbers.
- Planned: an optional testnet mode for owners to preview a new mechanism before mainnet.

## Initial roadmap
- **Checkpoint #2 (by 22 Dec 2026):** working prototype on mainnet for all subnets, HTML report and per-subnet cards, README with method and limits.
- **Final (by 12 Jan 2027):** `--diff` mode for before/after mechanism changes, a validator-side view (dividend concentration), a GitHub Action template that publishes a subnet's card daily, and a demo video.
