"""SubnetPayLens: one command, live finney data -> output/ (CSV, JSON, static HTML).
Usage:
  python run.py                       full network snapshot + report (about 4-6 minutes at 1 request/second)
  python run.py --netuid 64 120       only these subnets
  python run.py --from-snapshot output/snapshot_<block>.json   rebuild the report offline from a saved snapshot
  python run.py --diff A.json B.json  compare two saved snapshots (markdown table)
  python run.py --tao-usd 300         also show USD (you supply the price; the tool calls no price API)
  python run.py --rpc URL             use another public finney HTTP endpoint
Standard library + numpy only. Read-only: no keys, no wallet, no transactions."""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paylens import snapshot, metrics, report
from paylens.chain import Client

def log(s): print(s, flush=True)


OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def build(snap, tao_usd, tag):
    ckf = metrics.coldkey_first_seen(snap)
    rows = [metrics.subnet_metrics(d, snap["block"], ckf) for _, d in sorted(snap["subnets"].items())]
    summ = metrics.network_summary(rows)
    chk = metrics.checks(snap)
    ops, ops_summ = metrics.network_operators(snap, ckf)
    report.write_csv(rows, os.path.join(OUT, f"subnets{tag}.csv"))
    report.write_operators_csv(ops, os.path.join(OUT, f"operators{tag}.csv"))
    json.dump({"block": snap["block"], "block_hash": snap["block_hash"], "timestamp": snap["timestamp"], "summary": summ,
               "checks": chk, "operators_summary": ops_summ, "operators_top100": ops[:100], "subnets": rows},
              open(os.path.join(OUT, f"subnets{tag}.json"), "w", encoding="utf-8"), indent=1)
    report.write_html(snap, rows, summ, chk, os.path.join(OUT, f"report{tag}.html"), tao_usd, ops=ops, ops_summ=ops_summ)
    if not tag:
        report.write_badges(rows, os.path.join(OUT, "badges"), snap["block"])
    summ = dict(summ, operators=ops_summ)
    return rows, summ, chk


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--netuid", type=int, nargs="*")
    ap.add_argument("--from-snapshot")
    ap.add_argument("--diff", nargs=2)
    ap.add_argument("--tao-usd", type=float)
    ap.add_argument("--rpc")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    if a.diff:
        def rows_of(path):
            s = snapshot.load(path); ckf = metrics.coldkey_first_seen(s)
            return [metrics.subnet_metrics(d, s["block"], ckf) for _, d in sorted(s["subnets"].items())]
        ra, rb = rows_of(a.diff[0]), rows_of(a.diff[1])
        p = os.path.join(OUT, "diff.md"); report.write_diff(ra, rb, p); print("wrote output/diff.md"); return
    if a.from_snapshot:
        snap = snapshot.load(a.from_snapshot)
    else:
        snap = snapshot.take(Client(url=a.rpc, log=log), log=log, netuids=set(a.netuid) if a.netuid else None)
        part = "" if not a.netuid else "_" + "_".join(map(str, a.netuid))
        sp = os.path.join(OUT, f"snapshot_{snap['block']}{part}.json"); snapshot.save(snap, sp); print("saved", "output/" + os.path.basename(sp))
    tag = "" if not a.netuid else "_" + "_".join(map(str, a.netuid))
    if not a.netuid and len(snap["subnets"]) + 1 < snap.get("total_networks", 0):
        tag = "_" + "_".join(map(str, sorted(snap["subnets"], key=int)))  # partial snapshot: never overwrite the full-network report
    rows, summ, chk = build(snap, a.tao_usd, tag)
    print(json.dumps(summ, indent=1)); print("checks:", {k: v for k, v in chk.items() if k not in ("bad_norm",)}, "bad_norm:", len(chk["bad_norm"]))
    print(f"wrote output/report{tag}.html, output/subnets{tag}.csv, output/subnets{tag}.json, output/operators{tag}.csv"
          + ("" if tag else ", output/badges/sn<N>.svg"))
    for r in sorted(rows, key=lambda r: -r["miner_pay_tao_day"])[:15]:
        print(f"SN{r['netuid']:<4}{r['name'][:16]:<17}{r['miner_pay_tao_day']:>9.2f} τ/d  owner {r['owner_capture_pct']}%  "
              f"coldkeys {r['paid_coldkeys_ext']:<4} eff {r['eff_operators']:<6} top1 {r['top1_ck_pct']}%  new {r['newcomer_pay_pct']}%  {' '.join(r['flags'])}")


if __name__ == "__main__":
    main()
