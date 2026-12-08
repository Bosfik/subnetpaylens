# SubnetPayLens

Small CLI that reads Bittensor's finney chain directly and works out, for every subnet, who the miner emission goes to: the subnet owner's own keys, one big operator, or a spread of miners (including new ones).

No API key, no bittensor SDK, no wallet. Python 3.9+ and numpy.

Built for the 2026 Bittensor hackathon, Developer Tools & Infrastructure track. Checkpoint 1 proposal: [PROPOSAL.md](PROPOSAL.md)

Report from the last full run: https://bosfik.github.io/subnetpaylens/output/report.html

Demo video (1.5 min): https://youtu.be/rsBkNVn7W70

## Quick start

```
git clone https://github.com/Bosfik/subnetpaylens.git
cd subnetpaylens
pip install -r requirements.txt
python run.py
```

Then open `output/report.html`. A full run is about 200 RPC calls and takes 6-7 min, because it sticks to 1 request/s on the public endpoint. There's already a saved run in `output/` if you just want to look at the report.

Other options:

```
python run.py --netuid 64 120            # only these subnets, ~30 s
python run.py --from-snapshot output/snapshot_<block>.json   # rebuild offline from a saved snapshot
python run.py --diff old.json new.json   # compare two snapshots, writes output/diff.md
python run.py --tao-usd 300              # add USD values (uses the price you pass, nothing is fetched)
python run.py --rpc <url>                # use a different finney endpoint
python -m unittest discover tests        # offline tests
```

## Why

Most subnet dashboards tell you how much emission a subnet gets. I wanted to see where the miner part goes after that:

- how much goes back to the owner's own hotkey/coldkey (burn UID, owner-run miners)
- how many separate operators get paid, counting coldkeys instead of UIDs (40 hotkeys on one coldkey = 1 operator)
- whether a new miner can still get in, and how long a new UID takes to earn back its registration burn

taostats already shows how many miner UIDs each coldkey holds on a subnet, plus the owner/validator/miner split. This tool weights by pay instead of UID count, pulls the owner's keys out of the miner share, and puts every subnet (and every coldkey across subnets) in one table.

Who it's for: subnet teams checking their own incentive mechanism, miners deciding where a registration burn is worth it, and stakers who want to know if a subnet's miner pay is spread out or goes to one place.

## Numbers from the saved run

Block 9,677,981 (2026-12-08 14:26 UTC). 135 subnets, 33,439 UIDs, 196 RPC calls, 389 s. Log is in `output/run_log.txt`.

- Miner emission across all subnets is worth about 3,362 τ/day at pool prices. 430 τ/day of that (12.8%) goes to subnet owners' own keys.
- 39 subnets send at least half of their miner emission to the owner's keys (flagged CAPTURED). SN95, SN74, SN130, SN52 and SN47 are at 100%, SN12 at 99%.
- On 63 subnets one coldkey takes at least half of the non-owner miner pay (WINNER-TAKES-ALL). Together those 63 subnets account for 59% of all non-owner miner pay. On 28 subnets exactly one coldkey gets paid.
- The median paying subnet pays 6 coldkeys, but its effective number of operators (1/HHI) is 1.9.
- In the median subnet 97.5% of non-validator UIDs got nothing in the last epoch.
- 37 subnets are OPEN-DOOR: new operators (no UID older than 30 days anywhere) get 20%+ of the pay, and a new UID earns back its burn in 14 days or less on average. For example SN44 Score (9 new coldkeys paid, 96% of pay), SN28 SayGM (50 new coldkeys, 51%), SN15 ORO (31 new coldkeys, 99%).
- Across all subnets together (`operators.csv`) there are 2,357 paid coldkeys and 53.7 effective operators, and the top 10 coldkeys get 30.9%. 147 coldkeys are paid on 2+ subnets (8.9% of pay). No coldkey is the top earner on more than one subnet.

So network-wide the pay is fairly spread out, but most individual subnets pay one or two operators.

All of this is one epoch scaled up to a day, see the limits at the bottom.

## Output

