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
Then open `output/report.html` in a browser. A saved sample run (block 9,677,704) is already in `output/`, so you can look at the report without running anything.

## Usage
```
python run.py                      # live finney snapshot of every subnet -> output/report.html, subnets.csv, subnets.json (~6.5 min at 1 req/s)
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

## What it found at finney block 9,677,704 (2026-12-08 13:31 UTC)
From the run saved in `output/`:
- **135 subnets** read in **196 RPC calls**; 33,434 UIDs; 24,945 hotkeys mapped to coldkeys.
- **Miner emission** is worth **3,351 τ/day** at each subnet's pool price. **12.9% (433 τ/day)** of it goes to the subnet owners' own keys.
- **40 subnets are CAPTURED** (≥50% of miner emission to owner keys), e.g. SN95, SN74, SN130, SN52 and SN47 at 100%, and SN82 at 98%.
- **61 subnets are WINNER-TAKES-ALL** (one coldkey takes ≥50% of the miner pay that leaves the owner). Together they hold **57%** of all external miner pay.
  - On **29 subnets** exactly one coldkey is paid.
  - The median subnet pays **4 coldkeys**, and its effective number of operators (1/HHI) is **2.0**.
- In the median subnet, **97.6% of non-validator UIDs received nothing** in the last epoch.
- **37 subnets are OPEN-DOOR:** new operators (coldkeys with no UID older than 30 days anywhere) take ≥20% of the pay, and a new UID recovers its burn in ≤14 days on average. Examples: SN44 Score (9 new coldkeys paid, 95% of pay), SN28 SayGM (49 new coldkeys, 54%), SN15 ORO (31 new coldkeys, 99%).

These are one-epoch snapshots, extrapolated to a day. See *Limits*.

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
- every Incentive/Dividends vector is u16-normalised (largest deviation 1.12%, rounding)

**Verified against a published source.** Alpha prices for SN64 (0.058073 τ) and SN120 (0.038649 τ) match taostats.io (0.0581 and 0.0386) on the same day. Internal consistency: SN64 miner pay of 170.96 τ/day ≈ 41% miner share × 7,200 α/day × 0.058073 τ = 171.4 τ/day.

## How it meets the judging criteria
| Criterion (weight) | What SubnetPayLens does |
|---|---|
| Problem relevance (10%) | Incentive capture and miner concentration are the most-argued subnet questions. None of the 7 public Dev-Tools entries (as of 2026-12-08) counts by coldkey or separates the owner's keys. |
| Practical utility & impact (25%) | **Subnet owners:** audit their own mechanism; publish a card to show decentralisation. **Miners:** pick subnets where new coldkeys get paid. **Validators and alpha holders:** spot captured subnets before staking. |
| Technical execution & reliability (25%) | Pinned block hash, batched reads, retries with endpoint fallback, self-checks, offline unit tests on known Substrate vectors, reproducible offline rebuild from the saved snapshot. |
| Originality (10%) | Coldkey-level effective-operator count, owner-key capture, newcomer access and burn break-even in one view. The public monitors in this hackathon rank emissions or flag consensus anomalies. |
| Developer experience (15%) | One command, no keys, no SDK, no install beyond numpy. Output is CSV/JSON for scripts plus one self-contained HTML file. `--netuid` gives a 30-second check. |
| Interoperability & extensibility (15%) | JSON schema per subnet; `--diff` for before/after; `--rpc` for any finney HTTP endpoint (archive nodes give historical blocks); an optional GitHub Action (`.github/workflows/daily-report.yml`) refreshes a public report daily. Metrics are plain functions over a snapshot dict, so new ones are a few lines. |

## Limits (read before quoting a number)
- **One epoch, extrapolated to a day.** Run daily (the Action does) and compare with `--diff` before drawing conclusions about a subnet.
- **Coldkeys are not people.** Several coldkeys of one operator cannot be linked from chain data, so concentration is a lower bound. An operator who moves to a fresh coldkey counts as a newcomer.
- **Owner-key emission.** Under current rules it is mostly burned or recycled, so CAPTURED often means "the owner chose not to pay miners this epoch", not theft.
- **Prices.** τ values use each subnet's pool price; thin pools move fast. USD appears only if you pass a price.
- **Mechanisms.** Mechanisms 0 and 1 are read; subnets with more mechanisms are rare (the field is read and shown).

## Provenance
All code in this repository was written during the hackathon period (the hackathon opened on 2026-11-27). Dependencies: the Python standard library and numpy.
