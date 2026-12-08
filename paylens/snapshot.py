"""Full-network snapshot pinned to one finalized block. Read-only, ~1 request/second."""
import json, time
from .chain import (Client, key, u16, b2c, h2b, dec_uint, dec_vec, dec_bool_vec, dec_identity, acct,
                    MECH_STRIDE, TIMESTAMP_KEY)

U64 = ["SubnetTAO", "SubnetAlphaIn", "Burn", "NetworkRegisteredAt", "SubnetTaoInEmission"]
U16 = ["Tempo", "SubnetworkN", "ImmunityPeriod", "MaxAllowedUids"]


def take(client=None, log=print, netuids=None):
    c = client or Client(log=log)
    t0 = time.time()
    block, bh = c.head()
    ts = c.timestamp(bh)
    log(f"block {block} ({time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(ts))}), hash {bh[:18]}...")
    total = dec_uint(c.get_many([key("TotalNetworks")], bh).get(key("TotalNetworks")), 2)
    added = c.get_many([key("NetworksAdded", u16(n)) for n in range(1024)], bh)
    nets = [n for n in range(1024) if added.get(key("NetworksAdded", u16(n))) == "0x01" and n != 0]
    if netuids:
        nets = [n for n in nets if n in netuids]
    log(f"{len(nets)} subnets (TotalNetworks = {total}, incl. root)")
    ks = []
    for n in nets:
        for it in U64 + U16 + ["SubnetOwnerHotkey", "SubnetOwner", "MechanismCountCurrent", "ValidatorPermit"]:
            ks.append(key(it, u16(n)))
        ks.append(key("SubnetIdentitiesV3", b2c(u16(n))))
        for m in (0, 1):
            ks.append(key("Incentive", u16(n + m * MECH_STRIDE)))
        ks += [key("Emission", u16(n)), key("Dividends", u16(n))]
    v = c.get_many(ks, bh)
    subs = {}
    for n in nets:
        d = {"netuid": n}
        for it in U64: d[it] = dec_uint(v.get(key(it, u16(n))), 8) or 0
        for it in U16: d[it] = dec_uint(v.get(key(it, u16(n))), 2)
        d["mechanisms"] = dec_uint(v.get(key("MechanismCountCurrent", u16(n))), 1) or 1
        d["owner_hotkey"] = acct(v.get(key("SubnetOwnerHotkey", u16(n))))
        d["owner_coldkey"] = acct(v.get(key("SubnetOwner", u16(n))))
        ident = dec_identity(v.get(key("SubnetIdentitiesV3", b2c(u16(n)))))
        d["name"] = (ident.get("name") or "").strip() or f"SN{n}"
        d["github"] = ident.get("github", "")
        d["inc0"] = dec_vec(v.get(key("Incentive", u16(n))), "<H", 2)
        d["inc1"] = dec_vec(v.get(key("Incentive", u16(n + MECH_STRIDE))), "<H", 2)
        d["emission"] = dec_vec(v.get(key("Emission", u16(n))), "<Q", 8)
        d["dividends"] = dec_vec(v.get(key("Dividends", u16(n))), "<H", 2)
        d["vpermit"] = dec_bool_vec(v.get(key("ValidatorPermit", u16(n))))
        subs[n] = d
    log(f"subnet state read ({c.calls} calls, {time.time()-t0:.0f}s); reading UID keys and registration blocks...")
    kk = []
    for n, d in subs.items():
        N = len(d["emission"])
        kk += [key("Keys", u16(n), u16(u)) for u in range(N)]
        kk += [key("BlockAtRegistration", u16(n), u16(u)) for u in range(N)]
    kv = c.get_many(kk, bh)
    need = {}
    for n, d in subs.items():
        N = len(d["emission"])
        d["hotkeys"], d["reg_block"] = [], []
        for u in range(N):
            raw = kv.get(key("Keys", u16(n), u16(u)))
            hk = acct(raw)
            d["hotkeys"].append(hk)
            d["reg_block"].append(dec_uint(kv.get(key("BlockAtRegistration", u16(n), u16(u))), 8))
            if hk and hk not in need:
                need[hk] = key("Owner", b2c(h2b(raw)[:32]))
    log(f"{sum(len(d['hotkeys']) for d in subs.values())} UIDs, {len(need)} distinct hotkeys; reading coldkeys...")
    ov = c.get_many(sorted(set(need.values())), bh)
    owner = {hk: acct(ov.get(k)) for hk, k in need.items()}
    for d in subs.values():
        d["coldkeys"] = [owner.get(hk) if hk else None for hk in d["hotkeys"]]
    snap = {"block": block, "block_hash": bh, "timestamp": ts, "total_networks": total, "rpc": c.url,
            "rpc_calls": c.calls, "seconds": round(time.time() - t0), "subnets": subs, "partial": bool(netuids)}
    log(f"snapshot done: {len(subs)} subnets, {c.calls} RPC calls, {time.time()-t0:.0f}s")
    return snap


def save(snap, path):
    with open(path, "w", encoding="utf-8") as f: json.dump(snap, f)


def load(path):
    s = json.load(open(path, encoding="utf-8"))
    s["subnets"] = {int(k): v for k, v in s["subnets"].items()}
    return s
