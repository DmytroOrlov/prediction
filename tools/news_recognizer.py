"""Conservative retrieval + independent bilingual evidence gates; research only."""
from collections import defaultdict
from datetime import date
import re
try:
    from .news_index import tokens, candidate
except ImportError:
    from news_index import tokens, candidate

# Reusable concept vocabulary, not Event_ID rules or geographic/politician exceptions.
# Stems intentionally cover both languages. Model ranks all nodes independently.
ACTIONS = {
    "restrict": r"sanction|blockade|embargo|\bban(?:s|ned)?\b|restrict|curb|запрет|квот|санкци|эмбарго|огранич",
    "tariff": r"tariffs?|dut(?:y|ies)|пошлин|тариф",
    "increase": r"\brais[ei]|\bhike|\bincreas|\brise|\brose|\bsurg|\bjump|\bgrow|\bbuild\b|\bboost|higher|рост|повыш|увелич|накоплен",
    "decrease": r"\bcut(?:s|ting)?\b|\breduc|\blower|\bdecreas|\bfall|\bfell|\bdrop|\bslas|\bshrink|снижен|снижает|сокращ|паден|уменьш",
    "repeal": r"repeal|\blift(?:s|ed|ing)?\b|\bremove|\babolish|\bend(?:s|ed)?\b|отмен|сняти|смягчен",
    "cancel": r"abandon|terminat|\bcancel|\bscrap|shelv|\bdump|\bcollapse|\bfailed\b|срыв|отмен|прекращ|провал",
    "merge": r"merger|\bmerge|\bacquir|\bacquisition|takeover|take over|\bbuy\b|\bbought\b|\bM&A\b|поглощ|слияни|сделк",
    "approval": r"\bapprov|\bauthoriz|\bcleared\b|\bpermits?\b|одобрен|разрешен",
    "disruption": r"shutdown|shut down|\boutage|\boffline\b|\bhalt|\binterrupt|\bshortage|\bdisrupt|\bfire\b|\bstrike|дефицит|нарушен|останов|сокращение доступн|ограничение транзита",
    "restore": r"\brecover|\brestor|\bresume|\breopen|normaliz|восстанов|нормализац",
    "strike": r"\bstrike|walk(?:ing)? off|picket|забастов",
    "ruling": r"\brul(?:e|es|ed|ing)\b|\bjudge\b|\bcourt\b|\bverdict|антимонопольн|решени|судеб",
    "devaluation": r"devalu|\bdepreciat|девальв|ослаблен",
    "outflow": r"outflow|withdrawal|bleed|отток",
    "inflow": r"inflow|приток",
    "damage": r"damage|\bdestruct|\bdevastat|ущерб|разруш",
    "surprise": r"unexpected|surpris|emergency|more than expected|less than expected|above (?:consensus|expectations)|below (?:consensus|expectations)|bigger-than-expected|неожидан|выше ожид|ниже ожид|выше консенсус|ниже консенсус",
    "start": r"\bbegin|\bstart|go on strike|went on strike|\bextends?\b|начало|расширение",
    "end": r"\bend(?:s|ed)?\b|\bsettle|\bresolve|завершен|урегулирован|нормализац",
    "refusal": r"\breject|\brefus|\bden(?:y|ied|ial)|\bsuspend|отказ|приостанов",
    "announcement": r"\bannounce|\border(?:s|ed|ing)?\b|\bsigns?\b|\bto acquire\b|объявлен|введен",
}
TOPICS = {
    "oil": r"\boil\b|\bcrude\b|petroleum|нефт",
    "energy": r"\benergy\b|\boil\b|\bcrude\b|\bgas\b|\blng\b|electricity|энерг|нефт|\bгаз|спг",
    "gas_lng": r"\blng\b|liquefied natural gas|natural gas|спг|газ\b",
    "shipping": r"shipping|tankers?|\bships?\b|\bvessels?\b|\bport\b|dockworker|canal|судн|танкер|фрахт|\bпорт|канал|перевоз",
    "transit": r"\bcanal\b|transit|booking slots|ship crossings|транзит|канал|слот",
    "labor": r"dockworker|port worker|\bstrike|unionized|забастов|работник",
    "rates": r"interest rates?|benchmark rate|key rate|federal funds rate|ставк",
    "currency": r"\bpeso\b|\bcurrency\b|exchange rate|\bforex\b|валют|курс",
    "inflation": r"inflation|consumer prices|\bcpi\b|инфляц|потребительск.*цен",
    "inventories": r"\bstocks?\b|stockpile|inventor|запас",
    "bank": r"\bbank(?:s|ing)?\b|банк",
    "semiconductor": r"\bchips?\b|semiconductor|microchip|полупровод|чип",
    "vehicle": r"electric (?:cars?|vehicles?)|\bevs?\b|электромобил",
    "metal": r"\bmetals?\b|alumin(?:um|ium)|\bcopper\b|\bnickel\b|\bsteel\b|металл|алюмини|никел|мед[ьи]|стал",
    "steel": r"\bsteel\b|стал",
    "rice": r"\brice\b|\bрис\b",
    "gene": r"gene therap|gene edit|\bcrispr\b|генн.*терап",
    "obesity": r"obesity|weight loss|weight-loss|weight management|ожирен",
    "pharma": r"\bdrug\b|medication|therap|\bfda\b|фарма|препарат|терап",
    "search_platform": r"search engine|online search|internet search|web search|\bgoogle\b|поисков.*платформ",
    "competition": r"antitrust|monopol|антимонопольн|монопол",
    "earthquake": r"earthquake|\bquake\b|землетряс",
    "bitcoin": r"bitcoin|\bbtc\b|биткоин",
    "etf": r"\betfs?\b|exchange-traded fund",
    "debt": r"\bdebt\b|долг",
    "fiscal": r"fiscal|stimulus|бюджет|фискальн",
    "export": r"\bexports?\b|\bexporting\b|экспорт",
    "import": r"\bimports?\b|\bimporting\b|импорт",
}
ACT_PATTERNS={k:re.compile(v,re.I) for k,v in ACTIONS.items()}
TOP_PATTERNS={k:re.compile(v,re.I) for k,v in TOPICS.items()}
SCOPE_PATTERNS={
    "fed": r"federal reserve|\bfed\b|\bfomc\b|фрс",
    "ecb": r"european central bank|\becb\b|ецб",
    "boj": r"bank of japan|\bboj\b|банк японии",
    "boe": r"bank of england|\bboe\b|банк англии",
    "pboc": r"people.s bank of china|\bpboc\b|народный банк китая",
}
SCOPES={k:re.compile(v,re.I) for k,v in SCOPE_PATTERNS.items()}


