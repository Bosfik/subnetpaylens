"""Writers: CSV, JSON and a single-file static HTML report (sortable table, flags, per-subnet cards). No external assets."""
import csv, html, json, time

COLS = [("netuid", "SN"), ("name", "Name"), ("age_days", "Age d"), ("miner_pay_tao_day", "Miner pay τ/day"),
        ("owner_capture_pct", "To owner keys %"), ("paid_coldkeys_ext", "Paid coldkeys"), ("eff_operators", "Effective operators"),
        ("top1_ck_pct", "Top-1 coldkey %"), ("top5_ck_pct", "Top-5 %"), ("newcomer_pay_pct", "Pay to new operators %"),
        ("new_uid_hit_rate_pct", "New UIDs paid %"), ("zero_pay_uid_pct", "Zero-pay UIDs %"), ("reg_burn_tao", "Reg. burn τ"),
        ("breakeven_days", "Break-even d"), ("alpha_price_tao", "α price τ"), ("validators_paid", "Validators"),
        ("top1_validator_ck_pct", "Top validator %"), ("flags", "Flags")]
CSV_COLS = [c for c, _ in COLS if c != "flags"] + ["immunity_hours", "uids", "max_uids", "tempo", "mechanisms",
            "external_pay_tao_day", "paid_uids_ext", "uids_of_top_ck", "new_uids_30d", "new_uids_paid",
            "new_uid_mean_tao_day", "median_paid_uid_tao_day", "new_uid_pay_pct", "newcomer_coldkeys_paid", "top1_ck", "flags"]
FLAG_HELP = {
    "CAPTURED": "≥50% of miner emission goes to the subnet owner's hotkey or coldkey (burn UID or owner-run miners)",
    "WINNER-TAKES-ALL": "one coldkey takes ≥50% of the miner emission that leaves the owner's keys",
    "OPEN-DOOR": "≥20% of external miner pay goes to new operators (coldkeys with no UID older than 30 days anywhere on the network), ≥2 such coldkeys paid, ≥5 paid coldkeys, and a new UID recovers its burn in ≤14 days on average",
    "NO-MINER-PAY": "no UID with incentive in the last epoch",
}


def short(a): return (a[:6] + "…" + a[-4:]) if a and len(a) > 12 else (a or "?")
def fmt(v, usd=None):
    if v is None: return "–"
    if isinstance(v, list): return " ".join(v)
    if isinstance(v, float): return f"{v:,.4g}" if abs(v) < 1000 else f"{v:,.0f}"
    return str(v)


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(CSV_COLS)
        for r in rows: w.writerow([" ".join(r[c]) if c == "flags" else r.get(c) for c in CSV_COLS])


def bars_svg(top, width=420, multi=None):
    """Top coldkeys of one subnet; coldkeys also paid on other subnets are marked 'on N SN' (from the operators view)."""
    if not top: return ""
    multi = multi or {}
    h = 16; out = [f'<svg width="{width}" height="{h*len(top)+4}" role="img">']
    mx = top[0][1] or 1
    for i, (c, v) in enumerate(top):
        w = max(1, int((width - 210) * v / mx))
        n = multi.get(c, 1)
        tag = f" · on {n} SN" if n >= 2 else ""
        out.append(f'<rect x="110" y="{i*h+2}" width="{w}" height="{h-4}" fill="{"#7a4fb3" if n >= 2 else "#3b6fb6"}"></rect>'
                   f'<text x="0" y="{i*h+13}" font-size="11" font-family="monospace">{html.escape(short(c))}</text>'
                   f'<text x="{114+w}" y="{i*h+13}" font-size="11">{v:,.3g} τ/d{tag}</text>')
    out.append("</svg>"); return "".join(out)


