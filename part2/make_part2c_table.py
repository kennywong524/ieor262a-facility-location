"""Make an Overleaf table from part2c_compare.py CSV output.

python -m part2.make_part2c_table part2/part2c_results.csv > part2c_bounds.tex
"""
import csv
import sys


def format_number(value):
    return f"{float(value):,.2f}" if value else "---"


def render(rows):
    groups = {}
    provisional = any(row.get('benchmark_solver', '').startswith('HiGHS') for row in rows)
    for row in rows:
        key = (row['family'], int(row['seed']), int(row['ratio']))
        groups.setdefault(key, {})[row['model']] = row
    print(r'\begin{center}')
    print(r'{\small\setlength{\tabcolsep}{3pt}\renewcommand{\arraystretch}{0.96}')
    print(r'\begin{tabular}{@{}lrr@{\quad}rrrr@{\quad}rrrr@{}}\toprule')
    print(r'& & & \multicolumn{4}{c}{(CFL)} & \multicolumn{4}{c}{Track C} \\')
    print(r'\cmidrule(lr){4-7}\cmidrule(lr){8-11}')
    print(r'Family & Seed & Ratio & LP & LP$^+$ & $\widehat w$ & IP & LP & LP$^+$ & $\widehat w$ & IP \\ \midrule')
    prior = None
    timed_out = False
    missing_incumbent = False
    for (fam, seed, ratio), models in sorted(groups.items(), key=lambda it: (it[0][0]=='L', *it[0][1:])):
        if prior is not None and prior != fam:
            print(r'\midrule')
        left = [fam, str(seed), str(ratio)]
        for name in ('CFL', 'CFL-C'):
            row = models[name]
            benchmark = format_number(row['ip_proven'])
            if not row['ip_proven']:
                timed_out |= row['ip_status'] not in ('not_run', '')
                if row['ip_status'] == 'maxTimeLimit' and not row['ip_incumbent']:
                    missing_incumbent = True
                if row['ip_incumbent']:
                    benchmark = format_number(row['ip_incumbent']) + r'$^{\dagger}$'
            left.extend([format_number(row['lp']), format_number(row['strengthened_lp']),
                         format_number(row['best_w']), benchmark])
        print(' & '.join(left) + r' \\')
        prior = fam
    print(r'\bottomrule\end{tabular}\par}')
    print(r'\end{center}')
    if provisional:
        print(r'\noindent{\small Family S benchmarks use Pyomo/Gurobi. Family L benchmarks are independent HiGHS checks.\par}')
    if timed_out and any(row['ip_incumbent'] and not row['ip_proven'] for row in rows):
        print(r'\noindent{\small $^{\dagger}$Feasible IP cost at the time limit. It is an upper bound on the integer optimum.\par}')
    if missing_incumbent:
        print(r'\noindent{\small A dash in the IP column means Gurobi reached the time limit before finding a feasible integer solution.\par}')


def main():
    with open(sys.argv[1], newline='') as table:
        render(list(csv.DictReader(table)))


if __name__ == "__main__":
    main()