def concepts(text,patterns):
    return {k for k,p in patterns.items() if p.search(text or "")}

GENERIC_TOPICS={"energy","shipping","export","import","pharma","metal","fiscal","bank"}
RU_CONCEPTS={
    "restrict":"запрет ограничение санкции эмбарго","tariff":"повышение пошлин",
    "increase":"рост повышение","decrease":"снижение сокращение","repeal":"отмена снятие",
    "cancel":"отмена срыв","merge":"слияние поглощение","approval":"одобрение разрешение",
    "disruption":"остановка нарушение доступности","restore":"восстановление",
    "strike":"забастовка","ruling":"судебное антимонопольное решение","devaluation":"девальвация валюты",
    "outflow":"отток","inflow":"приток","damage":"экономический ущерб","surprise":"неожиданное выше ожиданий",
    "oil":"нефть нефтяной экспорт","energy":"энергоносители","gas_lng":"природный газ СПГ",
    "shipping":"морские перевозки танкеры","transit":"ограничение транзита прохода",
    "labor":"работники транспорт порт","rates":"ключевая процентная ставка","currency":"валютный курс",
    "inflation":"инфляция индекс потребительских цен","inventories":"коммерческие запасы",
    "bank":"банки","semiconductor":"полупроводниковые чипы","vehicle":"электромобили",
    "metal":"металлы","steel":"сталь","rice":"рис","gene":"генная терапия","obesity":"препараты для ожирения",
    "pharma":"лекарственные препараты","search_platform":"поисковая платформа",
    "competition":"антимонопольное решение","earthquake":"землетрясение","bitcoin":"биткоин",
    "etf":"ETF","debt":"государственный долг","fiscal":"бюджет","export":"экспорт","import":"импорт",
}
OPPOSITES=[("increase","decrease"),("inflow","outflow"),("restrict","repeal"),
           ("disruption","restore"),("start","end"),("approval","refusal")]