def write_operators_csv(ops, path):
    cols = ["coldkey", "pay_tao_day", "share_pct", "subnets_paid", "subnets_top1", "paid_uids", "new_operator", "netuids", "top1_netuids"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for r in ops: w.writerow([" ".join(map(str, r[c])) if isinstance(r[c], list) else r[c] for c in cols])


def operators_html(ops, summ, limit=25):
    if not ops: return ""
    k = [("Coldkeys paid network-wide", summ["paid_coldkeys"]), ("Network effective operators (1/HHI)", summ["eff_operators"]),
         ("Top-10 coldkeys' share", f"{summ['top10_share_pct']}%"), ("Paid on 2+ subnets", summ["multi_subnet_operators"]),
         ("…their share of pay", f"{summ['multi_subnet_pay_pct']}%"), ("Top earner on 2+ subnets", summ["top1_on_2plus_subnets"])]
    kp = "".join(f'<div class="kpi"><b>{v}</b>{html.escape(str(l))}</div>' for l, v in k)
    sn = lambda ns: " ".join(f'<a href="#sn{n}">{n}</a>' for n in ns[:12]) + (" …" if len(ns) > 12 else "")
    trs = "".join(
        f'<tr><td title="{html.escape(r["coldkey"])}"><code>{html.escape(short(r["coldkey"]))}</code></td><td>{r["pay_tao_day"]:,.2f}</td>'
        f'<td>{fmt(r["share_pct"])}</td><td>{r["subnets_paid"]}</td><td>{r["subnets_top1"]}</td><td>{r["paid_uids"]}</td>'
        f'<td>{"yes" if r["new_operator"] else ""}</td><td>{sn(r["top1_netuids"])}</td></tr>' for r in ops[:limit])
    return (f'<h2 id="operators">Operators across subnets</h2><p class="muted">Miner pay that leaves the owners\' keys, summed per coldkey over every subnet read. '
            f'Per-subnet views count each subnet separately; this view shows when the same operator is the main earner on several subnets.</p>'
            f'<div class="kpis">{kp}</div><table class="ops"><thead><tr><th>Coldkey</th><th>Pay τ/day</th><th>Share of all external pay %</th>'
            f'<th>Subnets paid</th><th>Subnets where top earner</th><th>Paid UIDs</th><th>New operator</th><th>Top earner on SN</th></tr></thead><tbody>{trs}</tbody></table>'
            f'<p class="muted">Top {min(limit, len(ops))} of {len(ops)} paid coldkeys; all of them are in <code>operators.csv</code>.</p>')


BADGE_COLOR = {"NO-MINER-PAY": "#777", "CAPTURED": "#b23b3b", "WINNER-TAKES-ALL": "#c07a12", "OPEN-DOOR": "#2a8a4a"}


def badge_svg(r, block):
    """Shields-style SVG for one subnet: effective operators and owner-key capture, coloured by the strongest flag."""
    left = "SubnetPayLens"
    if "NO-MINER-PAY" in r["flags"]:
        right = "no miner pay"
    else:
        right = f"{r['eff_operators']:g} eff. operators · owner {fmt(r['owner_capture_pct'])}%"
    color = next((BADGE_COLOR[f] for f in ("NO-MINER-PAY", "CAPTURED", "WINNER-TAKES-ALL", "OPEN-DOOR") if f in r["flags"]), "#3b6fb6")
    cw = 6.6
    lw, rw = int(len(left) * cw + 12), int(len(right) * cw + 12)
    label = f"SN{r['netuid']} {r['name']}: {right}; flags: {' '.join(r['flags']) or 'none'}; finney block {block}"
    t = html.escape(label, quote=True)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{lw+rw}" height="20" role="img" aria-label="{t}"><title>{t}</title>'
            f'<rect width="{lw}" height="20" fill="#555"/><rect x="{lw}" width="{rw}" height="20" fill="{color}"/>'
            f'<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11">'
            f'<text x="{lw/2:.0f}" y="14" text-anchor="middle">{html.escape(left)}</text>'
            f'<text x="{lw + rw/2:.0f}" y="14" text-anchor="middle">{html.escape(right)}</text></g></svg>')


def write_badges(rows, outdir, block):
    import os
    os.makedirs(outdir, exist_ok=True)
    for r in rows:
        open(os.path.join(outdir, f"sn{r['netuid']}.svg"), "w", encoding="utf-8").write(badge_svg(r, block))
    return len(rows)


def card(r, tao_usd=None, multi=None):
    usd = f" (≈${r['miner_pay_tao_day']*tao_usd:,.0f}/day)" if tao_usd else ""
    fl = "".join(f'<span class="flag {f}" title="{html.escape(FLAG_HELP[f])}">{f}</span>' for f in r["flags"])
    lines = [
        f"Miner emission: <b>{r['miner_pay_tao_day']:,.3f} τ/day</b>{usd}. To owner keys: <b>{fmt(r['owner_capture_pct'])}%</b>.",
        f"Paid outside the owner: {r['paid_uids_ext']} UIDs, {r['paid_coldkeys_ext']} coldkeys, effective operators {r['eff_operators']} (1/HHI). Top coldkey {fmt(r['top1_ck_pct'])}% on {r['uids_of_top_ck']} UID(s); top 5 {fmt(r['top5_ck_pct'])}%.",
        f"Newcomers: {r['new_uids_30d']} UIDs registered in the last 30 days, {r['new_uids_paid']} of them paid ({fmt(r['new_uid_hit_rate_pct'])}%), taking {fmt(r['new_uid_pay_pct'])}% of external pay. New operators (coldkeys with no UID older than 30 days anywhere): {r['newcomer_coldkeys_paid']} paid, {fmt(r['newcomer_pay_pct'])}% of external pay.",
        f"Entry: burn {r['reg_burn_tao']} τ, immunity {r['immunity_hours']} h; a new UID earns {fmt(r['new_uid_mean_tao_day'])} τ/day on average → break-even {fmt(r['breakeven_days'])} days.",
        f"Validators paid: {r['validators_paid']}; top validator coldkey {fmt(r['top1_validator_ck_pct'])}% of dividends. α price {r['alpha_price_tao']} τ; age {r['age_days']} days; tempo {r['tempo']}; UIDs {r['uids']}/{r['max_uids']}.",
    ]
    return (f'<div class="card" id="sn{r["netuid"]}"><h3>SN{r["netuid"]} {html.escape(r["name"])} {fl}</h3>'
            + "".join(f"<p>{l}</p>" for l in lines) + bars_svg(r["top_earners"], multi=multi)
            + f'<p class="muted">Badge for your README: <code>output/badges/sn{r["netuid"]}.svg</code></p></div>')


