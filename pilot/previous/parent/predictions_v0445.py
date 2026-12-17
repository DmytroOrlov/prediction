"""Historical pilot v0.4.4.5: retrospective dated-source replay (not genuine vintage or trading model)."""
from pathlib import Path
from datetime import date,timedelta
from functools import lru_cache
import argparse,calendar,csv,hashlib,json,math,statistics,sys

ROOT=Path(__file__).resolve().parent
VERSION="v0.4.4.5"
POLICY="RETROSPECTIVE_PILOT_NOT_OUT_OF_SAMPLE"
SCOPE="GEO:AREA:PANAMA"
METRIC="MET:PA_OCEANGOING_DAILY_AVG"
INPUT_METRIC="MET:PA_BOOKING_SLOTS_DAILY"
UNIT="transits/day"
AGG="TOTAL_DIVIDED_BY_CALENDAR_DAYS"

def load(name): return json.loads((ROOT/name).read_text(encoding="utf-8-sig"))
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def day(s):
    if not isinstance(s,str) or len(s)!=10:raise ValueError("ISO civil date required: YYYY-MM-DD")
    return date.fromisoformat(s)
def month_bounds(m):
    if not isinstance(m,str) or len(m)!=7:raise ValueError("YYYY-MM required")
    s=day(m+"-01");return s,s+timedelta(days=calendar.monthrange(s.year,s.month)[1])
def read_data():
    return load("historical_contract_v0445.json"),load("historical_sources_v0445.json"),load("historical_policy_v0445.json"),load("historical_observations_v0445.json")
def source_map(sources):
    out={}
    for s in sources:
        sid=s["source_id"]
        if sid in out:raise ValueError("duplicate source: "+sid)
        if day(s["available_date_assumed"])!=day(s["document_date"])+timedelta(days=1):raise ValueError("expected D+1 proxy availability")
        out[sid]=s
    return out
def visible_record(r,sources,cutoff):
    """Filter by both document date and assumed date at day granularity."""
    d=day(r["available_date_assumed"])
    if d>cutoff:return False  # no later payload enters calculation
    src=sources[r["source_id"]]
    if r["available_date_assumed"]!=src["available_date_assumed"]:raise ValueError("record/source availability mismatch")
    d0=day(src["document_date"])
    if d0>cutoff:return False
    if "document_date" in r and r["document_date"]!=src["document_date"]:raise ValueError("document date mismatch")
    if "source_date" in r and r["source_date"]!=src["document_date"]:raise ValueError("observation date mismatch")
    return True
def unique_records(rr,key):
    out={}
    for x in rr:
        i=x[key]
        if i in out and canonical(x)!=canonical(out[i]):raise ValueError("conflicting duplicate "+i)
        out[i]=x
    return list(out.values())
def valid_observation(o):
    if (o["scope_id"],o["metric_id"],o["unit"],o["aggregation"],o["raw_unit"])!=(SCOPE,METRIC,UNIT,AGG,"oceangoing_transits"):return False
    s,e=day(o["period_start"]),day(o["period_end_exclusive"])
    if month_bounds(s.strftime("%Y-%m"))!=(s,e):raise ValueError("observation must be entire calendar month")
    if day(o["source_date"])<e:raise ValueError("outcome document before period closed")
    if type(o["raw_count"]) is not int or o["raw_count"]<0:raise ValueError("nonnegative integer total required")
    return True
def obs_value(o):return o["raw_count"]/(day(o["period_end_exclusive"])-day(o["period_start"])).days
@lru_cache(maxsize=1)
def graph_mapping():
    """Present-day namespace reference, not historical availability evidence."""
    with (ROOT/"nodes.csv").open(encoding="utf-8-sig",newline="") as f:templates={x["Event_ID"]:x["Событие / триггер"] for x in csv.DictReader(f) if x["Event_ID"] in ("E0527","E0528")}
    with (ROOT/"geo_entities_v0441.csv").open(encoding="utf-8-sig",newline="") as f:geo=next(x for x in csv.DictReader(f) if x["Geo_ID"]==SCOPE)
    if set(templates)!={"E0527","E0528"}:raise ValueError("parent templates missing")
    return {"reference_only":True,"template_labels":templates,"geo_id":geo["Geo_ID"],"geo_name":geo["Name_RU"],"snapshot_date":geo["Snapshot_date"],"note":"Retrospective mapping only; historical snapshot not available."}
def seal(report):
    report["run_id"]="HIST-"+digest(report)[:24]
    report["sha256"]=digest(report)
    return report