def features(text, label=False):
    a=concepts(text.split(":",1)[0] if label else text,ACT_PATTERNS)
    t=concepts(text,TOP_PATTERNS)
    if not label and "transit" in t and ("decrease" in a or "disruption" in a):
        a.update(("restrict","disruption"))
    if not label and "strike" in a and "end" not in a:
        a.add("start")
    return a,t


def opposing(q,n):
    return any((a in n and b in q and a not in q) or (b in n and a in q and b not in q) for a,b in OPPOSITES)


class HybridIndex:
    """E5 cosine + transparent language-independent concept evidence, all nodes."""
    def __init__(self, base, graph):
        self.base=base;self.graph=graph;self.np=base.np;self.nodes=base.nodes
        self.model=base.model+"+bilingual-concepts-v1"
        self.features=[features(n["Событие / триггер"],True) for n in self.nodes]
        self.scopes=[concepts(n["Событие / триггер"],SCOPES) for n in self.nodes]
        self.geo_ids=[]
        for n in self.nodes:
            b=graph.geography(n["Event_ID"])["binding"] or {}
            self.geo_ids.append(set((b.get("Geo_IDs") or "").split("|"))-{""})

    def retrieve(self,text,top_k=10):
        if not text.strip():return []
        np=self.np
        qa,qt=features(text)
        qs=concepts(text,SCOPES)
        geos=geo_mentions(self.graph,text)
        geo_ids={g["geo_id"] for g in geos}
        aug=" ".join(RU_CONCEPTS[k] for k in sorted(qa|qt) if k in RU_CONCEPTS)
        # Keep model output separate from transparent feature rank; no probabilities.
        raw=self.base.matrix@self.base.encoder.encode([text],query=True)[0]
        if aug:
            vect=self.base.encoder.encode([text+" | "+aug],query=True)[0]
            expanded=self.base.matrix@vect
        else:expanded=raw
        scores=0.65*raw+0.35*expanded
        for i,(na,nt) in enumerate(self.features):
            sa=qa&na;st=qt&nt
            score=(0.035 if sa else 0)+(0.02 if st else 0)+0.018*min(3,len(st-GENERIC_TOPICS))
            if sa and st:score+=0.025
            if opposing(qa,na):score-=0.075
            if self.scopes[i]:
                score+=0.065 if self.scopes[i]&qs else (-0.08 if qs else 0)
            if geo_ids&self.geo_ids[i]:score+=0.04
            if self.nodes[i].get("Node_Kind") in ("PRIMARY_EVENT","RARE_SCENARIO"):score+=0.025
            scores[i]+=score
        order=np.argsort(-scores,kind="stable")[:top_k]
        return [candidate(self.nodes[i],rank,scores[i],self.model,raw[i]) for rank,i in enumerate(order,1)]



STATUS_RULES = [
    ("DENIED", r"\bden(?:y|ies|ied)\b|\bno direct\b|\bnot (?:imposed|approved|occurred)\b|опроверг|отрица"),
    ("CANCELLED", r"abandon|terminat|\bcancel|\bscrap|shelv|\bdumps? sale\b|срыв|отмен"),
    ("DISCUSSED", r"\bin talks\b|\bdiscuss|\bmulls?\b|\bconsider(?:s|ing)?\b|\bstudying\b|обсужд|рассматрива"),
    ("ANNOUNCED", r"\bannounce|\border(?:s|ed|ing)?\b|\bsign(?:s|ed)?\b|\bmoves? to\b|\bto acquire\b|\bsets duties\b|\bhits .*? tariffs\b|\bto impose\b|\btake action\b|\bto slash\b|объяв|подписа|постанов"),
    ("PLANNED", r"\bto announce\b|\bplans? to\b|\bpropos|\bwill\b|\bto restrict\b|\bthreatens? to\b|планиру|намерен|предстоит"),
    ("POTENTIAL_CONSEQUENCE", r"\bcould\b|\bmight\b|\bmay\b|\brisk(?:s|ing)?\b|может|возможн"),
    ("OCCURRED", r"\bapprov|\bbans?\b|\bcut(?:s)?\b|\bdevalues?\b|\brises?\b|\brose\b|\bincreased?\b|\breduced?\b|\bjump|\bbuild\b|\boutflows?\b|\bwithdrawal|\bbleed|\bstrike\b|\bshutdown\b|\boutage\b|\brul(?:e|es|ed|ing)\b|\bjudge\b|\bhalt|\bshut down|\brestrict|\bprohibited\b|\bmerger\b|\blower\b|\bprices (?:rose|rise)\b|\bgo on strike\b|\bwent on strike\b|одобр|вступил|произош|подтверж|снизил|повысил|рост|сократ"),
]
# Future announcement must not be mistaken for an announcement already issued.
FUTURE_ANNOUNCE=re.compile(r"\bto announce\b|\bwill announce\b|\bplans? to announce\b",re.I)