CSS = """body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:24px;color:#1d2430;max-width:1500px}
h1{margin:0 0 4px}small,.muted{color:#5b6573}table{border-collapse:collapse;font-size:13px;width:100%}
th,td{border-bottom:1px solid #e3e7ee;padding:4px 6px;text-align:right;white-space:nowrap}th{cursor:pointer;background:#f4f6fa;position:sticky;top:0}
td:nth-child(2),th:nth-child(2),td:last-child{text-align:left}.flag{font-size:10px;padding:1px 5px;border-radius:8px;margin-left:3px;color:#fff}
.CAPTURED{background:#b23b3b}.WINNER-TAKES-ALL{background:#c07a12}.OPEN-DOOR{background:#2a8a4a}.NO-MINER-PAY{background:#777}
.kpis{display:flex;gap:16px;flex-wrap:wrap;margin:14px 0}.kpi{background:#f4f6fa;border-radius:8px;padding:10px 14px;min-width:150px}
.kpi b{font-size:22px;display:block}.card{border:1px solid #e3e7ee;border-radius:8px;padding:10px 14px;margin:10px 0}
.card p{margin:3px 0;font-size:13px}input{padding:5px;width:260px;margin:6px 0}
.ops td:first-child{text-align:left}.ops td:nth-child(2){text-align:right}.ops th{cursor:default}"""
JS = """function srt(i){const t=document.getElementById('t'),b=t.tBodies[0],r=[...b.rows];const d=t.dataset.c==i&&t.dataset.d!='a'?'a':'d';
t.dataset.c=i;t.dataset.d=d;r.sort((x,y)=>{let a=x.cells[i].dataset.v,c=y.cells[i].dataset.v;let na=parseFloat(a),nc=parseFloat(c);
if(!isNaN(na)&&!isNaN(nc))return d=='a'?na-nc:nc-na;return d=='a'?String(a).localeCompare(c):String(c).localeCompare(a)});r.forEach(x=>b.appendChild(x))}
function flt(q){q=q.toLowerCase();for(const r of document.getElementById('t').tBodies[0].rows)r.style.display=r.textContent.toLowerCase().includes(q)?'':'none'}"""


def write_html(snap, rows, summ, chk, path, tao_usd=None, title="SubnetPayLens", ops=None, ops_summ=None):
    when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(snap["timestamp"]))
    rows = sorted(rows, key=lambda r: -r["miner_pay_tao_day"])
    th = "".join(f'<th onclick="srt({i})">{html.escape(h)}</th>' for i, (_, h) in enumerate(COLS))
    trs = []
    for r in rows:
        tds = []
        for c, _ in COLS:
            v = r.get(c)
            if c == "flags":
                tds.append(f'<td data-v="{" ".join(v)}">' + "".join(f'<span class="flag {f}">{f}</span>' for f in v) + "</td>")
            elif c == "name":
                tds.append(f'<td data-v="{html.escape(str(v))}"><a href="#sn{r["netuid"]}">{html.escape(str(v))[:28]}</a></td>')
            else:
                tds.append(f'<td data-v="{"" if v is None else v}">{fmt(v)}</td>')
        trs.append("<tr>" + "".join(tds) + "</tr>")
    usd = f"≈ ${summ['miner_pay_tao_day']*tao_usd:,.0f}/day at {tao_usd} $/τ" if tao_usd else "TAO/USD not applied (pass --tao-usd)"
    k = [("Subnets read", summ["subnets"]), ("Miner emission τ/day", f"{summ['miner_pay_tao_day']:,.0f}"),
         ("…to subnet owners' keys", f"{summ['owner_capture_pct']}%"), ("CAPTURED subnets", summ["captured"]),
         ("WINNER-TAKES-ALL", summ["winner_takes_all"]), ("OPEN-DOOR", summ["open_door"]),
         ("Median effective operators", summ["median_eff_operators"])]
    kp = "".join(f'<div class="kpi"><b>{v}</b>{html.escape(str(l))}</div>' for l, v in k)
    checks = (f"Self-checks: {chk['subnets']} subnets read, TotalNetworks={chk['total_networks']} (incl. root): "
              f"{chk['count_ok'] if isinstance(chk['count_ok'], str) else ('OK' if chk['count_ok'] else 'MISMATCH')}; vectors with unequal length: {len(chk['bad_len'])}; "
              f"Incentive/Dividends vectors off u16 normalisation by >2%: {len(chk['bad_norm'])} (largest deviation {chk.get('max_norm_dev_pct', 0)}%, rounding).")
    legend = "".join(f'<li><span class="flag {f}">{f}</span> {html.escape(h)}</li>' for f, h in FLAG_HELP.items())
    multi = {o["coldkey"]: o["subnets_paid"] for o in (ops or [])}
    cards = "".join(card(r, tao_usd, multi) for r in rows)
    ops_block = operators_html(ops, ops_summ) if ops else ""
    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style></head><body>
