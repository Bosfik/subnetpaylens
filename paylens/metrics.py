"""Per-subnet pay metrics from one snapshot (numpy only).
Pay model: a UID is a miner if its Incentive (mechanism 0 or 1) > 0.
Emission[u] is the UID's alpha for the last epoch; for UIDs that also earn dividends, the validator part is removed
pro rata to dividends (pool estimated from pure validators). Pay/day = epoch pay x 7200/(tempo+1).
Break-even = registration burn / mean pay per day of UIDs registered in the last 30 days (paid or not, owner and validators excluded).
TAO value = alpha x pool price (SubnetTAO/SubnetAlphaIn) at the same block. ESTIMATE: one epoch is extrapolated to a day."""
from collections import defaultdict
import numpy as np

BPD = 7200
NEW_DAYS = 30


def miner_split(d):
    emi = np.array(d["emission"], dtype=float)
    N = len(emi)
    pad = lambda a: np.array((list(a) + [0] * N)[:N], dtype=float)
    inc0, inc1, div = pad(d["inc0"]), pad(d["inc1"]), pad(d["dividends"])
    isminer = (inc0 > 0) | (inc1 > 0)
    pure_v = (div > 0) & ~isminer
    pv_em, pv_div, tot_div = emi[pure_v].sum(), div[pure_v].sum(), div.sum() or 1.0
    vpool = pv_em * tot_div / pv_div if pv_div else 0.0
    pay = np.where(isminer, emi, 0.0)
    both = isminer & (div > 0)
    if vpool:
        pay[both] = np.maximum(0.0, emi[both] - vpool * div[both] / tot_div)
    else:
        pay[both] = emi[both] * 0.5
    return pay / 1e9, isminer, div


def shares_by(keys, vals):
    agg = defaultdict(float)
    for k, v in zip(keys, vals):
        if v > 0: agg[k or "?"] += v
    return sorted(agg.items(), key=lambda x: -x[1])


def coldkey_first_seen(snap):
    """Oldest BlockAtRegistration of any UID held by each coldkey anywhere on the network at this block."""
    first = {}
    for d in snap["subnets"].values():
        for ck, rb in zip(d["coldkeys"], d["reg_block"]):
            if ck and rb:
                first[ck] = min(first.get(ck, rb), rb)
    return first