def status_of(text):
    first=text.strip()
    if FUTURE_ANNOUNCE.search(first):
        return "PLANNED",FUTURE_ANNOUNCE.search(first).group()
    # Main assertion first, not subordinate forecasts after a comma.
    main=re.split(r", (?:risking|threatening|drawing|as |amid |a standoff)|; ",first,maxsplit=1,flags=re.I)[0]
    for status,pattern in STATUS_RULES:
        m=re.search(pattern,main,re.I)
        if m:
            return status,m.group()
    return "UNKNOWN",None


def segments(text):
    parts=[s.strip() for s in re.split(r"\n+|;\s+|(?<=[.!?])(?<![A-Z]\.)\s+(?=[A-ZА-Я])",text) if s.strip()]
    out=[]
    for p in parts:
        if out and len(p)<18:
            out[-1]+=" "+p
        else:
            out.append(p)
    return out or [text]


def geo_mentions(graph,text):
    # Match exact reference labels/aliases on spans. Do not equate mentioning a
    # jurisdiction with occurrence or exposure. Country adjective fallback is
    # mechanical (suffix), not a geopolitical event rule.
    words=list(re.finditer(r"[^\W_]+(?:[-'][^\W_]+)*",text,re.UNICODE))
    found={}
    for i,w in enumerate(words):
        for j in range(min(i+4,len(words)),i,-1):
            span=text[w.start():words[j-1].end()]
            if len(span)<3 and not (span.isupper() and len(span)==2):
                continue
            if len(span.split())==1 and not (span[0].isupper() or any("а"<=ch.casefold()<="я" for ch in span)):
                continue
            entity=graph.resolve_geography(span)
            if not entity and j==i+1 and span[0].isupper() and len(span)>5:
                for suffix in ("n","an","ian"):
                    if span.casefold().endswith(suffix):
                        entity=graph.resolve_geography(span[:-len(suffix)])
                        if entity:break
            if entity and entity.get("Entity_type") in {"COUNTRY_OR_AREA","MARITIME_PASSAGE","ECONOMIC_GROUP"}:
                found[entity["Geo_ID"]]={"geo_id":entity["Geo_ID"],"name":entity.get("Name_EN"),"evidence":span}
                break
    return list(found.values())


