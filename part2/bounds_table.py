"""Render the Part 2(d/e) table from the runner CSV or published two-decimal bounds."""
import argparse
import csv
from decimal import Decimal

MODELS = ("CFL", "CFL-C")
BOUNDS = ("d_zero_best", "d_lp_first", "d_lp_best", "e_best", "ip_incumbent")


def render(records):
    groups = {}
    for row in records:
        key = row["family"], int(row["seed"]), int(row["ratio"])
        models = groups.setdefault(key, {})
        if row["model"] in models:
            raise ValueError(f"Duplicate result for {key} {row['model']}")
        models[row["model"]] = row
    if not groups:
        raise ValueError("The input CSV has no results")
    lines = [
        r"\begin{center}{\tiny\setlength{\tabcolsep}{2pt}",
        r"\captionof{table}{Lagrangian lower bounds from 2(d) and 2(e) compared with the best integer costs from 2(c).}",
        r"\label{tab:part2de}",
        r"\begin{tabular}{@{}lrr@{\quad}rrrrr@{\quad}rrrrr@{}}\toprule",
        r"& & & \multicolumn{5}{c}{(CFL)} & \multicolumn{5}{c}{Track C} \\",
        r"\cmidrule(lr){4-8}\cmidrule(lr){9-13}",
        "Family & Seed & Ratio" + " & Zero best & LP first & LP best & Cover best & IP best"*2 + r" \\ \midrule",
    ]
    previous = None
    for fam, seed, ratio in sorted(groups, key=lambda k: (k[0] != "S", k[1], k[2])):
        models = groups[fam, seed, ratio]
        if set(models) != set(MODELS):
            raise ValueError(f"Expected both models for {fam}, {seed}, {ratio}")
        if previous and previous != fam:
            lines.append(r"\midrule")
        previous = fam
        cells = [fam, str(seed), str(ratio)]
        for name in MODELS:
            for field in BOUNDS:
                value = models[name][field]
                cells.append(f"{Decimal(value):,.2f}" if value else "---")
        lines.append(" & ".join(cells) + r" \\")
    lines.extend([r"\bottomrule\end{tabular}\par}\end{center}",
                  r"\noindent{\small The first three bounds omit shipment limits. LP first and LP best start from the strengthened LP demand duals. Cover best retains shipment limits and aggregate capacity. IP best is the best feasible integer cost.}\par"])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    args = parser.parse_args()
    with open(args.csv_file, newline="") as src:
        print(render(csv.DictReader(src)))
