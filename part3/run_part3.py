"""Run the nine course settings and the scaling experiment; each solve checkpoints separately."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import sys

import numpy as np

from cfl_data import family as make_family, generate
from part3_core import (FORMS, HERE, RATIOS, SEEDS, SETTINGS, SIZES, Instance, benchmarks,
                        cut_list, gap_fraction, job_id, write_json)


def valid_bound(value):
    return float(value) if abs(value) < 1e90 and np.isfinite(value) else None


class SearchLog:
    def __init__(self, variables, coefficients, collect_trace):
        self.variables = variables
        self.coefficients = coefficients
        self.collect_trace = collect_trace
        self.trace = []
        self.best = self.bound = self.first_time = self.root_inc = None
        self.root_passes = 0
        self.root_lp = None
        self.branched = False
        self.error = None

    def record(self, nodes, seconds, incumbent, bound, final=False):
        if not self.collect_trace:
            return
        if incumbent is not None:
            self.best = incumbent if self.best is None else min(self.best, incumbent)
        if bound is not None:
            self.bound = bound if self.bound is None else max(self.bound, bound)
        if final or not self.trace or [self.best, self.bound] != self.trace[-1][2:]:
            self.trace.append([int(nodes), float(seconds), self.best, self.bound])

    def __call__(self, model, where):
        from gurobipy import GRB
        cb = GRB.Callback
        try:
            if where == cb.MIPNODE:
                n = model.cbGet(cb.MIPNODE_NODCNT)
                if n > 0:
                    self.branched = True
                elif model.cbGet(cb.MIPNODE_STATUS) == GRB.OPTIMAL:
                    # Actual relaxation objective at the last root cut pass, not the final tree bound.
                    x = np.asarray(model.cbGetNodeRel(self.variables))
                    self.root_lp = float(np.sum(self.coefficients * x))
                    self.root_passes += 1
            elif where == cb.MIPSOL:
                n, t = model.cbGet(cb.MIPSOL_NODCNT), model.cbGet(cb.RUNTIME)
                value = float(model.cbGet(cb.MIPSOL_OBJ))
                if self.first_time is None:
                    self.first_time = float(t)
                if n == 0:
                    self.root_inc = value if self.root_inc is None else min(self.root_inc, value)
                self.record(n, t, value, valid_bound(model.cbGet(cb.MIPSOL_OBJBND)))
            elif where == cb.MIP:
                n = model.cbGet(cb.MIP_NODCNT)
                if n >= 1 and model.cbGet(cb.MIP_NODLFT) > 0:
                    self.branched = True
                if self.collect_trace:
                    self.record(n, model.cbGet(cb.RUNTIME), valid_bound(model.cbGet(cb.MIP_OBJBST)),
                                valid_bound(model.cbGet(cb.MIP_OBJBND)))
        except Exception as exc:
            # Gurobi prints and swallows callback exceptions unless we propagate them after optimize().
            self.error = exc
            model.terminate()


class PyomoTemplate:
    """Translate the existing Pyomo model once, then use an unsolved copy for each setting."""
    def __init__(self, instance, form):
        import pyomo.environ as pyo
        from cfl_model import build_cfl
        self.instance = instance
        self.modular, self.strong = FORMS[form]
        self.pyomo = build_cfl(instance.data, modular=self.modular, strengthened=self.strong)
        self.solver = pyo.SolverFactory("gurobi_persistent")
        self.solver.set_instance(self.pyomo)
        m = self.pyomo
        self.base = self.solver._solver_model
        self.base.update()
        indices = self.solver._pyomo_var_to_solver_var_map
        self.flows = np.array([[indices[m.x[i,j]].index for j in m.J] for i in m.I])
        choices = [m.s, m.ell] if self.modular else [m.y]
        self.openings = np.array([[indices[v[i]].index for v in choices] for i in m.I])
        self.coefficients = np.asarray(self.base.getAttr("Obj"))
        self.start_open, self.start_ship = instance.greedy()
        self.start_cost, initial_check = instance.audit(self.start_open, self.start_ship, self.strong)
        if max(initial_check.values()) > 1e-7:
            raise ValueError(f"Infeasible heuristic start: {initial_check}")

    def close(self):
        self.solver.close()

    def solve(self, setting, options, log_path, track):
        from gurobipy import GRB
        from cfl_model import GUROBI_SETTINGS
        parameters = {**GUROBI_SETTINGS, **options, **SETTINGS[setting]}
        with self.base.copy() as model:
            model.Params.LogToConsole = 0
            model.Params.OutputFlag = 1
            # LogFile appends by default. Give each attempt its own initially empty file.
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text("")
            model.Params.LogFile = str(log_path)
            for key, val in parameters.items():
                model.setParam(key, val)
            variables = model.getVars()
            if setting == "start":
                values = np.zeros(len(variables))
                values[self.openings], values[self.flows] = self.start_open, self.start_ship
                model.setAttr("Start", variables, values.tolist())
            tracker = SearchLog(variables, self.coefficients, track)
            model.optimize(tracker)
            if tracker.error is not None:
                raise tracker.error
            if model.Status == GRB.INTERRUPTED:
                raise KeyboardInterrupt
            status = {GRB.OPTIMAL: "optimal", GRB.TIME_LIMIT: "time_limit"}.get(model.Status)
            if status is None:
                raise RuntimeError(f"Solver returned status {model.Status}. See {log_path}")
            obj = float(model.ObjVal) if model.SolCount else None
            bound = valid_bound(model.ObjBoundC)
            n, sec = int(model.NodeCount), float(model.Runtime)
            tracker.record(n, sec, obj, bound, final=True)
            if status == "optimal" and n <= 1:
                root, source, root_inc = bound, "closed_at_root", obj
            elif tracker.branched or n > 1:
                root, source, root_inc = tracker.root_lp, "last_root_relaxation", tracker.root_inc
                if root is None:
                    source = "root_end_unobserved"
            else:
                root, source, root_inc = None, "root_end_unobserved", None
            audit, obj_difference = {}, None
            if obj is not None:
                solution = np.array(model.getAttr("X", variables))
                computed, audit = self.instance.audit(solution[self.openings], solution[self.flows], self.strong)
                obj_difference = abs(computed - obj)
            result = dict(status=status, nodes=n, seconds=sec, first_inc_s=tracker.first_time,
                          final_inc=obj, final_bound=bound, z_root=root, root_source=source,
                          root_passes=tracker.root_passes, root_inc=root_inc,
                          last_observed_root_lp=tracker.root_lp, start_cost=self.start_cost if setting == "start" else None,
                          max_violations=audit, objective_error=obj_difference, parameters=parameters)
        log_text = log_path.read_text(errors="replace")
        result["cut_classes"] = cut_list(log_text)
        result["start_loaded"] = (("Loaded user MIP start" in log_text or
                                   "User MIP start produced solution" in log_text) if setting == "start" else None)
        return result, tracker.trace


def machine():
    # Portable machine description; exclude hostnames, usernames and all licence fields.
    return f"{platform.system()} {platform.machine()} ({os.cpu_count()} logical CPUs)"


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", choices=("all","bench","scale","report"), default="all")
    p.add_argument("--family", nargs="+", choices=("S","L"), default=["S","L"])
    p.add_argument("--seed", nargs="+", type=int, choices=SEEDS, default=SEEDS)
    p.add_argument("--ratio", nargs="+", type=int, choices=RATIOS, default=RATIOS)
    p.add_argument("--form", nargs="+", choices=FORMS, default=list(FORMS))
    p.add_argument("--setting", nargs="+", choices=SETTINGS, default=list(SETTINGS))
    p.add_argument("--sizes", nargs="+", type=int, choices=SIZES, default=SIZES)
    p.add_argument("--seconds", type=int, default=60, help="Common per-solve time limit (default 60).")
    p.add_argument("--out", type=Path, default=HERE/"part3_results")
    p.add_argument("--skip-report", action="store_true", help=argparse.SUPPRESS)
    return p.parse_args()


def run(args):
    import gurobipy as gp
    if not os.environ.get("GRB_LICENSE_FILE") and (Path.home()/"gurobi.lic").is_file():
        os.environ["GRB_LICENSE_FILE"] = str(Path.home()/"gurobi.lic")
    if args.seconds <= 0:
        raise SystemExit("--seconds must be positive")
    result_dir = args.out / "runs"
    result_dir.mkdir(parents=True, exist_ok=True)
    ref = benchmarks()
    options = dict(TimeLimit=args.seconds, Threads=1, Seed=0, MIPGap=0.0, MIPGapAbs=0.0)
    digest = hashlib.sha256()
    for filename in ("cfl_data.py","cfl_model.py","part2c_results.csv"):
        digest.update((HERE/filename).read_bytes())
    protocol = {"schema":1,"options":options,"inputs":digest.hexdigest()}
    manifest = args.out/"protocol.json"
    if manifest.exists() and json.loads(manifest.read_text()) != protocol:
        raise SystemExit("This results folder uses different settings or inputs. Use a different --out path.")
    write_json(manifest, protocol)
    groups = []
    if args.stage in ("all","bench"):
        groups.extend((fam, seed, ratio, form, args.setting) for fam in args.family
                      for seed in args.seed for ratio in args.ratio for form in args.form)
    if args.stage in ("all","scale"):
        groups.extend((f"scale{size}",301,4,form,["baseline"]) for size in args.sizes for form in args.form)
    total = sum(len(settings) for *_, settings in groups)
    queued = reused = done = shared = 0
    for fam, seed, ratio, form, settings in groups:
        modular, strong = FORMS[form]
        template = None
        scale = fam.startswith("scale")
        try:
            for setting in settings:
                queued += 1
                case = job_id(fam,seed,ratio,form,setting)
                checkpoint = result_dir / (case+".json")
                if checkpoint.exists():
                    if json.loads(checkpoint.read_text()).get("id") != case:
                        raise ValueError(f"Invalid saved case: {checkpoint}")
                    reused += 1
                    continue
                # Family L is generate(100, 500, ratio, seed). These baselines coincide.
                if fam in ("scale100","L") and (seed,ratio,setting)==(301,4,"baseline"):
                    other="L" if fam=="scale100" else "scale100"
                    source=result_dir/(job_id(other,seed,ratio,form,setting)+".json")
                    if source.exists():
                        prior=json.loads(source.read_text())
                        if (prior["hardware"]==machine() and prior["gurobi"]==".".join(map(str,gp.gurobi.version()))
                                and not prior.get("reused_from")):
                            prior.update(id=case,family=fam,reused_from=prior["id"])
                            write_json(checkpoint,prior)
                            print(f"[{queued}/{total}] {case}: reused identical {other} baseline.",flush=True)
                            shared+=1
                            continue
                log_path = args.out/"logs"/(case+".log")
                print(f"[{queued}/{total}] {case} ({args.seconds}s limit)",flush=True)
                if template is None:
                    if scale:
                        size = int(fam[5:])
                        data = generate(size,5*size,ratio,seed)
                    else:
                        data = make_family(fam,ratio,seed)
                    template = PyomoTemplate(Instance(data,modular),form)
                bench_family = "L" if fam == "scale100" else fam
                benchmark = ref.get((bench_family,seed,ratio,"CFL-C" if modular else "CFL"))
                r, trace = template.solve(setting, options, log_path,
                                          fam=="S" and seed==301 and ratio==4 and form=="CFL"
                                          and setting in ("baseline","focus1","focus3"))
                r.update(id=case, family=fam, seed=seed, ratio=ratio, form=form, setting=setting,
                         sites=len(data["I"]), customers=len(data["J"]), hardware=machine(),
                         gurobi=".".join(map(str,gp.gurobi.version())), date_utc=datetime.datetime.now(
                             datetime.timezone.utc).isoformat(timespec="seconds"))
                lp = benchmark[int(strong)] if benchmark else None
                ip = benchmark[2] if benchmark else None
                root, incumbent = r["z_root"], r["root_inc"]
                r.update(lp=lp, strong_lp=benchmark[1] if benchmark else None, ip_reference=ip,
                         root_gap_ref=(ip-root)/ip if ip is not None and root is not None else None,
                         root_gap_inc=(incumbent-root)/abs(incumbent) if incumbent and root is not None else None,
                         closed=gap_fraction(lp,root,ip) if benchmark else None)
                if trace:
                    write_json(args.out/"traces"/(case+".json"), trace)
                write_json(checkpoint, r)
                done += 1
                print(f"    {r['status']}, {r['nodes']:,} nodes, {r['seconds']:.2f}s",flush=True)
        except gp.GurobiError as exc:
            if exc.errno == 10010:
                raise SystemExit(f"Gurobi reported a size-limited license on {case}. Activate your academic "
                                 "license in this environment and rerun the same command. "
                                 "Completed cases are already saved.") from None
            raise
        finally:
            if template is not None:
                template.close()
    print(f"Saved {done} new solves; reused {reused} completed cases and {shared} identical baselines.",flush=True)


def main():
    args = cli()
    args.out = args.out.expanduser().resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out/".run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(f"Another run is writing to {args.out}.") from None
        try:
            if args.stage != "report":
                run(args)
        except KeyboardInterrupt:
            print("Interrupted. Completed checkpoints will be reused on the next run.",file=sys.stderr)
            raise SystemExit(130)
        if not args.skip_report:
            from part3_report import render
            render(args.out)


if __name__ == "__main__":
    main()