def subnet_metrics(d, block, ck_first=None):
    n = d["netuid"]
    tempo = d["Tempo"] or 360
    epd = BPD / (tempo + 1)
    price = d["SubnetTAO"] / d["SubnetAlphaIn"] if d["SubnetAlphaIn"] else 0.0
    pay_a, isminer, div = miner_split(d)
    N = len(pay_a)
    hk, ck = d["hotkeys"], d["coldkeys"]
    regb = [r or 0 for r in d["reg_block"]]
    owner = np.array([(hk[u] is not None and hk[u] == d["owner_hotkey"]) or (ck[u] is not None and ck[u] == d["owner_coldkey"])
                      for u in range(N)], dtype=bool)
    pay_tao_day = pay_a * epd * price
    tot = pay_tao_day.sum()
    own = pay_tao_day[owner].sum()
    ext = pay_tao_day.copy(); ext[owner] = 0.0
    ext_tot = ext.sum()
    cks = shares_by([ck[u] for u in range(N)], ext)
    s = np.array([v for _, v in cks]) / ext_tot if ext_tot else np.array([])
    cut = block - NEW_DAYS * BPD
    new = np.array([regb[u] > cut for u in range(N)], dtype=bool)  # UID registered in the last 30 days
    ckf = ck_first or {}
    # newcomer operator: the coldkey holds no UID older than 30 days anywhere on the network
    newop = np.array([bool(ck[u]) and ckf.get(ck[u], regb[u]) > cut for u in range(N)], dtype=bool)
    paid_ext = ext > 0
    med_uid = float(np.median(ext[paid_ext])) if paid_ext.any() else 0.0
    burn_tao = d["Burn"] / 1e9
    nonval = ~((div > 0) & ~isminer)
    new_uids = new & ~owner
    # validators: dividend concentration by coldkey
    vck = shares_by([ck[u] for u in range(N)], div)
    vs = np.array([v for _, v in vck]) / div.sum() if div.sum() else np.array([])
    nv = new_uids & nonval
    new_mean = float(ext[nv].mean()) if nv.any() else None
    uids_top_ck = sum(1 for u in range(N) if cks and ck[u] == cks[0][0] and ext[u] > 0)
    m = {
        "netuid": n, "name": d["name"], "age_days": round((block - d["NetworkRegisteredAt"]) / BPD, 1) if d["NetworkRegisteredAt"] else None,
        "tempo": tempo, "uids": N, "max_uids": d["MaxAllowedUids"], "mechanisms": d.get("mechanisms", 1),
        "alpha_price_tao": round(price, 6), "reg_burn_tao": round(burn_tao, 6), "immunity_hours": round((d["ImmunityPeriod"] or 0) * 12 / 3600, 1),
        "miner_pay_tao_day": round(float(tot), 4),
        "owner_capture_pct": round(100 * own / tot, 1) if tot else None,
        "external_pay_tao_day": round(float(ext_tot), 4),
        "paid_uids_ext": int(paid_ext.sum()), "paid_coldkeys_ext": len(cks),
        "eff_operators": round(float(1 / (s ** 2).sum()), 2) if len(s) else 0.0,
        "top1_ck_pct": round(100 * float(s[0]), 1) if len(s) else None,
        "top5_ck_pct": round(100 * float(s[:5].sum()), 1) if len(s) else None,
        "uids_of_top_ck": uids_top_ck,
        "top1_ck": cks[0][0] if cks else None,
        "newcomer_pay_pct": round(100 * float(ext[newop].sum()) / ext_tot, 1) if ext_tot else None,
        "new_uid_pay_pct": round(100 * float(ext[new].sum()) / ext_tot, 1) if ext_tot else None,
        "newcomer_coldkeys_paid": len({ck[u] for u in range(N) if newop[u] and ext[u] > 0}),
        "new_uids_30d": int(new_uids.sum()), "new_uids_paid": int((new_uids & paid_ext).sum()),
        "zero_pay_uid_pct": round(100 * float(((~paid_ext) & nonval & ~owner).sum()) / max(1, int((nonval & ~owner).sum())), 1),
        "median_paid_uid_tao_day": round(med_uid, 5),
        "new_uid_hit_rate_pct": round(100 * int((new_uids & paid_ext).sum()) / int(new_uids.sum()), 1) if new_uids.sum() else None,
        "new_uid_mean_tao_day": round(new_mean, 5) if new_mean is not None else None,
        "breakeven_days": round(burn_tao / new_mean, 2) if new_mean else None,
        "validators_paid": int((div > 0).sum()),
        "top1_validator_ck_pct": round(100 * float(vs[0]), 1) if len(vs) else None,
        "top_earners": [(c, round(v, 5)) for c, v in cks[:10]],
    }
    flags = []
    if tot == 0: flags.append("NO-MINER-PAY")
    elif m["owner_capture_pct"] is not None and m["owner_capture_pct"] >= 50: flags.append("CAPTURED")
    if m["top1_ck_pct"] is not None and m["top1_ck_pct"] >= 50: flags.append("WINNER-TAKES-ALL")
    if (m["newcomer_pay_pct"] or 0) >= 20 and m["newcomer_coldkeys_paid"] >= 2 and m["breakeven_days"] is not None and m["breakeven_days"] <= 14 and m["paid_coldkeys_ext"] >= 5:
        flags.append("OPEN-DOOR")
    m["flags"] = flags
    return m


def checks(snap):
    """Chain invariants: each mechanism's Incentive and the Dividends vector are u16-normalised (sum ~65535 when non-zero);
    vectors have equal length; subnet count matches TotalNetworks."""
    out = {"subnets": len(snap["subnets"]), "total_networks": snap["total_networks"], "bad_len": [], "bad_norm": []}
    for n, d in snap["subnets"].items():
        L = len(d["emission"])
        if len(d["hotkeys"]) != L or (d["inc0"] and len(d["inc0"]) != L) or (d["dividends"] and len(d["dividends"]) != L):
            out["bad_len"].append(n)
        for vec in (d["inc0"], d["inc1"], d["dividends"]):
            s = sum(vec)
            if s:
                dev = abs(s - 65535) / 65535
                out["max_norm_dev_pct"] = max(out.get("max_norm_dev_pct", 0), round(100 * dev, 2))
                if dev > 0.02:
                    out["bad_norm"].append((n, s))
    out["count_ok"] = out["subnets"] + 1 == out["total_networks"]
    out["tao_in_emission_per_block_sum"] = round(sum(d["SubnetTaoInEmission"] for d in snap["subnets"].values()) / 1e9, 6)
    return out


def network_summary(rows):
    tot = sum(r["miner_pay_tao_day"] for r in rows)
    own = sum(r["miner_pay_tao_day"] * (r["owner_capture_pct"] or 0) / 100 for r in rows)
    return {
        "subnets": len(rows), "miner_pay_tao_day": round(tot, 2), "owner_keys_tao_day": round(own, 2),
        "owner_capture_pct": round(100 * own / tot, 1) if tot else None,
        "captured": sum("CAPTURED" in r["flags"] for r in rows),
        "winner_takes_all": sum("WINNER-TAKES-ALL" in r["flags"] for r in rows),
        "open_door": sum("OPEN-DOOR" in r["flags"] for r in rows),
        "no_miner_pay": sum("NO-MINER-PAY" in r["flags"] for r in rows),
        "median_eff_operators": float(np.median([r["eff_operators"] for r in rows if r["external_pay_tao_day"] > 0] or [0])),
    }
