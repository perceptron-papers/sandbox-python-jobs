import json, time
import floo_sandbox as floo

LOG = {"phase": 1, "events": []}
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
    out = "".join(p.stdout) if p.stdout else ""
    err = "".join(p.stderr) if p.stderr else ""
    return p.returncode, out, err

csv_text = open("fixture.csv").read()
R = "/bench"
app = timed("app_lookup", lambda: floo.App.lookup("perceptron-benchmark", create_if_missing=True))
t0 = time.time()
sb = floo.Sandbox.create(app=app, timeout=3600)
ev("sandbox_create", seconds=round(time.time() - t0, 3), sandbox_id=sb.object_id)
LOG["sandbox_id"] = sb.object_id

timed("make_dir", lambda: sb.filesystem.make_directory(R))
timed("write_csv", lambda: sb.filesystem.write_text(csv_text, f"{R}/sales.csv"))
chart_script = '''
import csv, json
rows = list(csv.DictReader(open("/bench/sales.csv")))
total_rev = round(sum(float(r["revenue_usd"]) for r in rows), 2)
total_units = sum(int(r["units"]) for r in rows)
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    days = [r["day"][5:] for r in rows]
    revs = [float(r["revenue_usd"]) for r in rows]
    plt.figure(figsize=(8, 4))
    plt.bar(days, revs)
    plt.title("Daily revenue (fictional fixture)")
    plt.ylabel("USD")
    plt.tight_layout()
    plt.savefig("/bench/chart.png")
    engine = "matplotlib " + matplotlib.__version__
except ImportError:
    engine = "matplotlib-missing"
    open("/bench/chart.png", "wb").write(b"")
json.dump({"total_revenue_usd": total_rev, "total_units": total_units, "rows": len(rows), "engine": engine}, open("/bench/summary.json", "w"))
print("total_revenue_usd", total_rev, "total_units", total_units, "engine", engine)
'''
timed("write_script", lambda: sb.filesystem.write_text(chart_script, f"{R}/make_chart.py"))

t0 = time.time()
rc, out, err = run(sb, "python3", "-c", "import sys, importlib.util; print(sys.version.split()[0]); print('matplotlib', bool(importlib.util.find_spec('matplotlib')))")
ev("exec_python_check_coldstart", seconds=round(time.time() - t0, 3), rc=rc, stdout=out.strip(), stderr=err.strip()[:300])

rc, out, err = run(sb, "bash", "-c", "nohup python3 -c \"import time; n=0\nwhile True:\n    n+=1\n    open('/bench/heartbeat.log','a').write(str(n)+' '+str(int(time.time()))+chr(10))\n    time.sleep(10)\" >/dev/null 2>&1 & echo started")
ev("heartbeat_started", rc=rc, stdout=out.strip())

t0 = time.time()
rc, out, err = run(sb, "python3", f"{R}/make_chart.py")
ev("exec_make_chart", seconds=round(time.time() - t0, 3), rc=rc, stdout=out.strip(), stderr=err.strip()[:500])

lst = timed("list_files_after_run", lambda: sb.filesystem.list_files(R))
ev("files_after_run", files=[getattr(f, "path", str(f)) for f in lst])
summ = timed("read_summary", lambda: sb.filesystem.read_text(f"{R}/summary.json"))
ev("summary_json", content=summ.strip())
png = sb.filesystem.read_bytes(f"{R}/chart.png")
ev("chart_png", bytes=len(png), is_png=png[:4] == b"\x89PNG")
hb = sb.filesystem.read_text(f"{R}/heartbeat.log")
ev("heartbeat_before_gap", lines=hb.strip().splitlines())

json.dump(LOG, open("phase1-log.json", "w"), indent=1)
print("PHASE1 DONE sandbox", sb.object_id)
