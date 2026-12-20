"""Pinned local cross-encoders. Explicit download; no network during scoring."""
import json
from pathlib import Path
import urllib.request
from .news_index import digest

MODELS = {
    "nli_strong":{"repo":"MoritzLaurer/mDeBERTa-v3-base-mnli-xnli","revision":"8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c","license":"MIT","files":{"config.json":"4e4430c95100d613df80fa01276f231931e1b535557cf62fbb3cc50323e50cca","model.safetensors":"65af59b1ff4450b09ecbf13ca35c840dbf038b26ff8e10e5ea89ca724828ed1e","tokenizer.json":"3aca3ce69a0a35aeb144a52c4f1d41c4246b8785f8f398315cc8fb6b24057810"}},
    "rerank": {"repo":"cross-encoder/mmarco-mMiniLMv2-L12-H384-v1","revision":"1427fd652930e4ba29e8149678df786c240d8825","license":"Apache-2.0",
               "files":{"config.json":"cc2cfe51aa3fd759d21d21acf5dfd6994aa67a3c9210636d22e143699d336c77","model.safetensors":"5daeca2481a76b5976a2bdc32f0a78532b6716da4f8cd3ff59460ef8d2f359b4","tokenizer.json":"62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626"}},
    "nli": {"repo":"MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli","revision":"0a71e92a985b6e1ad1828cf67ce9c459639c1dca","license":"MIT",
            "files":{"config.json":"79862295be1538a947e0f56d495ef8d658c3eaebcfb42c7ad96229d195ca745d","model.safetensors":"91b323ccf247ec1e3b5925d566230bae7c52de8147e6062b42e250089a3fc80b","tokenizer.json":"098c131bb4423163db239755e309facaa6850059f850f9f3d88a78344a4b631c"}}
}

