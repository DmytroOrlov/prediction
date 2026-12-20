"""Small, conservative assertion/role layer. Phase B historical implementation is untouched."""
import re
from .news_recognizer import status_of, features, geo_mentions, SCOPES, concepts

# Scope is limited to the main proposition; a contrast/subordinate clause is not
# an automatic negation of the lead assertion.
BOUNDARY = re.compile(r"[;.!?]\s+|,?\s+(?:but|however|although|while|whereas|но|однако)\s+", re.I)
NEGATED = re.compile(r"\b(?:will|would|does|do|did|has|have|had|is|are|was|were|can)\s+not\s+(?:\w+\s+){0,4}(?:impos\w*|announc\w*|approv\w*|rais\w*|cut\w*|ban\w*|restrict\w*|acquir\w*|increas\w*|reduc\w*|plan\w*)\b|\b(?:reject\w*|den(?:y|ies|ied))\s+(?:\w+\s+){0,6}(?:proposal|plan|impos\w*|announc\w*|approv\w*|rais\w*|cut\w*|increase|sanction\w*)\b|\b(?:won't|doesn't|didn't|hasn't)\s+(?:\w+\s+){0,4}(?:impos\w*|announc\w*|approv\w*|rais\w*|cut\w*|restrict\w*|ban\w*)\b|\bне\s+(?:введ\w*|повыс\w*|сниз\w*|планиру\w*|одобр\w*)",re.I)
RATE_DONE = re.compile(r"\b(?:raises?|raised|hikes?|hiked|lifts?|lifted|increases?|increased|cuts?|cut|lowers?|lowered)\b.{0,45}\b(?:interest rates?|policy rates?|key rates?|benchmark rates?|rates?)\b|\b(?:surprises? (?:markets )?with|unexpected)\s+(?:\w+\s+){0,4}(?:hike|cut)\b|\b(?:rate hike|rate cut)\b.{0,50}\b(?:dashed|surprised)\b",re.I)
SURPRISE = re.compile(r"\b(?:unexpected\w*|surpris\w*|higher than expected|lower than expected|more than expected|less than expected|larger-than-expected|dashed (?:dominant )?market expectations|above expectations|below expectations)\b|неожидан|выше ожид|ниже ожид",re.I)

def assertion(text):
    lead=BOUNDARY.split(text.strip(),maxsplit=1)[0]
    neg=NEGATED.search(lead)
    if neg:
        return "DENIED",neg.group()
    state,cue=status_of(lead)
    rate=RATE_DONE.search(lead)
    if rate and state not in {"DENIED","DISCUSSED","PLANNED","POTENTIAL_CONSEQUENCE"}:
        # A rate change can be the assertion even with later announced bond plans.
        return "OCCURRED",rate.group()
    return state,cue

def surprise_evidence(text):
    # Explicit surprise about this assertion, not a generic emergency.
    return SURPRISE.search(text)

def roles(graph,text):
    mentions=[]
    for m in geo_mentions(graph,text):
        original=m["evidence"]
        loc=text.casefold().find(original.casefold())
        before=text[max(0,loc-65):loc]
        after=text[loc+len(original):loc+len(original)+65]
        role="UNKNOWN"
        if re.search(r"\b(?:against|targeting|sanctions on|embargo on)\s*$",before,re.I):
            role="OBJECT"
        elif re.search(r"\b(?:in|at|from|into|entering|leaving|out of)\s*$",before,re.I):
            role="LOCATION"
        elif re.search(r"\b(?:announces?|orders?|imposes?|bans?|raises?|cuts?|denies?)\b",after,re.I) and not re.search(r"\b(?:in|of|from)\s*$",before,re.I):
            role="INITIATOR"
        elif re.search(r"^\s+(?:oil|gas|crude|exports?|tankers?|mines?|ports?)\b",after,re.I):
            role="OBJECT" if re.search(r"\b(?:sanction\w*|blockade|embargo|ban)\b",before,re.I) else "UNKNOWN"
        mentions.append({**m,"role":role,"role_status":"TEXT_CUE" if role!="UNKNOWN" else "UNKNOWN"})
    return mentions

def affected_context(mentions):
    # Reference context is never proof of economic exposure. Only an explicit
    # target or location can constrain exploration; initiator alone cannot.
    eligible=[m for m in mentions if m["role"] in {"OBJECT","LOCATION"}]
    return eligible[0] if len(eligible)==1 else None
