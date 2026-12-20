"""Full-graph lexical and multilingual E5 retrieval. No training or network at query time."""
import collections
import hashlib
import math
import re
import time
from pathlib import Path
import urllib.request

MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
FILES = {
    "model.safetensors": ("model.safetensors", "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477"),
    "config.json": ("config.json", "69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959"),
    "tokenizer.json": ("tokenizer.json", "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
}
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE = ROOT / "build" / "semantic-news"
REPRESENTATION = "title-metric-scope-category-kind-direction-mechanism-v1"
MAX_LENGTH = 96
FIELDS = ("Событие / триггер", "Metric_or_Event", "Scope_Label_Raw", "Категория",
          "Node_Kind", "Direction", "Механизм / интерпретация")
TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def document(node):
    # No benchmark examples or synthetic aliases are appended to node descriptions.
    return " | ".join(str(node.get(k) or "") for k in FIELDS)


def tokens(text):
    return TOKEN.findall(text.casefold().replace("ё", "е"))


def node_records(graph):
    return graph.search(limit=100000)


def candidate(node, rank, score, method, raw=None):
    return {"event_id": node["Event_ID"], "label": node["Событие / триггер"],
            "rank": rank, "score": float(score), "cosine_similarity": None if raw is None else float(raw),
            "retrieval_model": method, "node_kind": node.get("Node_Kind"),
            "category": node.get("Категория"), "metric": node.get("Metric_or_Event"),
            "scope": node.get("Scope_Label_Raw"), "direction": node.get("Direction")}


class LexicalIndex:
    """BM25 full text; deliberately not an English-to-Russian translator."""
    model = "bm25-unicode-v1"

    def __init__(self, nodes):
        self.nodes = nodes
        self.postings = collections.defaultdict(list)
        self.lengths = []
        for i, n in enumerate(nodes):
            ts = tokens(document(n))
            self.lengths.append(len(ts))
            for t, f in collections.Counter(ts).items():
                self.postings[t].append((i, f))
        self.avg = sum(self.lengths) / max(1, len(nodes))

    def retrieve(self, text, top_k=10):
        scores = collections.defaultdict(float)
        for t in sorted(set(tokens(text))):
            posting = self.postings.get(t, ())
            idf = math.log(1 + (len(self.nodes)-len(posting)+0.5)/(len(posting)+0.5))
            for i, f in posting:
                scores[i] += idf*f*2.2/(f+1.2*(0.25+0.75*self.lengths[i]/max(self.avg,1)))
        order = sorted(scores, key=lambda i: (-scores[i],self.nodes[i]["Event_ID"]))[:top_k]
        return [candidate(self.nodes[i], k, scores[i], self.model) for k,i in enumerate(order,1)]


def download_model(cache):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    for name,(remote,checksum) in FILES.items():
        dest=cache/name
        if dest.exists() and digest(dest)==checksum:
            continue
        temp=dest.with_suffix(dest.suffix+".part")
        url=f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{remote}"
        with urllib.request.urlopen(url,timeout=120) as response, temp.open("wb") as out:
            import shutil
            shutil.copyfileobj(response,out)
        if digest(temp)!=checksum:
            temp.unlink()
            raise ValueError(f"Hash mismatch: {name}")
        temp.replace(dest)


class E5Encoder:
    """Replaceable encode(texts, query) contract; normalized 384-dimensional vectors."""
    model = MODEL + "@" + REVISION + "/torch-cpu-dynamic-int8"
    dimension = 384

    def __init__(self, cache, threads=6):
        import os
        # Offline, no remote model code, no telemetry.
        os.environ["HF_HUB_OFFLINE"]="1"
        os.environ["TRANSFORMERS_OFFLINE"]="1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
        os.environ["DO_NOT_TRACK"]="1"
        import torch
        from transformers import AutoModel
        from tokenizers import Tokenizer
        self.torch=torch
        torch.set_num_threads(threads)
        cache = Path(cache)
        for name,(_,checksum) in FILES.items():
            if not (cache/name).exists() or digest(cache/name)!=checksum:
                raise ValueError(f"Missing/incompatible {name}; run prepare-model first")
        self.tokenizer = Tokenizer.from_file(str(cache/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=MAX_LENGTH)
        self.tokenizer.enable_padding(pad_id=1,pad_token="<pad>")
        self.session=AutoModel.from_pretrained(str(cache),local_files_only=True,
                                             trust_remote_code=False,use_safetensors=True).eval()
        # Quantize only linear operators, preserving pretrained weights/architecture.
        self.session=torch.ao.quantization.quantize_dynamic(
            self.session,{torch.nn.Linear},dtype=torch.qint8)

    def encode(self, texts, query=False):
        torch=self.torch
        batch=self.tokenizer.encode_batch([("query: " if query else "passage: ")+t for t in texts])
        data={k:torch.tensor([getattr(e,v) for e in batch],dtype=torch.long)
              for k,v in (("input_ids","ids"),("attention_mask","attention_mask"),("token_type_ids","type_ids"))}
        with torch.inference_mode():
            hidden=self.session(**data).last_hidden_state
            mask=data["attention_mask"].unsqueeze(-1)
            pooled=(hidden*mask).sum(dim=1)/mask.sum(dim=1).clamp(min=1)
            return torch.nn.functional.normalize(pooled,dim=1).numpy()


class SemanticIndex:
    def __init__(self, graph, nodes, encoder, cache, *, build=False, batch_size=64):
        import numpy as np
        self.np=np
        self.nodes, self.encoder=nodes,encoder
        self.model=encoder.model
        self.ids=[n["Event_ID"] for n in nodes]
        self.meta={"graph_version":"4.4.1","graph_sha256":graph.sha256,
                   "model":encoder.model,"representation":REPRESENTATION,"max_length":MAX_LENGTH}
        import json
        self.signature=json.dumps(self.meta,sort_keys=True)
        path=Path(cache)/"index.npz"
        if build:
            chunks=[]
            started=time.perf_counter()
            for i in range(0,len(nodes),batch_size):
                chunks.append(encoder.encode([document(n) for n in nodes[i:i+batch_size]]))
                if i%(batch_size*20)==0:
                    print(f"index {i}/{len(nodes)} ({time.perf_counter()-started:.1f}s)",flush=True)
            self.matrix=np.concatenate(chunks)
            np.savez(path, matrix=self.matrix, ids=np.asarray(self.ids), signature=self.signature)
        else:
            if not path.exists():
                raise ValueError("Semantic index missing; run build-index")
            with np.load(path,allow_pickle=False) as d:
                if d["signature"].item()!=self.signature or list(d["ids"])!=self.ids:
                    raise ValueError("Index provenance or Event_ID mismatch")
                self.matrix=d["matrix"]
        if self.matrix.shape != (len(nodes),encoder.dimension) or not np.isfinite(self.matrix).all():
            raise ValueError("Invalid index shape or values")
        self.by_id={n["Event_ID"]:i for i,n in enumerate(nodes)}

    def retrieve(self,text,top_k=10):
        if not text.strip():
            return []
        np=self.np
        raw=self.matrix@self.encoder.encode([text],query=True)[0]
        # All nodes searched; modest prior for reportable events instead of
        # downstream metrics/states. Score retains raw cosine separately.
        prior=np.asarray([0.025 if n.get("Node_Kind") in ("PRIMARY_EVENT","RARE_SCENARIO") else 0
                          for n in self.nodes],dtype=np.float32)
        scores=raw+prior
        order=np.argsort(-scores,kind="stable")[:top_k]
        return [candidate(self.nodes[i], k, scores[i], self.model,raw[i]) for k,i in enumerate(order,1)]
