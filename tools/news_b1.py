"""Phase B.1 — optional pair-model experiment. Original news.py is unchanged."""
import argparse
import json
import re
import time
from pathlib import Path
from collections import defaultdict
from datetime import date
from .graph_api import GraphRepository
from .news_index import E5Encoder, SemanticIndex, LexicalIndex, node_records, digest, tokens, ROOT
from .news_recognizer import (HybridIndex, NewsRecognizer, EvidenceVerifier, group_episodes, features,
                              concepts, SCOPES, RU_CONCEPTS, segments)
from .news_claims import assertion, candidate_assertion, surprise_evidence, roles, affected_context, RATE_DONE
from .news_models import PairModel, prepare_models, Translator
from .news import read_benchmark, metrics, ratio, pairs

V2=ROOT/"benchmark/news_v2.jsonl"
V2_SHA="56d54404ded4d620f3ead773724eb573b825d1ad3187b0d7a5e76331e22d9cfc"
MODEL_CACHE=ROOT/"build/b1_models"

def read_v2(split):
    if digest(V2)!=V2_SHA:raise ValueError("Frozen benchmark v2 mismatch")
    rows=[json.loads(s) for s in V2.read_text(encoding="utf-8").splitlines()]
    return [r for r in rows if r["split"]==split]

def lexical_query(text):
    a,t=features(text)
    return text+" "+" ".join(RU_CONCEPTS[k] for k in sorted(a|t) if k in RU_CONCEPTS)

# Small cross-domain normalization for a predicate, not a list of event IDs.
# It is intentionally limited to general verb families absent from Phase B.
PREDICATES={
    "decrease":r"downgrad|lower|declin|пониж|сниж|сокращ|паден",
    "disruption":r"outage|disrupt|suspend|shutdown|halt|сбой|отключ|наруш|останов|приостанов",
    "increase":r"rais|lift|hike|increas|повыш|рост",
    "approval":r"approv|authoriz|одобр|разреш",
    "merge":r"buy|buys|acqui|merg|поглощ|слиян",
    "cancel":r"calls? off|abandon|terminat|cancel|отмен|срыв",
}
def predicates(text):
    return {k for k,v in PREDICATES.items() if re.search(v,text,re.I)}

def stems(text):
    return {w[:5] if len(w)>5 else w for w in tokens(text) if len(w)>3}

def normalized_lexical(lexical,text,translator,k=10):
    translated=translator.translate(text) if translator else text
    return lexical.retrieve(lexical_query(text)+" "+translated,k)

def identity(text):
    institutions=concepts(text,SCOPES)
    # Generic named spans, not a list of benchmark organisations. Exclude
    # headline verbs and fragments where all words are sentence-initial.
    names={m.group().casefold() for m in re.finditer(r"\b[A-Z][a-zA-Z0-9-]+(?:\s+[A-Z][a-zA-Z0-9-]+)*\b",text)
           if len(m.group())>=4}
    return {"institutions":sorted(institutions),"named_spans":sorted(names)}

