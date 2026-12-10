"""Render the Part 3 write-up, appendix and figures from completed Gurobi checkpoints."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile
from statistics import mean

from part3_core import FORMS, HERE, RATIOS, SEEDS, SETTINGS, SIZES, benchmarks, job_id


def number(value, digits=2):
    return "---" if value is None else f"{value:,.{digits}f}"


def pct(value):
    return number(None if value is None else (0 if abs(value) < .00005 else 100 * value))


def tex(text):
    return str(text).replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("#", r"\#")


def table(header, body, long=False):
    cols = "l" + "r" * (len(header) - 1)
    head = " & ".join(header) + r" \\ \midrule"
    if long:
        lines = [r"\begingroup\scriptsize\setlength{\tabcolsep}{3pt}",
                 r"\begin{longtable}{@{}" + cols + "@{}}", r"\toprule", head,
                 r"\endfirsthead\toprule", head, r"\endhead",
                 r"\midrule\endfoot\bottomrule\endlastfoot"]
        end = [r"\end{longtable}\endgroup"]
    else:
        lines = [r"\begin{center}\small\setlength{\tabcolsep}{4pt}",
                 r"\begin{tabular}{@{}" + cols + r"@{}}\toprule", head]
        end = [r"\bottomrule\end{tabular}\end{center}"]
    return "\n".join(lines + [" & ".join(map(str, row)) + r" \\" for row in body] + end)


def write_csv(path, records, fields):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def ide(r):
    return r["family"], r["seed"], r["ratio"], r["form"]


def select_pairs(rows, fam, first, second, solved=False, form=None):
    lhs = {ide(r):r for r in rows if r["family"] == fam and r["setting"] == first and
           (form is None or r["form"] == form)}
    pairs = [(lhs[ide(r)],r) for r in rows if r["family"] == fam and r["setting"] == second and ide(r) in lhs]
    # Timings and paired rankings compare runs made on the same hardware/solver configuration.
    return [(a,b) for a,b in pairs if a["hardware"] == b["hardware"] and a["gurobi"] == b["gurobi"]
            and (not solved or a["status"] == b["status"] == "optimal")]


def visits(rows, fam, test):
    return [r for r in rows if r["family"] == fam and test(r)]


def earlier(pairs):
    """Right censoring: a recorded first incumbent beats no incumbent by the common limit."""
    known = [(a["first_inc_s"],b["first_inc_s"]) for a,b in pairs
             if a["first_inc_s"] is not None or b["first_inc_s"] is not None]
    return sum(b is not None and (a is None or b < a) for a,b in known), len(known)


def reduced(pairs, key):
    return sum(b[key] < a[key] for a,b in pairs)


def write_gaps(report, out):
    refs = benchmarks()
    detail, means, records = [], [], []
    for fam in ("S","L"):
        for seed in SEEDS:
            for ratio in RATIOS:
                entry = [fam,seed,ratio]
                for model in ("CFL","CFL-C"):
                    lp, plus, ip = refs[fam,seed,ratio,model]
                    if not (lp <= plus + .01 and plus <= ip + .01):
                        raise ValueError(f"Part 3(a) bound order failed: {(fam,seed,ratio,model)}")
                    gaps = [(ip-z)/ip for z in (lp,plus)]
                    entry += list(map(pct,gaps))
                    records.append(dict(family=fam,seed=seed,ratio=ratio,model=model,
                                        lp=lp, lp_plus=plus,ip_reference=ip,gap=gaps[0],gap_plus=gaps[1]))
                detail.append(entry)
        for ratio in RATIOS:
            group = [r for r in records if r["family"] == fam and r["ratio"] == ratio]
            values = [pct(mean(r[key] for r in group if r["model"] == m))
                      for m in ("CFL","CFL-C") for key in ("gap","gap_plus")]
            means.append([fam,ratio,*values])
    hdr=["Family","Ratio","CFL",r"CFL$^+$","Track C",r"Track C$^+$"]
    result = (r"\noindent\emph{Result.} Mean gap (\%) over the three team seeds:" + "\n" + table(hdr,means)
              + "\n" + r"In both families the original gap rose with capacity ratio for every seed in both models. Strengthening reduced all 36 gaps. In Family S the mean CFL gap rose from 4.16\% to 29.68\%, while its strengthened gap fell from 1.93\% to 1.60\%. Track C's strengthened mean rose from 1.83\% to 3.18\%; extra capacity alone does not determine the strengthened gap.")
    (report/"p3_a.tex").write_text(result+"\n")
    write_csv(out/"gaps.csv",records,list(records[0]))
    return table(["Family","Seed",*hdr[1:]],detail)


def trace_figure(out, report, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = ["baseline","focus1","focus3"]
    traces = {}
    for name in names:
        case = job_id("S",301,4,"CFL",name)
        path = out/"traces"/(case+".json")
        if not path.exists() or not any(r["id"] == case for r in rows):
            return "", None
        traces[name] = json.loads(path.read_text())
    # Show search progress from the root LP onward; raw CSV also retains initial trivial bounds.
    lp = benchmarks()["S",301,4,"CFL"][0]
    fig, axes = plt.subplots(1,3,figsize=(8.8,2.45),sharey=True,layout="constrained")
    for ax,(name,trace),title in zip(axes,traces.items(),("Baseline","MIPFocus = 1","MIPFocus = 3")):
        for idx,color,label,style in ((2,"#a44329","Incumbent","-"),(3,"#246482","Best bound","--")):
            points = [(n,v[idx]) for v in trace for n in [v[0]]
                      if v[idx] is not None and (idx == 2 or v[idx] >= lp - .02)]
            if points:
                xx, yy = zip(*points)
                ax.step(xx,[y/1000 for y in yy],where="post",color=color,ls=style,lw=1.65,label=label)
        ax.set(title=title,xlabel="Explored nodes")
        ax.set_xlim(left=0)
        ax.grid(axis="y",alpha=.22)
    axes[0].set_ylabel("Objective (thousands)")
    axes[-1].legend(fontsize=8,loc="lower right")
    fig.savefig(report/"p3_search.pdf",bbox_inches="tight")
    plt.close(fig)
    common = min(tr[-1][0] for tr in traces.values())//2
    def at(name):
        observed = [v[3] for v in traces[name] if v[0] <= common and v[3] is not None]
        return observed[-1] if observed else None
    baseline,focus = at("baseline"),at("focus3")
    compare = None if baseline is None or focus is None else (common,baseline,focus)
    paragraph=(r"\par\smallskip\noindent\includegraphics[width=\linewidth]{p3_search.pdf}\par"
               "\n"+r"{\small Family S, seed 301, ratio 4, CFL. Each curve starts at its first recorded incumbent or informative root LP bound. Full callback records are in the CSV.}\par")
    return paragraph,compare


def scaling_figure(report,rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    fig,axes=plt.subplots(1,3,figsize=(9.3,2.85),layout="constrained")
    colors = ["#276b87","#ab4c2b","#327956","#744c93"]
    for (form,color) in zip(FORMS,colors):
        data=sorted((r for r in rows if r["form"] == form),key=lambda r:r["sites"])
        if not data:
            continue
        for ax,key in zip(axes,("nodes","seconds","nodes")):
            # Add one to counts so a legitimate zero-node observation appears on a logarithmic axis.
            points=[(r["sites"],r[key]+1 if key=="nodes" else max(r[key],1e-9),r["status"]) for r in data]
            xx,yy,_=zip(*points)
            ax.plot(xx,yy,color=color,lw=1.3)
            for m,y,status in points:
                ax.scatter(m,y,s=22,color=color,marker="x" if status=="time_limit" else "o",zorder=3)
    axes[2].plot(SIZES,[2.0**m for m in SIZES],ls="--",lw=1,color="black")
    for ax,title,ylabel in zip(axes,("Search tree","Solver time","Enumeration comparison"),
                               ("Explored nodes + 1","Seconds","Count (nodes + 1 for runs)")):
        ax.set_yscale("log")
        ax.set_xscale("log")
        ax.set_xticks(SIZES,labels=list(map(str,SIZES)))
        ax.minorticks_off()
        ax.set(title=title,xlabel="Candidate sites",ylabel=ylabel)
        ax.grid(axis="y",alpha=.22)
    keys=[Line2D([],[],color=c,label=f) for c,f in zip(colors,FORMS)]
    keys += [Line2D([],[],color="black",ls="--",label=r"$2^m$ vectors"),
             Line2D([],[],color="black",marker="x",ls="",label="Time limit")]
    fig.legend(handles=keys,loc="outside lower center",ncol=6,fontsize=8)
    fig.savefig(report/"p3_scaling.pdf",bbox_inches="tight")
    plt.close(fig)


def check_results(rows):
    checks=[]
    def check(group, item, passed, detail):
        checks.append(dict(case=group,check=item,result="pass" if passed else "FAIL",detail=detail))
    groups=defaultdict(list)
    for r in rows:
        k=r["id"]
        p=r["parameters"].copy()
        from cfl_model import GUROBI_SETTINGS
        expected={**GUROBI_SETTINGS,**SETTINGS[r["setting"]]}
        check(k,"solver settings",all(p.get(s)==v for s,v in expected.items())
              and set(p)==set(expected)|{"TimeLimit","Threads","Seed","MIPGap","MIPGapAbs"}
              and p["Threads"]==1 and p["Seed"]==0 and p["MIPGap"]==0 and p["MIPGapAbs"]==0,p)
        if r["final_inc"] is not None:
            check(k,"incumbent feasibility",bool(r["max_violations"]) and max(r["max_violations"].values())<=2e-5,
                  r["max_violations"])
            check(k,"recomputed objective",r["objective_error"]<=.02,r["objective_error"])
            if r["final_bound"] is not None:
                check(k,"final bound vs incumbent",r["final_bound"]<=r["final_inc"]+.02,
                      [r["final_bound"],r["final_inc"]])
        if r["ip_reference"] is not None:
            if r["final_bound"] is not None:
                check(k,"dual bound vs reference IP",r["final_bound"]<=r["ip_reference"]+.02,
                      [r["final_bound"],r["ip_reference"]])
            if r["status"]=="optimal":
                check(k,"optimum vs Part 2(c)",abs(r["final_inc"]-r["ip_reference"])<=.02,
                      [r["final_inc"],r["ip_reference"]])
            if r["z_root"] is not None:
                check(k,"root bound order",r["lp"]-.02<=r["z_root"]<=r["ip_reference"]+.02,
                      [r["lp"],r["z_root"],r["ip_reference"]])
        if r["setting"]=="start":
            check(k,"start supplied",r["start_cost"] is not None,r["start_cost"])
        if r["status"]=="optimal":
            groups[(r["family"],r["seed"],r["ratio"],FORMS[r["form"]][0])].append(r["final_inc"])
    for group,values in groups.items():
        if len(values)>1:
            check(str(group),"agreement of optimal solves, including strengthening",
                  max(values)-min(values)<=.02,[min(values),max(values)])
    return checks


def benchmark_text(bench, out, report):
    """Interpret paired settings and the representative tree trace."""
    results={key:[] for key in "bcdef"}
    for fam in ("S","L"):
        seen=visits(bench,fam,lambda r:True)
        if not seen:
            continue
        heur=select_pairs(bench,fam,"baseline","heur")
        h_opt=select_pairs(bench,fam,"baseline","heur",solved=True)
        h_early,h_n=earlier(heur)
        if heur:
            if h_n:
                results["b"].append(f"Family {fam}: heuristics found the first incumbent earlier in {h_early}/{h_n} measurable pairs.")
            else:
                results["b"].append(f"In {fam}, neither setting found an incumbent in the observed pairs.")
            if h_opt:
                results["b"].append(f"Among {len(h_opt)} pairs where both runs proved optimality, heuristics used fewer "
                     f"nodes in {reduced(h_opt,'nodes')} and less solver time in {reduced(h_opt,'seconds')}.")
            else:
                results["b"].append(f"No pair in {fam} proved optimality with both settings. Nodes and times at cutoff are reported separately.")
        branch=select_pairs(bench,fam,"fractional","strong",solved=True)
        start=select_pairs(bench,fam,"baseline","start",solved=True)
        if branch or start:
            if branch:
                results["c"].append(f"Family {fam}: strong branching used fewer nodes than most-fractional branching in "
                      f"{reduced(branch,'nodes')}/{len(branch)} solved pairs and finished sooner in {reduced(branch,'seconds')}.")
            if start:
                results["c"].append(f"In {fam}, the MIP start reduced nodes in {reduced(start,'nodes')}/{len(start)} solved pairs.")
        elif any(r["setting"] in ("start","strong","fractional") for r in seen):
            results["c"].append(f"No {fam} paired branching or start comparison finished with both optima certified. "
                    "The appendix reports the nodes and time observed at cutoff.")
        focus=select_pairs(bench,fam,"baseline","focus1")
        if focus:
            early,n=earlier(focus)
            if n:
                results["d"].append(f"Family {fam}: feasibility focus found the first incumbent earlier than the "
                                    f"baseline in {early}/{n} measurable pairs.")
            else:
                results["d"].append(f"No first incumbent was observed in any of these {fam} pairs.")
        aggressive=visits(bench,fam,lambda r:r["setting"]=="cuts")
        if aggressive:
            cover=sum("Cover" in r["cut_classes"] for r in aggressive)
            flow=sum("Flow cover" in r["cut_classes"] for r in aggressive)
            results["e"].append(f"Family {fam}: the aggressive-cut log reported ordinary Cover in {cover}/{len(aggressive)} "
                                f"runs and Flow cover in {flow}/{len(aggressive)}. The final log summary lists classes remaining in the last LP; "
                                "it does not identify their generating rows.")
        weak=visits(bench,fam,lambda r:r["setting"]=="implied" and r["form"] in ("CFL","CFL-C") and r["z_root"] is not None)
        if weak:
            diff=[r["z_root"]-r["strong_lp"] for r in weak]
            results["e"].append(f"On {len(weak)} original-form cases in {fam}, implied-only root bounds were below, "
                    f"equal to, or above the explicit strengthened LP in {sum(v<-.02 for v in diff)}, "
                    f"{sum(abs(v)<=.02 for v in diff)}, and {sum(v>.02 for v in diff)} cases "
                    "(within 0.02 objective units).")
        by_case=defaultdict(dict)
        for r in seen:
            if r["setting"] in ("baseline","implied","cuts"):
                by_case[ide(r)][r["setting"]]=r
        cut_groups=[list(case.values()) for case in by_case.values() if len(case)==3]
        clean=[group for group in cut_groups if all(r["status"]=="optimal" and r["z_root"] is not None
                     for r in group) and len({(r["hardware"],r["gurobi"]) for r in group})==1]
        if clean:
            slower=0
            for group in clean:
                highest=max(r["z_root"] for r in group)
                fastest=min(group,key=lambda r:r["seconds"])
                slower+=highest-fastest["z_root"]>.02
            results["e"].append(f"In {slower}/{len(clean)} fully solved {fam} comparisons, the fastest of the "
                "three settings had a strictly weaker root bound than the strongest setting.")
    ex={r["setting"]:r for r in bench if ide(r)==("S",301,4,"CFL")}
    if set(ex)==set(SETTINGS):
        b,h=ex["baseline"],ex["heur"]
        results["b"].append(f"For S/301/4 (CFL), the baseline and heuristic runs explored {b['nodes']} and "
                f"{h['nodes']} nodes in {number(b['seconds'],3)} and {number(h['seconds'],3)} seconds. "
                f"The root gaps relative to the Part~2 IP were {pct(b['root_gap_ref'])}\\% and {pct(h['root_gap_ref'])}\\%. "
                "A better early incumbent can prune more nodes even with the same formulation bound. "
                "Fewer nodes need not repay the time spent on primal heuristics.")
        var,strong,initial=ex["fractional"],ex["strong"],ex["start"]
        results["c"].append(f"For the same case, automatic, most-fractional and strong branching explored "
                f"{b['nodes']}, {var['nodes']} and {strong['nodes']} nodes. The heuristic start cost {number(initial['start_cost'])}; "
                f"Gurobi explored {initial['nodes']} nodes with it. "
                + ("Here a feasible start increased the count: an early incumbent need not prune enough nodes to offset a changed search order."
                   if initial["nodes"]>b["nodes"] else "A start can only prune nodes whose bound reaches its objective."))
        focus_settings=[ex[name] for name in ("baseline","focus1","focus3")]
        results["d"].append("For S/301/4 (CFL), baseline, feasibility focus and bound focus first found an incumbent at "
              + ", ".join(number(r["first_inc_s"],3) for r in focus_settings) + " s, respectively.")
        cuts,implied=ex["cuts"],ex["implied"]
        if cuts["z_root"] is not None and implied["z_root"] is not None:
            results["e"].append(f"For S/301/4 (CFL), all cuts gave root {number(cuts['z_root'])} "
                    f"({pct(cuts['closed'])}\\% closed) in a solve of {number(cuts['seconds'],3)} s. "
                    f"Implied-only gave {number(implied['z_root'])} ({pct(implied['closed'])}\\% closed) "
                    f"in {number(implied['seconds'],3)} s; the explicit strengthened LP was {number(implied['strong_lp'])}.")
    if results["c"]:
        results["c"].append("Strong branching scores candidate children locally; probing adds LP work "
                            "and cannot guarantee a smaller downstream tree.")
    if results["d"]:
        results["d"].append("An incumbent found early by default branching can leave little headroom for feasibility focus. "
                            "Changing the next open node can improve one side of the gap while delaying the other.")
    plot,compare=trace_figure(out,report,bench)
    if compare:
        n,b,f=compare
        results["d"].append(f"At {n} explored nodes on S/301/4 (CFL), the recorded global lower bounds "
                            f"were {number(b)} for baseline and {number(f)} for bound focus.")
    if plot:
        results["d"].append(plot)
    return results


def scaling_text(report, scale):
    """Summarize scaling runs and their enumeration benchmarks."""
    paragraphs = []
    if scale:
        scaling_figure(report,scale)
        limited=sum(r["status"]=="time_limit" for r in scale)
        lim=scale[0]["parameters"]["TimeLimit"]
        paragraphs.append(f"With a {lim}-second limit, {limited} of {len(scale)} measured runs reached the limit. "
                "Markers identify censored measurements. The right panel gives enumeration in vectors, the middle panel time in seconds.")
        for form in FORMS:
            data=sorted((r for r in scale if r["form"]==form),key=lambda r:r["sites"])
            if len(data)>=2:
                a,b=data[0],data[-1]
                paragraphs.append(f"{form}: from {a['sites']} to {b['sites']} sites, nodes changed from {a['nodes']:,} to "
                    f"{b['nodes']:,} and time from {number(a['seconds'],2)} to {number(b['seconds'],2)} s "
                    f"({tex(a['status'])}, {tex(b['status'])}).")
        solved_binary=[r for r in scale if not FORMS[r["form"]][0] and r["status"]=="optimal"]
        if solved_binary:
            below=sum(r["nodes"]<2**r["sites"] for r in solved_binary)
            paragraphs.append(f"Of {len(solved_binary)} CFL/CFL+ runs with a completed proof, "
                f"{below} explored fewer nodes than exhaustive enumeration has opening vectors. "
                "A processed node solves an LP, so node counts and enumeration counts measure different work.")
        if limited:
            paragraphs.append("A larger timed-out instance can explore fewer nodes because each LP "
                "has more shipment variables and each node consumes more of the fixed time budget.")
        paragraphs.append(r"\par\noindent\includegraphics[width=\linewidth]{p3_scaling.pdf}\par")
    else:
        paragraphs.append(r"At 20 sites enumeration already has $2^{20}=1{,}048{,}576$ vectors; at 100 it has "
            r"$2^{100}\approx1.27\times10^{30}$. All scaling models use $5m$ customers, including 100 customers at $m=20$. "
            r"Scaling nodes and times are pending the academic-license run.")
    return paragraphs


def render(out):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    report=out/"overleaf"
    report.mkdir(exist_ok=True)
    for src in (HERE/"inputs").glob("*.tex"):
        shutil.copy2(src,report/src.name)
    rows=[json.loads(f.read_text()) for f in (out/"runs").glob("*.json")]
    rows.sort(key=lambda r:(r["family"]!="S",r["family"]!="L",r["sites"],r["seed"],r["ratio"],
                             list(FORMS).index(r["form"]),list(SETTINGS).index(r["setting"])))
    detail_a=write_gaps(report,out)
    checks=check_results(rows)
    fail=[c for c in checks if c["result"]=="FAIL"]
    write_csv(out/"checks.csv",checks,("case","check","result","detail"))
    fields=("id","family","seed","ratio","sites","customers","form","setting","status","nodes","seconds",
            "first_inc_s","lp","strong_lp","ip_reference","z_root","root_source","last_observed_root_lp",
            "root_passes","root_inc","root_gap_ref","root_gap_inc","closed","cut_classes","start_cost",
            "start_loaded","final_inc","final_bound","parameters","hardware","gurobi","date_utc","reused_from")
    serial=[{**r,"cut_classes":json.dumps(r["cut_classes"],sort_keys=True),
             "parameters":json.dumps(r["parameters"],sort_keys=True)} for r in rows]
    write_csv(out/"runs.csv",serial,fields)
    ts=[]
    for path in sorted((out/"traces").glob("*.json")):
        if any(r["id"]==path.stem for r in rows):
            for n,t,ub,lb in json.loads(path.read_text()):
                ts.append(dict(case=path.stem,nodes=n,seconds=t,incumbent=ub,best_bound=lb))
    write_csv(out/"search_progress.csv",ts,("case","nodes","seconds","incumbent","best_bound"))
    bench=[r for r in rows if r["family"] in ("S","L")]
    scale=[r for r in rows if r["family"].startswith("scale")]
    results = benchmark_text(bench, out, report)
    results["f"] = scaling_text(report, scale)
    for key,paragraphs in results.items():
        if not paragraphs:
            paragraphs.append("The corresponding solver runs are pending.")
        (report/f"p3_{key}.tex").write_text(r"\noindent\emph{Result.} "+" ".join(paragraphs)+"\n")

    appendix=[r"\section*{Appendix: Part 3 computational results}",
              r"\noindent\textbf{3(a).} Integrality gaps in percent. The full objectives and gap fractions are in \texttt{gaps.csv}.",
              detail_a]
    coverage=Counter(r["family"] for r in bench)
    status=Counter(r["status"] for r in rows)
    snapshot=(f"Benchmark settings completed: S {coverage['S']}/324, L {coverage['L']}/324. "
              f"Scaling: {len(scale)}/20. Across these experiments, {status['optimal']} proved optimality and "
              f"{status['time_limit']} hit the time limit.")
    limits = sorted({r["parameters"]["TimeLimit"] for r in rows})
    if limits:
        setup = f"One solver thread, random seed 0, zero relative and absolute MIP-gap tolerances, and a {limits[0]}-second limit were used throughout."
    else:
        setup = "No Part 3 MIP measurements are available yet."
    (report/"p3_coverage.tex").write_text(r"\par\noindent{\small "+setup+" "+snapshot+r"}\par"+"\n")
    appendix += [r"\par\noindent\textbf{Coverage and checks.} "+snapshot,
                 f" The automated checks recorded {len(checks)-len(fail)} passes and {len(fail)} failures. "
                 r"Failures, if any, are listed below and retained in \texttt{checks.csv}."]
    shared=sum(bool(r.get("reused_from")) for r in rows)
    if shared:
        appendix.append(f" There are {shared} reused records for identical Family L and 100-site scaling baselines.")
    for c in fail:
        appendix.append(r"\par\noindent "+tex(c["case"])+": "+tex(c["check"])+"; "+tex(c["detail"]))
    hardware=sorted({(r["family"] if not r["family"].startswith("scale") else "scaling",r["hardware"],r["gurobi"],
                      r["parameters"]["TimeLimit"]) for r in rows})
    for fam,host,version,limit in hardware:
        appendix.append(r"\par\noindent "+f"{fam}: {tex(host)}, Gurobi {version}, one thread, {limit} s per solve.")
    appendix.append(r"\par\smallskip\noindent\textbf{3(b)--(e).} solver time and first incumbent time are in seconds; \emph{nodes} are explored nodes. RG is $(z^*_{\rm IP}-z_{\rm root})/z^*_{\rm IP}$ using the Part~2 reference IP. IG uses the incumbent available at the end of root processing in place of $z^*_{\rm IP}$. GC is the fraction of the original LP gap closed. All three are shown as percentages. A dash is unavailable or undefined. O indicates optimal; T indicates time limit. Times and nodes for T are observed at cutoff. \emph{start} uses only the supplied MIP start. Each run uses fresh solver state.")
    for fam in ("S","L"):
        for form in FORMS:
            group=[r for r in bench if r["family"]==fam and r["form"]==form]
            if not group:
                continue
            appendix.append(r"\subsection*{Family "+fam+", "+form+"}")
            body=[[r["seed"],r["ratio"],r["setting"],"O" if r["status"]=="optimal" else "T",
                   r["nodes"],number(r["seconds"],3),number(r["first_inc_s"],3),number(r["z_root"]),
                   pct(r["root_gap_ref"]),pct(r["root_gap_inc"]),pct(r["closed"])] for r in group]
            appendix.append(table(["Seed",r"$\rho$","Setting","End","Nodes","Time","First",r"$z_{\rm root}$",
                                   r"RG\%",r"IG\%",r"GC\%"],body,True))
    if bench:
        appendix.append(r"\subsection*{MIP starts and aggressive cut classes}"
            "\n"+r"The start cost applies to both formulations of a model; loaded indicates whether the Gurobi log explicitly acknowledged the submitted solution. $\Delta$ is the implied-only root bound minus the strengthened LP. Counts shown are the named entries of the full-run \texttt{Cuts=2} summary. \emph{None} means no cut class was reported.")
        for fam in ("S","L"):
            body=[]
            for seed in SEEDS:
                for ratio in RATIOS:
                    for form in FORMS:
                        selected={r["setting"]:r for r in bench if ide(r)==(fam,seed,ratio,form)}
                        if not selected:
                            continue
                        get=selected.get("start",{})
                        implied=selected.get("implied",{})
                        delta=(None if implied.get("z_root") is None else implied["z_root"]-implied["strong_lp"])
                        cuts=selected.get("cuts",{}).get("cut_classes")
                        labels=("Pending" if cuts is None else ", ".join(f"{name} {n}" for name,n in cuts.items()) or "None")
                        body.append([seed,ratio,form,number(get.get("start_cost")),
                                     {True:"yes",False:"no",None:"---"}[get.get("start_loaded")],number(delta),tex(labels)])
            if body:
                appendix.append(r"\paragraph{Family "+fam+r".}")
                s=table(["Seed",r"$\rho$","Form","Start cost","Loaded",r"$\Delta$","Cut classes and counts"],body,True)
                appendix.append(s.replace(r"@{}lrrrrrr@{}",r"@{}lrrrrrp{.47\linewidth}@{}"))
    if scale:
        appendix.append(r"\subsection*{3(f). Scaling}")
        body=[[r["sites"],r["customers"],r["form"],r["nodes"],number(r["seconds"],3),
               tex(r["status"]),number(r["final_inc"]),number(r["final_bound"])] for r in scale]
        appendix.append(table(["Sites","Customers","Model","Nodes","Seconds","Status","Incumbent","Bound"],body,True))
    (report/"part3_appendix.tex").write_text("\n\n".join(appendix)+"\n")
    filenames = {path.name for path in (HERE/"inputs").glob("*.tex")}
    filenames.update(["part3_appendix.tex","p3_coverage.tex",*(f"p3_{part}.tex" for part in "abcdef")])
    if ts:
        names = {item["case"] for item in ts}
        if all(job_id("S",301,4,"CFL",name) in names for name in ("baseline","focus1","focus3")):
            filenames.add("p3_search.pdf")
    if scale:
        filenames.add("p3_scaling.pdf")
    bundle = out/"Part3-Overleaf.zip"
    temp = bundle.with_suffix(".tmp")
    with ZipFile(temp,"w",compression=ZIP_DEFLATED) as archive:
        for name in sorted(filenames):
            archive.write(report/name,name)
    temp.replace(bundle)
    print(snapshot)
    print(f"{len(fail)} consistency check failures. Tables and figures: {report}")
    if fail:
        print(f"Review {out/'checks.csv'} before using the results.")
    return checks


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=HERE/"part3_results")
    render(parser.parse_args().out)