<h1>SubnetPayLens: who actually gets paid on each Bittensor subnet</h1>
<div class="muted">Finney block <b>{snap['block']}</b> ({when}), hash <code>{snap['block_hash']}</code>. Read via {html.escape(snap['rpc'])} in {snap['rpc_calls']} RPC calls. {usd}.</div>
<div class="kpis">{kp}</div>
<p class="muted">{checks}</p>
<details><summary>Method and limits</summary><ul>
<li>Miner pay per UID = last-epoch Emission of UIDs with Incentive &gt; 0 (mechanism 0 or 1), with the validator share removed pro rata to Dividends; per day = × 7200/(tempo+1); τ value = α × pool price (SubnetTAO/SubnetAlphaIn) at this block.</li>
<li>One epoch is extrapolated to a day: a snapshot, not a 30-day average. Run daily and use <code>--diff</code> to see trends.</li>
<li>Operators are counted by coldkey (Owner map), so one operator with many hotkeys counts once; different coldkeys of one person cannot be linked from chain data.</li>
<li>"Owner keys" = the subnet owner hotkey or owner coldkey. Emission to the owner hotkey is usually burned/recycled under current rules, so a high value often means the owner is deliberately not paying miners.</li>
<li>New UID = registered in the last 30 days (BlockAtRegistration). New operator = a coldkey with no UID older than 30 days on any subnet; an operator who moves to a fresh coldkey still looks new.</li></ul></details>
<ul>{legend}</ul>
<input placeholder="filter (name, SN, flag)…" oninput="flt(this.value)">
<table id="t"><thead><tr>{th}</tr></thead><tbody>{''.join(trs)}</tbody></table>
{ops_block}
<h2>Subnet cards</h2><p class="muted">Purple bars: coldkeys that are also paid on other subnets (see <a href="#operators">Operators across subnets</a>).</p>{cards}
<p class="muted">Generated by SubnetPayLens (read-only; no keys, no wallet). Numbers are chain state, not advice.</p>
<script>{JS}</script></body></html>"""
    open(path, "w", encoding="utf-8").write(doc)


def write_diff(a_rows, b_rows, path_md):
    A = {r["netuid"]: r for r in a_rows}; B = {r["netuid"]: r for r in b_rows}
    keys = ["miner_pay_tao_day", "owner_capture_pct", "paid_coldkeys_ext", "eff_operators", "top1_ck_pct", "newcomer_pay_pct", "breakeven_days"]
    lines = ["| SN | Name | " + " | ".join(keys) + " | flags then → now |", "|" + "---|" * (len(keys) + 3)]
    full = abs(len(A) - len(B)) <= 5  # both full-network snapshots: report subnets that appeared or vanished
    for n in sorted((set(A) | set(B)) if full else (set(A) & set(B))):
        a, b = A.get(n), B.get(n)
        if not a or not b:
            lines.append(f"| {n} | {(a or b)['name']} | " + " | ".join(["new" if not a else "gone"] * len(keys)) + " | |"); continue
        cells = []
        for k in keys:
            x, y = a.get(k), b.get(k)
            cells.append(f"{fmt(x)} → {fmt(y)}" if x != y else fmt(y))
        lines.append(f"| {n} | {b['name'][:20]} | " + " | ".join(cells) + f" | {' '.join(a['flags']) or '-'} → {' '.join(b['flags']) or '-'} |")
    open(path_md, "w", encoding="utf-8").write("\n".join(lines) + "\n")
