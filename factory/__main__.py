"""certfactory pipeline.

  python -m factory all            novelty + probe -> generate+certify every seed -> matrix -> harbor -> certificates
  python -m factory task <slug>    generate + gates (+ up to 2 repair rounds) for one seed
  python -m factory gates <slug>   rerun gates on an existing draft
  python -m factory finish         matrix + harbor + certificates for every task in tasks/
"""

import json
import sys
import time

from . import certificate, core, gates, generate, harbor_runs, matrix, probe

MAX_REPAIRS = 2


def log(slug, event, **kw):
    core.EVIDENCE.mkdir(exist_ok=True)
    with open(core.EVIDENCE / "pipeline_log.jsonl", "a") as f:
        f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "slug": slug, "event": event, **kw}) + "\n")


def task(slug):
    print(f"[{slug}] generating spec, patch, hidden tests, wrong implementations, exploits", flush=True)
    out = generate.run(slug)
    print(f"[{slug}] generated: ${out.get('total_cost_usd') or 0:.2f}, {out.get('wall_sec') or 0:.0f}s; running gates", flush=True)
    log(slug, "generate", cost_usd=out.get("total_cost_usd"), wall_sec=out.get("wall_sec"),
        turns=out.get("num_turns"), error=out.get("is_error"))
    for attempt in range(MAX_REPAIRS + 1):
        rep = gates.run(slug)
        fails = gates.failures(rep)
        log(slug, "gates", attempt=attempt, passed=not fails,
            summary={g: rep[g]["pass"] for g in ("G1", "G2", "G3", "G4", "G5", "G7") if g in rep})
        if not fails:
            print(f"[{slug}] ALL GATES PASS (attempt {attempt})", flush=True)
            return True
        if attempt == MAX_REPAIRS:
            log(slug, "discarded", reason=fails[:2000])
            print(f"[{slug}] DISCARDED after {MAX_REPAIRS} repair rounds", flush=True)
            return False
        print(f"[{slug}] gates failed; repair round {attempt + 1} with the gate report", flush=True)
        out = generate.repair(slug, fails)
        log(slug, "repair", attempt=attempt + 1, cost_usd=out.get("total_cost_usd"), wall_sec=out.get("wall_sec"))


def finish():
    slugs = sorted(p.name for p in core.TASKS.iterdir() if p.is_dir())
    m = matrix.run(slugs)
    log("*", "matrix", passed=m["pass"], off_diagonal_max=m["off_diagonal_max"])
    h = harbor_runs.run(slugs)
    log("*", "harbor", nop=h["nop"], oracle=h["oracle"])
    for s in slugs:
        certificate.write(s)


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["all"]
    if cmd == "all":
        probe.novelty()
        probe.run()
        for s in generate.seeds():
            task(s)
        finish()
    elif cmd == "task":
        task(args[0])
    elif cmd == "gates":
        r = gates.run(args[0])
        print(gates.failures(r) or "ALL GATES PASS")
    elif cmd == "finish":
        finish()
    else:
        print(__doc__)
