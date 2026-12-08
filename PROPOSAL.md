# SubnetPayLens - Checkpoint 1 proposal

2026 Bittensor Global Hackathon, Developer Tools & Infrastructure track

Project name: SubnetPayLens

Short description: a CLI that reads finney directly and shows, per subnet, where the miner emission goes: how much ends up on the owner's own keys, how many coldkeys really get paid, how much goes to new operators, and how many days a new miner needs to earn back the registration burn. One command, no API keys, outputs a static HTML report and CSV.

## Problem

Subnet owners tune their incentive mechanisms without a good view of the result. Emission dashboards show how much each subnet earns, but not where the miner half ends up. I couldn't find a tool that answers these:

- How much of my miner emission goes back to my own keys (burn UID or owner coldkey)?
- How many separate operators get paid, counted by coldkey instead of UID?
- Can a new miner still get in, or are the paid slots held by the same people?

Miners and stakers have the same questions before they pay a registration burn or buy alpha.

## Proposed solution

A read-only CLI plus a static report.

1. Chain reader: batched `state_queryStorageAt` calls to the public finney RPC at 1 request/s, no SDK or API key. Reads Incentive (mechanisms 0 and 1), Emission, Dividends, Keys, Owner (hotkey to coldkey), BlockAtRegistration, Burn, ImmunityPeriod, pool reserves and identities for all subnets.
2. Pay model: per UID, take the miner emission for the epoch and remove the validator part. Per day = epoch pay × 7200/(tempo+1). TAO value uses the subnet's own pool price (SubnetTAO/SubnetAlphaIn).
3. Metrics per subnet:
   - % of miner emission going to owner keys
   - paid coldkeys and effective number of operators (1/HHI)
   - top-1 and top-5 coldkey share, UIDs held by the top coldkey
   - newcomer share (pay to operators whose first UID is under 30 days old)
   - share of UIDs with zero pay
   - break-even days for a new UID (registration burn vs. what new UIDs earn)
   - flags: CAPTURED, WINNER-TAKES-ALL, OPEN-DOOR
4. Outputs:
   - `subnets.csv` and `subnets.json`
   - one sortable `report.html`
   - a card per subnet (`--netuid N`) that teams can link from governance posts or a README badge
   - `--diff` to compare two saved snapshots, e.g. before/after a mechanism change

## Technical architecture

- `paylens/chain.py`: storage key hashing (twox128/xxhash64, Blake2_128Concat), SCALE decoding, ss58, and an RPC client with rate limiting and endpoint fallback.
- `paylens/snapshot.py`: reads the whole network at one finalized block hash, so all numbers come from the same block and can be reproduced.
- `paylens/metrics.py`: pay model and metrics (numpy).
- `paylens/report.py`: CSV, JSON and HTML output.
- `run.py`: entry point.
- Python standard library + numpy. A full run of all 135 subnets takes about 6-7 minutes on a laptop (2026-12-08: 196 RPC calls, 387 s).

## Bittensor integration plan

- Reads live finney state directly.
- Sanity checks on every run: subnet count = `TotalNetworks` minus root, per-UID vectors all the same length.
- Every report has the block number and hash on it, so anyone can rerun at that block on an archive node and get the same numbers.
- Later: a testnet mode so owners can preview a new mechanism before mainnet.

## Initial roadmap

- Checkpoint 2 (by 22 Dec 2026): working mainnet prototype for all subnets, HTML report with per-subnet cards, README with method and limits.
- Final (by 12 Jan 2027): `--diff` for before/after mechanism changes, a validator view (dividend concentration), a GitHub Action template that publishes a subnet's card daily, and a demo video.