- `report.html`: one file, no external assets. Summary tiles, a sortable/filterable table of all subnets, an operators-across-subnets section, and a card per subnet with its top coldkeys (purple bar = that coldkey is also paid on other subnets).
- `subnets.csv`, `subnets.json`: one row per subnet.
- `operators.csv`: one row per coldkey, pay summed over all subnets.
- `badges/sn<N>.svg`: a badge per subnet showing effective operators and owner share, coloured by flag (red CAPTURED, amber WINNER-TAKES-ALL, green OPEN-DOOR, blue otherwise). The block number is in the tooltip. To put one in a README:

```
![SubnetPayLens](https://raw.githubusercontent.com/Bosfik/subnetpaylens/main/output/badges/sn64.svg)
```

`.github/workflows/daily-report.yml` reruns everything and commits the new report and badges. It's manual-only for now; uncomment the schedule line to run it daily.

## How it works

```
paylens/chain.py     storage key hashing (twox128, xxhash64, Blake2_128Concat), SCALE decoding, ss58, JSON-RPC client (1 req/s, falls back to a second endpoint)
paylens/snapshot.py  pins one finalized block hash and reads everything at that block with batched state_queryStorageAt (500 keys per call)
paylens/metrics.py   pay model, metrics, sanity checks
paylens/report.py    csv / json / html / badges
run.py               cli
```

Storage read per subnet: `NetworksAdded`, `SubnetTAO`, `SubnetAlphaIn`, `Burn`, `NetworkRegisteredAt`, `Tempo`, `SubnetworkN`, `ImmunityPeriod`, `MaxAllowedUids`, `SubnetOwner`, `SubnetOwnerHotkey`, `SubnetIdentitiesV3`, `MechanismCountCurrent`, `ValidatorPermit`, `Incentive` (mechanisms 0 and 1), `Emission`, `Dividends`. Per UID: `Keys`, `BlockAtRegistration`. Per hotkey: `Owner`.

Pay model:
- a UID counts as a miner if its Incentive is > 0
- take its last-epoch Emission and remove the validator part (pro rata to Dividends; the validator pool is estimated from pure validators)
- per day = per epoch × 7200 / (tempo + 1)
- τ value = α × SubnetTAO / SubnetAlphaIn at the same block

Each run also prints a few sanity checks: the subnet count matches `TotalNetworks` minus root (135 = 136 - 1), all per-UID vectors have the same length, and Incentive/Dividends sum to about 65535 (worst deviation at block 9,677,981 was 0.68%, which is rounding).

## Checked against taostats

I compared two subnets with their taostats pages, read about 8 minutes after block 9,677,981:

| | this tool | taostats |
|---|---|---|
| SN64 α price | 0.058061 τ | 0.058061 τ |
| SN64 pool (α in / τ in) | 3,241,419 α / 188,201 τ | 3.24M α / 188.20K τ |
| SN64 owner coldkey | 5FRYKh…UhAyS9 | 5FRYKh…UhAyS9 |
| SN120 α price | 0.038610 τ | 0.038611 τ |
| SN120 pool (α in / τ in) | 1,907,151 α / 73,636 τ | 1.91M α / 73.64K τ |
| SN120 owner coldkey | 5EfNFh…Kqknak | 5EfNFh…Kqknak |
| SN120 registration burn | 0.6704 τ at block 9,677,981 | 0.6303 τ at ~9,678,020 |

The burn difference fits the 480-block burn half-life: 0.6704 × 0.5^(39/480) = 0.633.

Rough cross-check for SN64: 41% miner share × 7,200 α/day × 0.058061 τ = 171.4 τ/day, and the tool gets 170.92 τ/day.

## Limits

- One epoch scaled to a day. Run it over a few days and use `--diff` before concluding anything about a particular subnet.
- Coldkeys aren't people. One operator with several coldkeys can't be linked from chain data, so the concentration numbers are a lower bound. Someone who moves to a fresh coldkey shows up as a new operator.
- Emission to the owner's keys is mostly burned/recycled under current rules, so CAPTURED usually means the owner isn't paying miners at the moment. It doesn't mean they're pocketing it.
- τ values use each subnet's pool price, and thin pools move a lot. USD only shows up if you pass a price.
- Only mechanisms 0 and 1 are read. Subnets with more are rare (the count is read and shown).

## Notes

All code here was written during the hackathon (it opened 2026-11-27). MIT licence. Dependencies: numpy and the standard library.
