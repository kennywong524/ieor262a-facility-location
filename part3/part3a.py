"""Part 3(a): integrality gaps of (CFL) and (CFL+) on Team 3's families S and L.

python part3a.py              # gaps from the Part 2(c) benchmarks, writes report/part3a_table.tex
python part3a.py --resolve    # also re-solves every LP relaxation with Pyomo/Gurobi and checks it

The gap is (z_IP - z_LP) / z_IP. z_LP comes from the LP relaxation of (CFL) or
(CFL+), and z_IP is the proven integer optimum, which both formulations share.
"""
import argparse
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "report" / "part3a_table.tex"


def load_rows(path=HERE / "part2c_results.csv"):
    """Base-model rows of the Part 2(c) benchmarks with both LP values and a proven IP."""
    with open(path, newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["model"] == "CFL"]
    for row in rows:
        if not row["ip_proven"]:
            raise ValueError(f"No proven IP optimum for {row['family']} {row['seed']} {row['ratio']}.")
    return rows


def gaps(rows):
    """One record per instance with both LP values, the IP and both gaps."""
    out = []
    for row in rows:
        lp, lp_plus, ip = (float(row[k]) for k in ("lp", "strengthened_lp", "ip_proven"))
        out.append({"family": row["family"], "seed": int(row["seed"]), "ratio": int(row["ratio"]),
                    "lp": lp, "lp_plus": lp_plus, "ip": ip,
                    "gap": (ip - lp) / ip, "gap_plus": (ip - lp_plus) / ip})
    return out


def resolve_lps(records):
    """Re-solve both LP relaxations with the course starter and compare with the saved values."""
    from cfl_data import family
    from cfl_model import build_cfl, solve
    for r in records:
        instance = family(r["family"], ratio=r["ratio"], seed=r["seed"])
        for key, strengthened in (("lp", False), ("lp_plus", True)):
            value, _, _ = solve(build_cfl(instance, relax=True, strengthened=strengthened),
                                require_optimal=True)
            if abs(value - r[key]) > 0.02:
                raise ValueError(f"{r['family']} {r['seed']} r{r['ratio']} {key}: "
                                 f"solved {value:.2f}, saved {r[key]:.2f}")
        print(f"  checked {r['family']} seed {r['seed']} ratio {r['ratio']}", flush=True)


def render(records):
    """LaTeX table: one row per seed and ratio, families S and L side by side, then ratio means."""
    by_key = {(r["family"], r["seed"], r["ratio"]): r for r in records}
    seeds = sorted({r["seed"] for r in records})
    ratios = sorted({r["ratio"] for r in records})
    pct = lambda v: f"{100 * v:.2f}"
    lines = [r"\begin{center}{\small\setlength{\tabcolsep}{5pt}",
             r"\begin{tabular}{@{}rr@{\qquad}rr@{\qquad}rr@{}}\toprule",
             r"& & \multicolumn{2}{c}{Family S} & \multicolumn{2}{c}{Family L} \\",
             r"\cmidrule(lr){3-4}\cmidrule(lr){5-6}",
             r"Seed & Ratio & (CFL) & $(\mathrm{CFL}^+)$ & (CFL) & $(\mathrm{CFL}^+)$ \\ \midrule"]
    for seed in seeds:
        for ratio in ratios:
            s, l = by_key[("S", seed, ratio)], by_key[("L", seed, ratio)]
            lines.append(f"{seed} & {ratio} & {pct(s['gap'])} & {pct(s['gap_plus'])} & "
                         f"{pct(l['gap'])} & {pct(l['gap_plus'])} \\\\")
        lines.append(r"\addlinespace[2pt]")
    lines[-1] = r"\midrule"
    for ratio in ratios:
        cells = [r"\multicolumn{1}{l}{Mean}", str(ratio)]
        for fam in ("S", "L"):
            group = [by_key[(fam, seed, ratio)] for seed in seeds]
            cells += [pct(sum(r[k] for r in group) / len(group)) for k in ("gap", "gap_plus")]
        lines.append(" & ".join(cells) + r" \\")
    lines += [r"\bottomrule\end{tabular}\par}\end{center}",
              r"\noindent{\small Integrality gaps $(z^*_{\mathrm{IP}}-z^*_{\mathrm{LP}})/z^*_{\mathrm{IP}}$ "
              r"in percent. LP values are in the Part 2(c) table; both formulations share $z^*_{\mathrm{IP}}$.\par}"]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resolve", action="store_true",
                        help="Re-solve all 36 LP relaxations with Gurobi and check the saved values.")
    args = parser.parse_args()
    records = gaps(load_rows())
    if args.resolve:
        resolve_lps(records)
    print(f"{'Family':<7}{'Seed':>5}{'Ratio':>6}{'LP':>13}{'LP+':>13}{'IP':>13}{'Gap':>8}{'Gap+':>8}")
    for r in sorted(records, key=lambda r: (r["family"] == "L", r["seed"], r["ratio"])):
        print(f"{r['family']:<7}{r['seed']:>5}{r['ratio']:>6}{r['lp']:>13,.2f}{r['lp_plus']:>13,.2f}"
              f"{r['ip']:>13,.2f}{r['gap']:>8.2%}{r['gap_plus']:>8.2%}")
    TABLE.write_text(render(records))
    print(f"Wrote {TABLE.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