class EvidenceVerifier:
    """Independent rule-based rejection/confirmation of a retrieved candidate."""
    model="bilingual-concept-and-status-v1"

    def __init__(self,min_similarity=0.76):
        self.min_similarity=min_similarity

    def assess(self,text,candidate,status):
        label=candidate["label"]
        query_actions,query_topics=features(text);node_actions,node_topics=features(label,True)
        shared_actions=query_actions & node_actions
        shared_topics=query_topics & node_topics
        notes=[]
        if candidate.get("cosine_similarity") is None or candidate["cosine_similarity"] < self.min_similarity:
            notes.append("LOW_SEMANTIC_SIMILARITY")
        if not shared_actions:notes.append("ACTION_NOT_SUPPORTED")
        if not shared_topics:notes.append("SUBJECT_NOT_SUPPORTED")
        # Broad generic labels and inverse directions need explicit evidence
        if opposing(query_actions,node_actions):notes.append("OPPOSITE_ACTION")
        if "end" in node_actions and "end" not in query_actions:notes.append("END_NOT_REPORTED")
        if "refusal" in node_actions and "refusal" not in query_actions:notes.append("REFUSAL_NOT_REPORTED")
        if "repeal" in node_actions and "repeal" not in query_actions:notes.append("REPEAL_NOT_REPORTED")
        if "restore" in node_actions and "restore" not in query_actions:notes.append("RESTORATION_NOT_REPORTED")
        if "cancel" in node_actions and status!="CANCELLED":notes.append("CANCELLATION_NOT_REPORTED")
        if status=="CANCELLED" and "cancel" not in node_actions:notes.append("DEAL_OR_EVENT_CANCELLED")
        if "surprise" in node_actions and "surprise" not in query_actions:
            notes.append("SURPRISE_NOT_EXPLICIT")
        if re.search(r"эмбарго|embargo",label,re.I) and not re.search(r"\bembargo\b|\bбан на весь экспорт\b|\bполное эмбарго\b",text,re.I):
            notes.append("FULL_EMBARGO_NOT_ESTABLISHED")
        qs,ns=concepts(text,SCOPES),concepts(label,SCOPES)
        if ns and not (qs&ns):notes.append("INSTITUTION_NOT_ESTABLISHED")
        if status in {"DENIED","DISCUSSED","POTENTIAL_CONSEQUENCE","UNKNOWN"}:notes.append("NONASSERTED_OR_UNCLEAR_EVENT")
        # Generic energy/export are weak evidence. Require more than shared
        # broad domain for the candidate if it has a specific commodity/topic.
        generic=GENERIC_TOPICS
        if node_topics-generic and not (shared_topics-generic):
            notes.append("SPECIFIC_SUBJECT_NOT_ESTABLISHED")
        specificity=len(shared_actions)+len(shared_topics-generic)
        return {"event_id":candidate["event_id"],"verifier":self.model,
                "decision":"SUPPORTED" if not notes else "REVIEW_REQUIRED",
                "reasons":notes,"matched_actions":sorted(shared_actions),
                "matched_subjects":sorted(shared_topics),"specificity":specificity,
                "evidence":[{"text":text,"kind":"SOURCE_FRAGMENT"}],
                "cosine_similarity":candidate["cosine_similarity"]}