def verify_report(r):
    q=dict(r);h=q.pop("sha256",None)
    if h!=digest(q):raise ValueError("frozen run digest mismatch")
    rid=q.pop("run_id",None)
    if rid!="HIST-"+digest(q)[:24] or q.get("version")!=VERSION or q.get("policy")!=POLICY:raise ValueError("version or run ID mismatch")
def forecast(month,cutoff=None,data=None):
    contract,src,pol,obs=data if data is not None else read_data()
    if month not in contract["target_months"]:raise ValueError("outside fixed pilot target set")
    start,end=month_bounds(month);cut=day(cutoff) if cutoff else start
    if cut>start:raise ValueError("forecast cutoff cannot follow target start")
    ss=source_map(src)
    vis=unique_records([x for x in pol if visible_record(x,ss,cut)],"record_id")
    days=[];used={}
    r={"version":VERSION,"policy":POLICY,"mode":"HISTORICAL_RECONSTRUCTION","target_month":month,
       "cutoff_local_date":str(cut),"timezone":"America/Panama (date-level only)","period_start":str(start),"period_end_exclusive":str(end),
       "metric_id":METRIC,"scope_id":SCOPE,"unit":UNIT,"aggregation":AGG,"input_metric_id":INPUT_METRIC,
       "model_rule":contract["model_rule"],"baseline_rule":contract["baseline_rule"],"availability_rule":contract["cutoff_rule"],
       "reference_mapping":graph_mapping(),"status":"BLOCKED","reason":None,"proxy_prediction":None,"baseline_prediction":None,
       "daily_schedule":[],"policy_records":[],"baseline_observation":None,"sources_used":[],"input_record_hashes":{},
       "engine_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"contract_sha256":digest(contract),
       "downstream":{"terminal_lng":"BLOCKED_UNBOUND","electricity":"BLOCKED_UNBOUND","industrial_output":"BLOCKED_UNBOUND","prices":"BLOCKED_UNBOUND","trade_signal":None},
       "calibration_updated":False,"graph_write":False,"actual_target_used":False}
    def block(reason):r["reason"]=reason;return seal(r)
    for i in range((end-start).days):
        d=start+timedelta(days=i);eligible=[]
        for x in vis:
            if (x["scope_id"],x["input_metric_id"],x["unit"])!=(SCOPE,INPUT_METRIC,"booking_slots/day"):continue
            if type(x["booking_slots_daily"]) is not int or x["booking_slots_daily"]<0:raise ValueError("invalid booking slots")
            if x["event_template_id"] not in ("E0527","E0528"):raise ValueError("unsupported event template")
            lo=day(x["effective_from"]);hi=day(x["effective_to_exclusive"]) if x["effective_to_exclusive"] else None
            if hi is not None and hi<=lo:raise ValueError("bad policy interval")
            if lo<=d and (hi is None or d<hi):eligible.append(x)
        if not eligible:return block("NO_POLICY_COVERAGE_FOR_"+str(d))
        latest=max(x["document_date"] for x in eligible)
        candidate=[x for x in eligible if x["document_date"]==latest]
        if len({x["booking_slots_daily"] for x in candidate})!=1:return block("CONFLICTING_SAME_DAY_POLICY")
        chosen=sorted(candidate,key=lambda x:x["record_id"])[0]
        used[chosen["record_id"]]=chosen
        days.append({"date":str(d),"slots":chosen["booking_slots_daily"],"policy_record_id":chosen["record_id"]})
    # Baseline uses the latest COMPLETE prior period whose dated report was already available.
    eligible_obs=unique_records([x for x in obs if visible_record(x,ss,cut) and valid_observation(x) and day(x["period_end_exclusive"])<=cut],"observation_id")
    if not eligible_obs:return block("NO_AVAILABLE_BASELINE")
    prev=max(x["period_end_exclusive"] for x in eligible_obs)
    latest=[x for x in eligible_obs if x["period_end_exclusive"]==prev]
    if len(latest)!=1:return block("AMBIGUOUS_BASELINE")
    base=latest[0];r.update(status="CALCULATED_RECONSTRUCTED",daily_schedule=days,policy_records=[used[k] for k in sorted(used)],
        proxy_prediction=sum(x["slots"] for x in days)/len(days),baseline_prediction=obs_value(base),
        baseline_observation=base)
    sids={x["source_id"] for x in used.values()}|{base["source_id"]}
    r["sources_used"]=[ss[k] for k in sorted(sids)]
    # Only the actual dated records consumed, not the full future-containing data file.
    r["input_record_hashes"]={x["record_id"]:digest(x) for x in used.values()}|{base["observation_id"]:digest(base)}
    return seal(r)
