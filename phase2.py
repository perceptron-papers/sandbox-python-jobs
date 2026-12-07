import json, time
import floo_sandbox as floo

LOG = {"phase": 2, "events": []}
def ev(name, **kw):
    e = {"t_wall": time.time(), "name": name, **kw}
    LOG["events"].append(e)
    print(json.dumps(e), flush=True)

def timed(name, fn):
    t0 = time.time()
    r = fn()
    ev(name, seconds=round(time.time() - t0, 3))
    return r

def run(sb, *args):
    p = sb.exec(*args)
    p.wait()
    return p.returncode, ("".join(p.stdout) if p.stdout else ""), ("".join(p.stderr) if p.stderr else "")

SID = json.load(open("phase1-log.json"))["sandbox_id"]
sb = timed("from_id", lambda: floo.Sandbox.from_id(SID))
ev("sandbox_id", id=SID)

lst = timed("list_files_after_gap", lambda: sb.filesystem.list_files("/bench"))
ev("files_after_gap", files=[getattr(f, "path", str(f)) for f in lst])
summ = timed("read_summary_after_gap", lambda: sb.filesystem.read_text("/bench/summary.json"))
ev("summary_after_gap", content=summ.strip())
png = timed("read_chart_after_gap", lambda: sb.filesystem.read_bytes("/bench/chart.png"))
ev("chart_after_gap", bytes=len(png), is_png=png[:4] == b"\x89PNG")
hb = sb.filesystem.read_text("/bench/heartbeat.log")
ev("heartbeat_after_gap", lines=hb.strip().splitlines())

# follow-up job: recompute from the CSV inside the sandbox and compare to summary
follow = '''
import csv, json
rows = list(csv.DictReader(open("/bench/sales.csv")))
total_rev = round(sum(float(r["revenue_usd"]) for r in rows), 2)
total_units = sum(int(r["units"]) for r in rows)
s = json.load(open("/bench/summary.json"))
print("recomputed", total_rev, total_units)
print("summary", s["total_revenue_usd"], s["total_units"])
print("MATCH" if (total_rev == s["total_revenue_usd"] and total_units == s["total_units"]) else "MISMATCH")
'''
sb.filesystem.write_text(follow, "/bench/followup.py")
t0 = time.time()
rc, out, err = run(sb, "python3", "/bench/followup.py")
ev("exec_followup_resume", seconds=round(time.time() - t0, 3), rc=rc, stdout=out.strip(), stderr=err.strip()[:300])

t0 = time.time()
rc, out, err = run(sb, "bash", "-c", "ps aux | grep -c '[h]eartbeat'; ps aux | grep '[t]ime' | head -3; ls /proc | grep -E '^[0-9]+$' | head -20")
ev("exec_ps_check", seconds=round(time.time() - t0, 3), rc=rc, stdout=out.strip()[:600])

json.dump(LOG, open("phase2-log.json", "w"), indent=1)
print("PHASE2 DONE")