class NewsRecognizer:
    def __init__(self,graph,index,verifier=None):
        self.graph=graph;self.index=index;self.verifier=verifier or EvidenceVerifier()

    def retrieve(self,text,top_k=10):
        if not 1<=top_k<=100:raise ValueError("top_k 1..100")
        return self.index.retrieve(text,top_k)

    def recognize(self,text,source=None,top_k=10):
        if not text.strip():return {"recognition_status":"NO_MATCH","events":[],"candidates":[],"checks":[],"limitations":["EMPTY_TEXT"]}
        source=source or {}
        candidates=self.retrieve(text,top_k)
        statuses=[];checks=[];events=[]
        for segment in (segments(text) if len(text)>300 or "\n" in text or ";" in text else [text]):
            status,cue=status_of(segment);statuses.append(status)
            search=self.retrieve(segment,max(top_k,30))
            # Independent verification is evaluated on actual source fragments,
            # never benchmark's annotation or expected Event_ID.
            mentions=geo_mentions(self.graph,segment)
            assessments=[]
            for cand in search:
                check=self.verifier.assess(segment,cand,status)
                if mentions:
                    # Multiple named countries are ambiguous; direct match is reference only.
                    statuses_geo=[self.graph.geography(cand["event_id"],m["geo_id"])["context_status"] for m in mentions]
                    if statuses_geo and all(s=="REFERENCE_MISMATCH" for s in statuses_geo):
                        check["reasons"].append("REFERENCE_SCOPE_MISMATCH")
                        check["decision"]="REVIEW_REQUIRED"
                assessments.append((cand,check))
            checks.extend(c for _,c in assessments)
            supported=[(c,v) for c,v in assessments if v["decision"]=="SUPPORTED"]
            # Rank using both semantic similarity and explicit evidence. If
            # competing candidates are very close, abstain rather than force one.
            supported.sort(key=lambda cv:(-(cv[0]["score"]+0.006*cv[1]["specificity"]),cv[0]["event_id"]))
            if not supported:
                continue
            best,proof=supported[0]
            if len(supported)>1:
                second,second_proof=supported[1]
                delta=(best["score"]+0.006*proof["specificity"])-(second["score"]+0.006*second_proof["specificity"])
                if delta<0.008:
                    proof["decision"]="REVIEW_REQUIRED";proof["reasons"].append("AMBIGUOUS_CLOSE_CANDIDATES")
                    continue
            exact_geo=mentions[0] if len(mentions)==1 else None
            event={"event_id":best["event_id"],"graph_version":"4.4.1",
                   "event_status":status,"recognition_status":"MATCHED","actor":None,
                   "affected_region":exact_geo["name"] if exact_geo else None,
                   "affected_geo_id":exact_geo["geo_id"] if exact_geo else None,
                   "geo_mentions":mentions,"event_date":source.get("event_date"),
                   "available_at":source.get("available_at"),"published_date":source.get("published_date"),
                   "scope":best["scope"],"magnitude":None,
                   "evidence":proof["evidence"],"source":source,
                   "proof":proof,"alternatives":[c for c,_ in assessments if c["event_id"]!=best["event_id"]],
                   "limitations":["REPORTED_NOT_INDEPENDENTLY_VERIFIED","GRAPH_SCOPE_NOT_ACTUAL_EXPOSURE",
                                  "NO_INFERRED_MAGNITUDE_OR_EVENT_DATE","SIMILARITY_NOT_PROBABILITY"]}
            if not any(x["event_id"]==event["event_id"] for x in events):
                events.append(event)
        # Expose candidate checks even when no match, including broader top 30.
        return {"recognition_status":"MATCHED" if events else ("REVIEW_REQUIRED" if any(c["cosine_similarity"] is not None and c["cosine_similarity"]>=self.verifier.min_similarity for c in candidates) else "NO_MATCH"),
                "event_status":statuses[0] if len(set(statuses))==1 else "MULTIPLE_OR_AMBIGUOUS",
                "events":events,"candidates":candidates,"checks":checks,"limitations":["NO_AUTOMATIC_EXECUTION"]}

    def explore(self,text,source=None,top_k=10,depth=3):
        result=self.recognize(text,source,top_k)
        result["research"]=[]
        for e in result["events"]:
            # CANCELLED is allowed only after the verifier has matched the
            # cancellation-specific graph event; no inference of the original event.
            if e["event_status"] in {"OCCURRED","ANNOUNCED","PLANNED","CANCELLED"}:
                result["research"].append({"event_id":e["event_id"],"event_status":e["event_status"],
                    "interpretation":"CONDITIONAL_SCENARIO" if e["event_status"]!="OCCURRED" else "REPORTED_EVENT_HYPOTHESES",
                    "exploration":self.graph.explore(e["event_id"],max_depth=depth,geography=e["affected_geo_id"])})
        return result


def group_episodes(records):
    """Conservative suggested groups, not a persistent event identity system."""
    groups=[]
    for record in records:
        for event in record.get("events",[]):
            published=event.get("published_date")
            try:day=date.fromisoformat(published)
            except (TypeError,ValueError):day=None
            geo=event.get("affected_geo_id")
            signature=set(tokens(" ".join(e["text"] for e in event["evidence"])))
            chosen=None
            if day and geo:
                for group in groups:
                    if group["event_id"]!=event["event_id"] or group["geo_id"]!=geo or group["anchor_date"] is None:continue
                    other=group["signature"]
                    overlap=len(signature & other)/max(1,min(len(signature),len(other)))
                    if abs((day-group["anchor_date"]).days)<=2 and len(signature&other)>=3 and overlap>=0.5:
                        chosen=group;break
            if chosen is None:
                chosen={"event_id":event["event_id"],"geo_id":geo,"anchor_date":day,
                        "signature":signature,"sources":[],"status":"POSSIBLE_SAME_EPISODE_REVIEW"}
                groups.append(chosen)
            chosen["sources"].append({"record_id":record.get("record_id"),"source":event["source"],"evidence":event["evidence"]})
    return [{**{k:v for k,v in g.items() if k not in ("signature","anchor_date")},
             "anchor_date":g["anchor_date"].isoformat() if g["anchor_date"] else None} for g in groups]