def score(run,asof,data=None):
    verify_report(run);cut=day(asof)
    if cut<day(run["cutoff_local_date"]):raise ValueError("score cutoff precedes forecast cutoff")
    contract,src,pol,obs=data if data is not None else read_data();ss=source_map(src)
    r={"version":VERSION,"run_id":run["run_id"],"frozen_sha256":run["sha256"],"target_month":run["target_month"],"score_cutoff_local_date":asof,
       "policy":POLICY,"status":"BLOCKED" if run["status"]!="CALCULATED_RECONSTRUCTED" else "OUTCOME_NOT_AVAILABLE",
       "actual":None,"actual_count":None,"proxy_prediction":run["proxy_prediction"],"baseline_prediction":run["baseline_prediction"],
       "proxy_error":None,"baseline_error":None,"proxy_absolute_error":None,"baseline_absolute_error":None,"actual_observation":None,"source":None}
    if run["status"]!="CALCULATED_RECONSTRUCTED":return r
    rows=unique_records([o for o in obs if visible_record(o,ss,cut) and valid_observation(o) and o["period_start"]==run["period_start"] and o["period_end_exclusive"]==run["period_end_exclusive"]],"observation_id")
    if len(rows)>1:r["status"]="AMBIGUOUS_OUTCOME";return r
    if not rows:return r
    o=rows[0];val=obs_value(o);pe=run["proxy_prediction"]-val;be=run["baseline_prediction"]-val
    r.update(status="SCORED_RECONSTRUCTED",actual=val,actual_count=o["raw_count"],proxy_error=pe,baseline_error=be,proxy_absolute_error=abs(pe),baseline_absolute_error=abs(be),actual_observation=o,source=ss[o["source_id"]])
    return r
def batch(data=None,score_cutoff="2024-06-11"):
    d=data if data is not None else read_data();runs=[];scores=[]
    for m in d[0]["target_months"]:
        r=forecast(m,data=d);runs.append(r);scores.append(score(r,score_cutoff,data=d))
    scored=[s for s in scores if s["status"]=="SCORED_RECONSTRUCTED"]
    summary={"policy":POLICY,"months_planned":len(runs),"months_scored":len(scored),"independent_episodes":1,
       "metric_id":METRIC,"unit":UNIT,"aggregation":"UNWEIGHTED_MEAN_ACROSS_MONTHS","proxy_mae":None,"baseline_mae":None,
       "relative_mae_reduction":None,"proxy_bias":None,"baseline_bias":None,"proxy_wins":0,
       "out_of_sample":False,"calibration_updated":False}
    if scored:
        pa=statistics.mean(s["proxy_absolute_error"] for s in scored);ba=statistics.mean(s["baseline_absolute_error"] for s in scored)
        summary.update(proxy_mae=pa,baseline_mae=ba,relative_mae_reduction=(1-pa/ba if ba else None),
            proxy_bias=statistics.mean(s["proxy_error"] for s in scored),baseline_bias=statistics.mean(s["baseline_error"] for s in scored),
            proxy_wins=sum(s["proxy_absolute_error"]<s["baseline_absolute_error"] for s in scored))
    return {"summary":summary,"frozen_runs":runs,"scores":scores}
def dump(obj,out):
    if out:
        with Path(out).open("x",encoding="utf-8") as f:json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
    else:print(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("forecast");a.add_argument("--month",required=True);a.add_argument("--cutoff");a.add_argument("--out")
    a=sub.add_parser("score");a.add_argument("--run",required=True);a.add_argument("--as-of",required=True);a.add_argument("--out")
    a=sub.add_parser("batch");a.add_argument("--score-cutoff",default="2024-06-11");a.add_argument("--out")
    a=sub.add_parser("synthetic-demo");a.add_argument("args",nargs=argparse.REMAINDER)
    args=p.parse_args()
    try:
        if args.cmd=="synthetic-demo":
            import predictions_v0444
            sys.argv=[sys.argv[0]]+args.args;predictions_v0444.main();return
        if args.cmd=="forecast":obj=forecast(args.month,args.cutoff)
        elif args.cmd=="score":obj=score(json.loads(Path(args.run).read_text(encoding="utf-8")),args.as_of)
        else:obj=batch(score_cutoff=args.score_cutoff)
        dump(obj,args.out)
    except (ValueError,TypeError,KeyError,OSError) as exc:print("INPUT_ERROR:",exc,file=sys.stderr);sys.exit(2)
if __name__=="__main__":main()