def prepare_models(cache,kinds=None):
    import shutil
    for name,spec in {**MODELS,"en-ru":TRANSLATION,"ru-en":TRANSLATION_REVERSE}.items():
        if kinds is not None and name not in kinds:continue
        path=Path(cache)/name;path.mkdir(parents=True,exist_ok=True)
        for file,sha in spec["files"].items():
            target=path/file
            if target.exists() and digest(target)==sha:continue
            temporary=target.with_suffix(".part")
            with urllib.request.urlopen(f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{file}",timeout=120) as src,temporary.open("wb") as dst:
                shutil.copyfileobj(src,dst)
            if digest(temporary)!=sha:raise ValueError("Invalid model checksum")
            temporary.replace(target)

class PairModel:
    def __init__(self,cache,kind,threads=6):
        import os
        for key in ("HF_HUB_OFFLINE","TRANSFORMERS_OFFLINE","HF_HUB_DISABLE_TELEMETRY","DO_NOT_TRACK"): os.environ[key]="1"
        import torch
        from transformers import AutoModelForSequenceClassification
        from tokenizers import Tokenizer
        self.torch=torch;self.kind=kind;self.spec=MODELS[kind];torch.set_num_threads(threads)
        path=Path(cache)/kind
        for file,sha in self.spec["files"].items():
            if not (path/file).exists() or digest(path/file)!=sha:raise ValueError(f"{kind}: invalid {file}; prepare-models")
        self.tokenizer=Tokenizer.from_file(str(path/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=192)
        self.tokenizer.enable_padding(pad_id=0 if kind=="nli_strong" else 1,pad_token="[PAD]" if kind=="nli_strong" else "<pad>")
        model=AutoModelForSequenceClassification.from_pretrained(str(path),local_files_only=True,trust_remote_code=False,use_safetensors=True).eval()
        self.model=torch.ao.quantization.quantize_dynamic(model,{torch.nn.Linear},dtype=torch.qint8)

    def score(self,pairs):
        torch=self.torch;out=[]
        for i in range(0,len(pairs),16):
            enc=self.tokenizer.encode_batch(pairs[i:i+16])
            data={k:torch.tensor([getattr(e,v) for e in enc],dtype=torch.long) for k,v in (("input_ids","ids"),("attention_mask","attention_mask"))}
            with torch.inference_mode():
                logits=self.model(**data).logits
                result=logits[:,0].tolist() if self.kind=="rerank" else torch.softmax(logits,dim=-1).tolist()
            out.extend(result)
        return out

TRANSLATION = {"repo":"Helsinki-NLP/opus-mt-en-ru","revision":"bb09c99d180016eac6819df3dae68edb1690fdee","license":"Apache-2.0",
    "files":{"config.json":"d3c2614fd099bc228fc257f047e46f1c6f94cfa12dee2b1fa6c0d780e6b7de06",
    "generation_config.json":"152452cb7a96bff6c20b54f91fae2a655b72a8a9ce978ca3e9384f87253d5281",
    "pytorch_model.bin":"d15fa58c6bc3efd3629c1b6b86d9aa6d15d2751a4620aa4cdd7eed7b5cbe583b",
    "source.spm":"16bebef1389a0b8ab452772c4e35b9e605e5713f8ac7baa71ca701394eaa086d",
    "target.spm":"745998e51ba5b058e38b7ac7765c25c43ed5c1c39cc92b27163b9b2e323c9d7c",
    "tokenizer_config.json":"eca697b0e7109b94a9f2a1de82173fdbd4ddee97d1fd46a15b3162f191e6eed2",
    "vocab.json":"33e95da3be3fa3b50169c4c46693ba2f29fbf4cb29d99044bd07d72d181fa1e9"}}

class Translator:
    def __init__(self,cache,threads=6,reverse=False):
        import os
        for key in ("HF_HUB_OFFLINE","TRANSFORMERS_OFFLINE","HF_HUB_DISABLE_TELEMETRY","DO_NOT_TRACK"): os.environ[key]="1"
        import torch
        from transformers import MarianTokenizer,MarianMTModel
        self.torch=torch;torch.set_num_threads(threads)
        path=Path(cache)/("ru-en" if reverse else "en-ru")
        for file,sha in (TRANSLATION_REVERSE if reverse else TRANSLATION)["files"].items():
            if not (path/file).exists() or digest(path/file)!=sha:raise ValueError(f"Translation checksum: {file}")
        # PyTorch >=2.6 required: restricted weights-only deserialization of pinned official weights.
        self.tokenizer=MarianTokenizer.from_pretrained(str(path),local_files_only=True)
        self.model=MarianMTModel.from_pretrained(str(path),local_files_only=True,trust_remote_code=False,weights_only=True).eval()
        self.cache={}
    def translate_many(self,texts):
        missing=list(dict.fromkeys(t for t in texts if t not in self.cache))
        for i in range(0,len(missing),32):
            batch=missing[i:i+32]
            with self.torch.inference_mode():
                inputs=self.tokenizer(batch,return_tensors="pt",padding=True,truncation=True,max_length=192)
                output=self.model.generate(**inputs,num_beams=1,max_new_tokens=96)
                self.cache.update(zip(batch,self.tokenizer.batch_decode(output,skip_special_tokens=True)))
        return [self.cache[t] for t in texts]
    def translate(self,text):
        return self.translate_many([text])[0]

TRANSLATION_REVERSE={"repo":"Helsinki-NLP/opus-mt-ru-en","revision":"fbd6dc73284f95536648512cc21d57f19191961a","license":"CC-BY-4.0","files":{
"config.json":"5ea76c78596bce8fe005ef89e00de0924bf83e5f532ce08784ff1fcefb699f5f","generation_config.json":"31cff5e74efc263ff53efac09e3e350cd462d5c8198b1136b455d63a02d8cad5","pytorch_model.bin":"535450eb5613f3cc912f9ca3e54cfef6c14d201b319c24a88faf776a65538b5d","source.spm":"745998e51ba5b058e38b7ac7765c25c43ed5c1c39cc92b27163b9b2e323c9d7c","target.spm":"16bebef1389a0b8ab452772c4e35b9e605e5713f8ac7baa71ca701394eaa086d","tokenizer_config.json":"8d826099b8c67179c83ab4ff94aff7ca7bf24ca14319cb0287b9a0b4c40b2a96","vocab.json":"33e95da3be3fa3b50169c4c46693ba2f29fbf4cb29d99044bd07d72d181fa1e9"}}