class RecognizerB1(NewsRecognizer):
    def __init__(self,graph,index,reranker=None,nli=None,mode="nli",entail=.55,translator=None,lexical=None):
        super().__init__(graph,index);self.reranker=reranker;self.nli=nli;self.mode=mode;self.entail=entail;self.translator=translator;self.lexical=lexical

    def pool(self,text,k=30):
        pool=self.index.retrieve(text,k)
        if self.translator and self.mode=="aligned":
            translated=self.translator.translate(text)
            other=self.index.retrieve(translated,k)
            byid={c["event_id"]:c for c in pool}
            for c in other:
                eid=c["event_id"]
                if eid in byid:
                    byid[eid]["translated_rank"]=c["rank"]
                    byid[eid]["score"]+=.018/(1+c["rank"]/10)
                else:
                    c["translated_rank"]=c["rank"];c["retrieval_rank"]=None
                    c["score"]-=.025;byid[eid]=c
            pool=sorted(byid.values(),key=lambda c:(-c["score"],c["event_id"]))[:k]
        if self.reranker and self.mode!="selected":
            scores=self.reranker.score([((self.translator.translate(text) if self.translator else text),c["label"]) for c in pool])
            for c,score in zip(pool,scores):
                c["retrieval_rank"]=c["rank"];c["reranker_logit"]=score
            # Relevance reranker is not an entailment model. Keep hybrid prior.
            pool.sort(key=lambda c:(-(c["score"]+.012*c["reranker_logit"]),c["event_id"]))
        for i,c in enumerate(pool,1):c["rank"]=i
        return pool

    def recognize(self,text,source=None,top_k=10):
        source=source or {};pool=self.pool(text,max(30,top_k)) if text.strip() else []
        status,cue=assertion(text)
        if not pool:return {"recognition_status":"NO_MATCH","event_status":status,"events":[],"checks":[],"candidates":[]}
        geo=roles(self.graph,text);context=affected_context(geo)
        proof=[]
        # NLI sees original text as premise, original graph label as hypothesis.
        nli_scores=self.nli.score([((self.translator.translate(text) if self.translator else text),"Сообщается о событии: "+c["label"]+".") for c in pool]) if self.nli else [None]*len(pool)
        for c,nli in zip(pool,nli_scores):
            candidate_status,candidate_cue,claim=candidate_assertion(text,c["label"])
            check=self.verifier.assess(claim,c,candidate_status)
            hard=set(check["reasons"])-{"ACTION_NOT_SUPPORTED","SUBJECT_NOT_SUPPORTED","SPECIFIC_SUBJECT_NOT_ESTABLISHED","LOW_SEMANTIC_SIMILARITY"}
            na,nt=features(c["label"],True);qa,qt=features(text)
            if "surprise" in na:
                if not surprise_evidence(text):hard.add("SURPRISE_NOT_EXPLICIT")
                else:hard.discard("SURPRISE_NOT_EXPLICIT")
            if candidate_status=="DENIED":hard.add("NEGATED_ASSERTION")
            if status=="UNKNOWN" and nli and nli[0]>=.8:
                # Unknown status is not safe to activate merely via relevance.
                hard.add("MODALITY_UNRESOLVED")
            if "etf" in nt and "bitcoin" in qt and "bitcoin" not in nt:hard.add("INSTRUMENT_MISMATCH")
            if "bitcoin" in nt and "bitcoin" not in qt:hard.add("INSTRUMENT_MISMATCH")
            if context and self.graph.geography(c["event_id"],context["geo_id"])["context_status"]=="REFERENCE_MISMATCH":
                hard.add("REFERENCE_SCOPE_MISMATCH")
            if nli:
                check["nli"]={"entailment":nli[0],"neutral":nli[1],"contradiction":nli[2]}
                supported=not hard and nli[0]>=self.entail and nli[2]<.25 and c["cosine_similarity"]>=.72
                # Preserve explicit prior rule evidence for robust known cases;
                # NLI contradiction is a veto, not simply low relevance.
                if self.mode=="hybrid":supported=supported or (not hard and check["decision"]=="SUPPORTED" and nli[2]<.25)
            else:
                supported=not hard and check["decision"]=="SUPPORTED"
            if self.mode in ("aligned","selected"):
                translated=self.translator.translate(text)
                qa2,qt2=features(translated);qa|=qa2;qt|=qt2
                node=self.graph.get_event(c["event_id"])
                termset=set(tokens(c["scope"] or ""));queryset=set(tokens(text+" "+translated))
                upper={m.group() for m in re.finditer(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,4}\b",text)}
                acronyms={"".join(w[0] for w in m.split()).casefold() for m in upper}
                explicit_scope=bool(termset & (queryset|acronyms))
                bilingual_action=bool(qa & na)
                bilingual_subject=bool(qt & nt)
                # Relevance cannot override hard modality/contradiction gates.
                supported=not hard and ((check["decision"]=="SUPPORTED") or
                    (node.get("Node_Kind")=="PRIMARY_EVENT" and bilingual_action and (bilingual_subject or explicit_scope) and c["cosine_similarity"]>=.78 and c.get("reranker_logit",-99)>=-3))
                check["bilingual_evidence"]={"action":bilingual_action,"subject":bilingual_subject,"scope_overlap":explicit_scope}
                if self.mode=="selected":
                    # Original E5 ranking preserved. Auxiliary translation is
                    # evidence only; match metric and scope independently.
                    metric=node.get("Metric_or_Event") or c["label"].split(":")[0]
                    qpred=predicates(text+" "+translated);npred=predicates(metric)
                    shared=qpred&npred
                    metric_overlap=stems(metric)&stems(translated)
                    # Reference match indicates presence of node's scope, not affected geography.
                    scope_geo=any(self.graph.geography(c["event_id"],m["geo_id"])["context_status"]=="REFERENCE_MATCH" for m in geo)
                    scope_asset=bool(stems(node.get("Активы / экспозиция",""))&stems(text))
                    scope_ok=explicit_scope or scope_geo or scope_asset
                    root=node.get("Node_Kind")=="PRIMARY_EVENT"
                    # Explicit rate claim with named monetary authority and surprise.
                    rate_change=RATE_DONE.search(text)
                    rate_match=(bool(rate_change) and "ставк" in metric.casefold() and bool(concepts(text,SCOPES)&concepts(c["label"],SCOPES))
                                and bool(shared&{"increase","decrease"}))
                    # Rhetoric cannot be established from a rate action alone.
                    if rate_change and "риторик" in metric.casefold():hard.add("RATE_ACTION_IS_NOT_RHETORIC")
                    if rate_match and surprise_evidence(text) and "surprise" in na:
                        hard.discard("SURPRISE_NOT_EXPLICIT")
                    explicit=rate_match or (root and scope_ok and (bool(shared) or len(metric_overlap)>=2) and
                              (len(metric_overlap)>=1 or bool(shared&{"disruption","approval","merge","cancel"})))
                    supported=not hard and (check["decision"]=="SUPPORTED" or (explicit and c["cosine_similarity"]>=.76))
                    check["bilingual_evidence"].update({"metric_tokens":sorted(metric_overlap),"predicate":sorted(shared),
                        "scope_anchor":scope_ok,"rate_claim":bool(rate_match)})
            check["hard_reasons"]=sorted(hard)
            check["decision"]="SUPPORTED" if supported else "REVIEW_REQUIRED"
            check["assertion"]={"status":candidate_status,"cue":candidate_cue,"surprise":bool(surprise_evidence(text)),
                                "actions":sorted(qa),"subjects":sorted(qt),"candidate_actions":sorted(na),"candidate_subjects":sorted(nt)}
            check["retrieval_score"]=c["score"];check["reranker_logit"]=c.get("reranker_logit")
            proof.append(check)
        viable=[(c,p) for c,p in zip(pool,proof) if p["decision"]=="SUPPORTED"]
        def final_score(cp):
            c,p=cp;return c["score"]+.012*(c.get("reranker_logit",0))+.10*p.get("nli",{}).get("entailment",0)+.006*p["specificity"]
        viable.sort(key=lambda cp:(-final_score(cp),cp[0]["event_id"]))
        events=[]
        if viable and (len(viable)==1 or final_score(viable[0])-final_score(viable[1])>=.008):
            c,p=viable[0];ident=identity(text); event_status=p["assertion"]["status"]
            events.append({"event_id":c["event_id"],"graph_version":"4.4.1","recognition_status":"MATCHED","event_status":event_status,
                "actor":ident["institutions"][0] if len(ident["institutions"])==1 else None,
                "affected_region":context["name"] if context and context["role"]=="AFFECTED" else None,
                "affected_geo_id":context["geo_id"] if context and context["role"]=="AFFECTED" else None,
                "geographic_context_id":context["geo_id"] if context else None,
                "geography_role_status":"TEXT_CUE_ONLY" if context else "UNKNOWN","geo_mentions":geo,
                "participants":ident,"event_date":source.get("event_date"),"published_date":source.get("published_date"),
                "available_at":source.get("available_at"),"scope":c["scope"],"magnitude":None,
                "evidence":p["evidence"],"source":source,"proof":p,"alternatives":[x for x in pool if x!=c],
                "limitations":["REPORTED_NOT_INDEPENDENTLY_VERIFIED","GEOGRAPHY_ROLE_IS_NOT_EXPOSURE","SCORES_NOT_EVENT_PROBABILITIES"]})
        return {"recognition_status":"MATCHED" if events else "REVIEW_REQUIRED","event_status":status,
                "events":events,"candidates":pool[:top_k],"checks":proof,"limitations":["NO_AUTOMATIC_EXECUTION"]}

    def explore(self,text,source=None,top_k=10,depth=3):
        result=self.recognize(text,source,top_k);result["research"]=[]
        for e in result["events"]:
            if e["event_status"] in {"OCCURRED","ANNOUNCED","PLANNED","CANCELLED"}:
                result["research"].append({"event_id":e["event_id"],"event_status":e["event_status"],
                    "interpretation":"REPORTED_EVENT_HYPOTHESES" if e["event_status"]=="OCCURRED" else "CONDITIONAL_SCENARIO",
                    "exploration":self.graph.explore(e["event_id"],max_depth=depth,geography=e.get("geographic_context_id"))})
        return result

def group_b1(records,encoder=None):
    """Complete-link temporal groups; participant evidence plus semantic similarity."""
    entries=[]
    for r in records:
        for e in r.get("events",[]):
            try:day=date.fromisoformat(e.get("event_date") or e.get("published_date"))
            except (TypeError,ValueError):day=None
            text=" ".join(x["text"] for x in e["evidence"])
            entries.append((r.get("record_id"),e,day,text))
    vectors=encoder.encode([x[3] for x in entries],query=True) if encoder and entries else None
    def compatible(i,j):
        _,a,da,ta=entries[i];_,b,db,tb=entries[j]
        if a["event_id"]!=b["event_id"] or not da or not db or abs((da-db).days)>2:return False
        ga,gb=a.get("geographic_context_id") or a.get("affected_geo_id"),b.get("geographic_context_id") or b.get("affected_geo_id")
        if ga and gb and ga!=gb:return False
        ia,ib=a.get("participants",identity(ta)),b.get("participants",identity(tb))
        if ia["institutions"] and ib["institutions"] and not set(ia["institutions"])&set(ib["institutions"]):return False
        common=set(ia["named_spans"])&set(ib["named_spans"])
        overlap=len(set(tokens(ta))&set(tokens(tb)))/max(1,min(len(set(tokens(ta))),len(set(tokens(tb)))))
        sim=float(vectors[i]@vectors[j]) if vectors is not None else overlap
        return (bool(common or (ga and ga==gb) or set(ia["institutions"])&set(ib["institutions"])) and sim>=.82) or (overlap>=.55 and sim>=.86)
    groups=[]
    for i in range(len(entries)):
        group=next((g for g in groups if all(compatible(i,j) for j in g)),None)
        if group is None:groups.append([i])
        else:group.append(i)
    return [{"event_id":entries[g[0]][1]["event_id"],"status":"POSSIBLE_SAME_EPISODE_REVIEW",
             "sources":[{"record_id":entries[i][0],"source":entries[i][1]["source"],"evidence":entries[i][1]["evidence"]} for i in g]} for g in groups]

def evaluate(rows,recognizers,lexical,graph,encoder,full=False,translator=None):
    results={};details={}
    for name,rec in recognizers.items():
        records=[];out=[]
        for r in rows:
            src={k:r.get(k) for k in ("source","url","published_date","available_at")}
            start=time.perf_counter()
            if rec is None:
                ranking=[c["event_id"] for c in lexical.retrieve(lexical_query(r["text"])+" "+(translator.translate(r["text"]) if translator else ""),10)]
                pred=[];status=None;result=None
            else:
                result=rec.recognize(r["text"],src);ranking=[c["event_id"] for c in result["candidates"]]
                pred=[e["event_id"] for e in result["events"]];status=result.get("event_status")
            ms=(time.perf_counter()-start)*1000
            paths=0
            if result:
                records.append({"record_id":r["id"],**result})
            out.append({"record_id":r["id"],"episode_id":r["episode_id"],"gold_retrieval":r["retrieval_event_ids"],"gold_final":r["acceptable_event_ids"],"gold_status":r["event_status"],"ranking":ranking,"predicted":pred,"status":status,"ms":round(ms,3),"paths":paths})
        groups=(group_episodes(records) if name=="phase_b" else group_b1(records,encoder)) if rec else []
        gold=set();predicted=set()
        for ep in {r["episode_id"] for r in rows}:
            gold|=pairs([r["id"] for r in rows if r["episode_id"]==ep and r["acceptable_event_ids"]])
        for g in groups:predicted|=pairs([x["record_id"] for x in g["sources"]])
        m=metrics(out);m.pop("matched_events_with_paths")
        positive_eps={r["episode_id"] for r in rows if r["acceptable_event_ids"]}
        correct_eps={r["episode_id"] for r in out if set(r["predicted"])&set(r["gold_final"])}
        m["episode_positive_recall"]=ratio(len(correct_eps),len(positive_eps))
        m["pair_precision"]=ratio(len(gold&predicted),len(predicted));m["pair_recall"]=ratio(len(gold&predicted),len(gold))
        results[name]={"metrics":m,"rows":out,"groups":groups}
        if full:details[name]=records
    return {"records":len(rows),"episodes":len({r["episode_id"] for r in rows}),"models":results,"details":details}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--cache",type=Path,default=ROOT/"build/semantic-news");p.add_argument("--pair-cache",type=Path,default=MODEL_CACHE);p.add_argument("--threads",type=int,default=6)
    p.add_argument("--mode",choices=["phase_b","rules","rerank","nli","hybrid","aligned","selected"],default="selected")
    p.add_argument("--entail",type=float,default=.55)
    sub=p.add_subparsers(dest="command",required=True);prep=sub.add_parser("prepare-models");prep.add_argument("--only",nargs="+",choices=["en-ru","ru-en","nli","nli_strong","rerank"])
    b=sub.add_parser("benchmark");b.add_argument("--split",choices=["dev","test","v1","regression"],default="dev");b.add_argument("--output",type=Path,required=True);b.add_argument("--methods",default="phase_b,lexical,rules,rerank,nli,hybrid,aligned,selected");b.add_argument("--full",action="store_true")
    for action in ("recognize","explore"):
        q=sub.add_parser(action);q.add_argument("--text",required=True);q.add_argument("--depth",type=int,default=3);q.add_argument("--output",type=Path);q.add_argument("--published-date");q.add_argument("--event-date");q.add_argument("--available-at");q.add_argument("--source");q.add_argument("--url")
    args=p.parse_args()
    if args.command=="prepare-models":prepare_models(args.pair_cache,args.only);return
    graph=GraphRepository.load();nodes=node_records(graph);enc=E5Encoder(args.cache,args.threads);base=SemanticIndex(graph,nodes,enc,args.cache);index=HybridIndex(base,graph)
    methods=args.methods.split(",") if args.command=="benchmark" else [args.mode]
    rerank=PairModel(args.pair_cache,"rerank",args.threads) if any(m in methods for m in ("rerank","aligned")) else None
    nli=PairModel(args.pair_cache,"nli",args.threads) if any(m in methods for m in ("nli","hybrid")) else None
    translator=Translator(args.pair_cache,args.threads) if any(m in methods for m in ("lexical","aligned","selected")) else None
    rs={m:None if m=="lexical" else NewsRecognizer(graph,index) if m=="phase_b" else RecognizerB1(graph,index,rerank if m in ("rerank","aligned") else None,nli if m in ("nli","hybrid") else None,m,args.entail,translator if m in ("aligned","selected") else None) for m in methods}
    if args.command=="benchmark":
        rows=read_benchmark("test") if args.split=="v1" else read_benchmark("regression")+read_v2("regression") if args.split=="regression" else read_v2(args.split)
        result=evaluate(rows,rs,LexicalIndex(nodes),graph,enc,args.full,translator)
    else:
        rec=rs[args.mode];source={k:getattr(args,k) for k in ("source","url","published_date","available_at","event_date")};result=rec.explore(args.text,source,depth=args.depth) if args.command=="explore" else rec.recognize(args.text,source)
    out=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if args.output:args.output.write_text(out,encoding="utf-8")
    else:print(out)

if __name__=="__main__":main()
