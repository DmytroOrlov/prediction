"""Offline semantic-news experiments; no changes to pilot or graph."""
import argparse
import itertools
import json
import statistics
import sys
import time
from pathlib import Path

try:
    from .graph_api import GraphRepository
    from .news_index import DEFAULT_CACHE, ROOT, E5Encoder, SemanticIndex, LexicalIndex, download_model, node_records, digest
    from .news_recognizer import HybridIndex, NewsRecognizer, group_episodes
except ImportError:
    from graph_api import GraphRepository
    from news_index import DEFAULT_CACHE, ROOT, E5Encoder, SemanticIndex, LexicalIndex, download_model, node_records, digest
    from news_recognizer import HybridIndex, NewsRecognizer, group_episodes

BENCHMARK = ROOT / "benchmark/news_v1.jsonl"
BENCHMARK_SHA = "faabc1a09bbe38760939a1053a64648fb4aafcec02619f9f3d791a68f0c77157"


def read_benchmark(split):
    if digest(BENCHMARK) != BENCHMARK_SHA:
        raise ValueError("Frozen benchmark checksum differs")
    rows = [json.loads(line) for line in BENCHMARK.read_text(encoding="utf-8").splitlines()]
    return [r for r in rows if split == "all" or r["split"] == split]


def legacy(text, row):
    # The existing pilot is intentionally specialized in ACP/BSEE documents.
    sys.path.insert(0, str(ROOT / "pilot"))
    try:
        from extract import extract
        src = {"Panama Canal Authority": "ACP", "BSEE": "BSEE"}.get(row["source"], "NEWS")
        _, facts = extract({"source": src, "title": row["headline"]}, text)
    finally:
        sys.path.pop(0)
    return list(dict.fromkeys(f["candidate"] for f in facts if f.get("candidate")))


def ratio(num, den):
    return {"numerator": num, "denominator": den, "value": num / den if den else None}


def metrics(rows):
    positives = [r for r in rows if r["gold_retrieval"]]
    negative = [r for r in rows if not r["gold_final"]]
    matches = [(r, p) for r in rows for p in r["predicted"]]
    statuses = [r for r in rows if r["status"] is not None]
    return {
        **{f"recall_at_{k}": ratio(sum(bool(set(r["ranking"][:k]) & set(r["gold_retrieval"])) for r in positives), len(positives)) for k in (1, 5, 10)},
        "final_precision": ratio(sum(p in r["gold_final"] for r, p in matches), len(matches)),
        "final_exact_record_accuracy": ratio(sum(set(r["predicted"]) == set(r["gold_final"]) for r in rows), len(rows)),
        "positive_final_accuracy": ratio(sum(bool(set(r["predicted"]) & set(r["gold_final"])) for r in rows if r["gold_final"]), sum(bool(r["gold_final"]) for r in rows)),
        "negative_false_match": ratio(sum(bool(r["predicted"]) for r in negative), len(negative)),
        "status_accuracy": ratio(sum(r["status"] == r["gold_status"] for r in statuses), len(statuses)),
        "matched_events_with_paths": ratio(sum(r["paths"] for r in rows), len(matches)),
        "latency_ms_mean": statistics.mean(r["ms"] for r in rows) if rows else None,
        "latency_ms_median": statistics.median(r["ms"] for r in rows) if rows else None,
        "api_cost_usd": 0,
    }


def pairs(ids):
    return {tuple(sorted(pair)) for pair in itertools.combinations(set(ids), 2)}


