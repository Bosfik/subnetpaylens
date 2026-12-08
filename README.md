# SubnetPayLens: who actually gets paid on each Bittensor subnet

**Track:** Developer Tools & Infrastructure · **Licence:** MIT · **Runtime:** Python 3 standard library + numpy · **Needs:** nothing else. No API key, no wallet, no SDK.

Project proposal (Checkpoint #1): [PROPOSAL.md](PROPOSAL.md)

## Setup
Needs Python 3.9 or newer and internet access to a public finney RPC endpoint.
```
git clone https://github.com/Bosfik/subnetpaylens.git
cd subnetpaylens
pip install -r requirements.txt    # numpy only
python run.py
```
Then open `output/report.html` in a browser. A saved sample run (block 9,677,981) is already in `output/`, so you can look at the report without running anything.

## Usage
```
python run.py                      # live finney snapshot of every subnet -> output/report.html, subnets.csv/json, operators.csv, badges/ (~6.5 min at 1 req/s)
python run.py --netuid 64 120      # just these subnets (~30 s)
python run.py --from-snapshot output/snapshot_<block>.json   # rebuild offline, byte-for-byte reproducible
python run.py --diff A.json B.json # before/after a mechanism change -> output/diff.md
python run.py --tao-usd 154.33     # optional USD column; the tool never calls a price API
python -m unittest discover tests  # offline tests with known Substrate vectors
```

## The problem
Emission-share dashboards answer "how much does subnet N earn?". They do not answer the questions subnet teams, miners and alpha holders ask next:
1. **How much miner emission goes back to the owner's own keys?** This means the burn UID, or miners run from the owner coldkey.
2. **How many independent operators are paid?** Counted by coldkey, not by UID. One operator with 40 hotkeys is one operator.
3. **Can a newcomer still get in?** Do new coldkeys get paid, and how fast does a new UID recover its registration burn?

**Related tools.** taostats.io shows, per subnet, how many miner UIDs each coldkey holds and the fixed owner/validator/miner emission split. SubnetPayLens weights by pay instead of UID count, separates the owner's keys inside the miner share, turns concentration into one comparable number (effective operators), adds newcomer access and burn break-even, and puts every subnet, and every coldkey across subnets, in one reproducible table. Monitors entered in this hackathon rank emissions, score subnet health or detect weight-copying among validators.

## What it found at finney block 9,677,981 (2026-12-08 14:26 UTC)
From the run saved in `output/` (`run_log.txt`):
- **135 subnets** read in **196 RPC calls** (389 s); 33,439 UIDs; 24,956 hotkeys mapped to coldkeys.
- **Miner emission** is worth **3,362 τ/day** at each subnet's pool price. **12.8% (430 τ/day)** of it goes to the subnet owners' own keys.
- **39 subnets are CAPTURED** (≥50% of miner emission to owner keys), e.g. SN95, SN74, SN130, SN52 and SN47 at 100%, and SN12 at 99%.
- **63 subnets are WINNER-TAKES-ALL** (one coldkey takes ≥50% of the miner pay that leaves the owner). Together they hold **59%** of all external miner pay.
  - On **28 subnets** exactly one coldkey is paid.
  - The median paying subnet pays **6 coldkeys**, but its effective number of operators (1/HHI) is only **1.9**.
- In the median subnet, **97.5% of non-validator UIDs received nothing** in the last epoch.
- **37 subnets are OPEN-DOOR:** new operators (coldkeys with no UID older than 30 days anywhere) take ≥20% of the pay, and a new UID recovers its burn in ≤14 days on average. Examples: SN44 Score (9 new coldkeys paid, 96% of pay), SN28 SayGM (50 new coldkeys, 51%), SN15 ORO (31 new coldkeys, 99%).
- **Across subnets the picture flips** (`operators.csv`): 2,357 coldkeys are paid network-wide, with **53.7 effective operators**; the top 10 coldkeys take 30.9%. 147 coldkeys are paid on two or more subnets (8.9% of pay), and no coldkey is the top earner on more than one subnet. Miner pay looks decentralised for the network as a whole, while each subnet, taken alone, is close to a monopoly.

These are one-epoch snapshots, extrapolated to a day. See *Limits*.

## New in this version
- **Operators across subnets.** `output/operators.csv` and a report section sum the pay that leaves the owners' keys per coldkey over every subnet read: share of all external miner pay, subnets paid, subnets where the coldkey is the top earner, and whether it is a new operator. On every subnet card, purple bars mark coldkeys that are also paid elsewhere ("on N SN").
- **README badges per subnet.** Each full run writes `output/badges/sn<N>.svg`: effective operators and owner-key capture, coloured by the strongest flag (red CAPTURED, amber WINNER-TAKES-ALL, green OPEN-DOOR, blue otherwise). The block number is in the badge's tooltip. A subnet team can embed its own badge:
  ```
  ![SubnetPayLens](https://raw.githubusercontent.com/Bosfik/subnetpaylens/main/output/badges/sn64.svg)
  ```
  The GitHub Action in `.github/workflows/daily-report.yml` refreshes the report and badges on demand; uncomment its `schedule` line to refresh them daily.

## How it works
```
paylens/chain.py     storage keys (twox128 / xxhash64 / Blake2_128Concat), SCALE decoding, ss58, polite JSON-RPC client (1 req/s, endpoint fallback)
paylens/snapshot.py  one finalised block hash pinned for the whole read; batched state_queryStorageAt (500 keys per call)
paylens/metrics.py   pay model + metrics (numpy) + chain-invariant self-checks
paylens/report.py    CSV / JSON / single-file HTML (sortable table, filter, per-subnet cards with inline SVG; no external assets)
run.py               CLI entry point
```
Storage read per subnet: `NetworksAdded`, `SubnetTAO`, `SubnetAlphaIn`, `Burn`, `NetworkRegisteredAt`, `Tempo`, `SubnetworkN`, `ImmunityPeriod`, `MaxAllowedUids`, `SubnetOwner`, `SubnetOwnerHotkey`, `SubnetIdentitiesV3`, `MechanismCountCurrent`, `ValidatorPermit`, `Incentive` (mechanisms 0 and 1), `Emission`, `Dividends`. Per UID: `Keys`, `BlockAtRegistration`. Per hotkey: `Owner`.

**Pay model.**
- A UID is a miner if its Incentive is > 0.
- Its last-epoch Emission has the validator part removed, pro rata to Dividends, with the validator pool estimated from pure validators.
- Pay per day = epoch pay × 7200/(tempo+1).
- τ value = α × SubnetTAO/SubnetAlphaIn at the same block.

**Self-checks printed on every run:**
- subnet count = `TotalNetworks` − root (135 = 136 − 1 ✔)
- all per-UID vectors have equal length (0 failures)
- every Incentive/Dividends vector is u16-normalised (largest deviation 0.68% at block 9,677,981, rounding)

**Verified against a public explorer** (taostats.io subnet pages, read about 8 minutes after block 9,677,981):

| | SubnetPayLens | taostats |
|---|---|---|
| SN64 α price | 0.058061 τ | 0.058061 τ |
| SN64 pool (α in / τ in) | 3,241,419 α / 188,201 τ | 3.24M α / 188.20K τ |
| SN64 owner coldkey | 5FRYKh…UhAyS9 | 5FRYKh…UhAyS9 |
| SN120 α price | 0.038610 τ | 0.038611 τ |
| SN120 pool (α in / τ in) | 1,907,151 α / 73,636 τ | 1.91M α / 73.64K τ |
| SN120 owner coldkey | 5EfNFh…Kqknak | 5EfNFh…Kqknak |
| SN120 registration burn | 0.6704 τ at block 9,677,981 | 0.6303 τ at ~9,678,020; with a 480-block burn half-life, 0.6704 × 0.5^(39/480) = 0.633 |

Internal consistency: SN64 miner pay of 170.92 τ/day ≈ 41% miner share × 7,200 α/day × 0.058061 τ = 171.4 τ/day.

## How it meets the judging criteria
| Criterion (weight) | What SubnetPayLens does |
|---|---|
| Problem relevance (10%) | Incentive capture and miner concentration are the most-argued subnet questions. None of the 7 public Dev-Tools entries (as of 2026-12-08) counts by coldkey or separates the owner's keys. |
| Practical utility & impact (25%) | **Subnet owners:** audit their own mechanism; publish a card to show decentralisation. **Miners:** pick subnets where new coldkeys get paid. **Validators and alpha holders:** spot captured subnets before staking. |
| Technical execution & reliability (25%) | Pinned block hash, batched reads, retries with endpoint fallback, self-checks, offline unit tests on known Substrate vectors, reproducible offline rebuild from the saved snapshot. |
| Originality (10%) | Coldkey-level effective-operator count, owner-key capture, newcomer access and burn break-even in one view, plus a cross-subnet operator view (the same coldkey across all subnets). The public monitors in this hackathon rank emissions or flag consensus anomalies. |
| Developer experience (15%) | One command, no keys, no SDK, no install beyond numpy. Output is CSV/JSON for scripts plus one self-contained HTML file. `--netuid` gives a 30-second check. |
| Interoperability & extensibility (15%) | An SVG badge per subnet for READMEs and governance posts; JSON schema per subnet; `operators.csv` per coldkey; `--diff` for before/after; `--rpc` for any finney HTTP endpoint (archive nodes give historical blocks); a GitHub Action (`.github/workflows/daily-report.yml`) refreshes the public report and badges on demand or, with one line uncommented, daily. Metrics are plain functions over a snapshot dict, so new ones are a few lines. |

## Limits (read before quoting a number)
- **One epoch, extrapolated to a day.** Run daily (the Action can do this) and compare with `--diff` before drawing conclusions about a subnet.
- **Coldkeys are not people.** Several coldkeys of one operator cannot be linked from chain data, so concentration is a lower bound. An operator who moves to a fresh coldkey counts as a newcomer.
- **Owner-key emission.** Under current rules it is mostly burned or recycled, so CAPTURED often means "the owner chose not to pay miners this epoch", not theft.
- **Prices.** τ values use each subnet's pool price; thin pools move fast. USD appears only if you pass a price.
- **Mechanisms.** Mechanisms 0 and 1 are read; subnets with more mechanisms are rare (the field is read and shown).

## Provenance
All code in this repository was written during the hackathon period (the hackathon opened on 2026-11-27). Dependencies: the Python standard library and numpy.