def run_benchmark(graph, base, hybrid, lexical, split, depth=2):
    rows = read_benchmark(split)
    results = {m: [] for m in ("legacy_regex", "bm25", "e5", "e5_verified")}
    detailed, recognized = [], []
    recognizer = NewsRecognizer(graph, hybrid)
    paths_cache = {}
    def paths(event, geo=None):
        key = (event, geo)
        if key not in paths_cache:
            result = graph.explore(event, max_depth=depth, geography=geo)
            assert all(not p["execution_allowed"] for p in result["causal_paths"])
            paths_cache[key] = result
        return paths_cache[key]
    for row in rows:
        source = {k: row[k] for k in ("source", "url", "published_date", "available_at")}
        for method in results:
            started = time.perf_counter()
            result = None
            if method == "legacy_regex":
                ranking = legacy(row["text"], row); predicted = ranking[:1]
            elif method in ("bm25", "e5"):
                index = lexical if method == "bm25" else base
                ranking = [c["event_id"] for c in index.retrieve(row["text"], 10)]
                predicted = ranking[:1]  # deliberately forced top-1 baseline
            else:
                result = recognizer.recognize(row["text"], source)
                ranking = [c["event_id"] for c in result["candidates"]]
                predicted = [e["event_id"] for e in result["events"]]
            elapsed = (time.perf_counter() - started) * 1000
            status = result.get("event_status") if result else None
            n_paths = 0
            if result:
                recognized.append({"record_id": row["id"], **result})
                exploration = []
                for e in result["events"]:
                    r = paths(e["event_id"], e["affected_geo_id"])
                    n_paths += bool(r["causal_paths"])
                    exploration.append({"event_id": e["event_id"], "geo_id": e["affected_geo_id"], "path_count":len(r["causal_paths"])})
                detailed.append({"record_id": row["id"], "episode_id":row["episode_id"], "recognition":result, "research_refs":exploration})
            else:
                n_paths = sum(bool(paths(p)["causal_paths"]) for p in predicted)
            results[method].append({"record_id": row["id"], "episode_id": row["episode_id"],
                "gold_retrieval": row["retrieval_event_ids"], "gold_final": row["acceptable_event_ids"],
                "gold_status": row["event_status"], "ranking": ranking, "predicted": predicted,
                "status": status, "paths": n_paths, "ms": round(elapsed, 3)})
    groups = group_episodes(recognized)
    gold_pairs = set()
    for episode in {r["episode_id"] for r in rows}:
        gold_pairs |= pairs([r["id"] for r in rows if r["episode_id"] == episode and r["acceptable_event_ids"]])
    predicted_pairs = set()
    for group in groups:
        predicted_pairs |= pairs([s["record_id"] for s in group["sources"]])
    report = {"split":split, "benchmark_sha256":BENCHMARK_SHA, "graph_sha256":graph.sha256,
              "records":len(rows), "episodes":len({r["episode_id"] for r in rows}),
              "methods":{k:metrics(v) for k,v in results.items()}, "rows":results,
              "deduplication":{"pair_precision":ratio(len(gold_pairs & predicted_pairs),len(predicted_pairs)),
                               "pair_recall":ratio(len(gold_pairs & predicted_pairs),len(gold_pairs)),
                               "groups":groups},
              "api_cost_usd":0, "depth":depth,
              "limitations":["TOP1_IS_FORCED_FOR_RETRIEVAL_BASELINES","LATENCY_EXCLUDES_INDEX_LOAD_AND_EXPLORATION","NO_CAUSAL_EXECUTION"]}
    full = {"records":detailed, "explorations":[v for k,v in paths_cache.items() if any(
        x["event_id"]==k[0] and x["geo_id"]==k[1] for d in detailed for x in d["research_refs"])],"groups":groups}
    return report,full


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=DEFAULT_CACHE)
    parser.add_argument("--threads",type=int,default=6)
    sub = parser.add_subparsers(dest="command",required=True)
    for action in ("prepare-model","build-index"):
        sub.add_parser(action)
    for action in ("retrieve","recognize","explore"):
        p = sub.add_parser(action)
        inp = p.add_mutually_exclusive_group(required=True)
        inp.add_argument("--text"); inp.add_argument("--file",type=Path)
        p.add_argument("--method", choices=("lexical","embedding","hybrid"),default="hybrid")
        p.add_argument("--top-k",type=int,default=10)
        p.add_argument("--depth",type=int,default=3)
        p.add_argument("--published-date");p.add_argument("--available-at");p.add_argument("--event-date")
        p.add_argument("--source");p.add_argument("--url")
        p.add_argument("--output",type=Path)
    p = sub.add_parser("benchmark")
    p.add_argument("--split",choices=("dev","test","regression","all"),default="test")
    p.add_argument("--depth",type=int,default=2)
    p.add_argument("--output",type=Path);p.add_argument("--full-output",type=Path)
    args = parser.parse_args()
    if args.command=="prepare-model":
        download_model(args.cache);return
    started=time.perf_counter()
    graph=GraphRepository.load();nodes=node_records(graph)
    lexical=LexicalIndex(nodes)
    if getattr(args,"method",None)=="lexical":
        index=lexical
    else:
        encoder=E5Encoder(args.cache,args.threads)
        base=SemanticIndex(graph,nodes,encoder,args.cache,build=args.command=="build-index")
        if args.command=="build-index":
            print(f"Indexed {len(nodes)} nodes in {time.perf_counter()-started:.2f}s");return
        hybrid=HybridIndex(base,graph)
        index=base if getattr(args,"method",None)=="embedding" else hybrid
    load_seconds=time.perf_counter()-started
    if args.command=="benchmark":
        out,full=run_benchmark(graph,base,hybrid,lexical,args.split,args.depth)
        out["load_seconds"]=load_seconds
        if args.full_output:
            args.full_output.write_text(json.dumps(full,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    else:
        text=args.text if args.text is not None else args.file.read_text(encoding="utf-8")
        source={k:getattr(args,k) for k in ("source","url","published_date","available_at","event_date")}
        rec=NewsRecognizer(graph,index)
        if args.command=="retrieve":out=rec.retrieve(text,args.top_k)
        elif args.command=="recognize":out=rec.recognize(text,source,args.top_k)
        else:out=rec.explore(text,source,args.top_k,args.depth)
    rendered=json.dumps(out,ensure_ascii=False,indent=2)+"\n"
    if args.output:args.output.write_text(rendered,encoding="utf-8")
    else:print(rendered,end="")


if __name__=="__main__":
    main()
