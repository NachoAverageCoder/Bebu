import json
from pathlib import Path
import subprocess
import ctranslate2
from tokenizers import Tokenizer

mapping=json.loads(Path("nllb/languages.json").read_text())
sources=mapping["sources"]
targets=mapping["targets"]
engine=None
tokenizer=None
device=None

def prepare():
    global engine,tokenizer,device
    if engine is not None:
        return
    tokenizer=Tokenizer.from_file("nllb/tokenizer.json")
    try:
        free=int(subprocess.check_output(["nvidia-smi","--query-gpu=memory.free",
            "--format=csv,noheader,nounits"],text=True,timeout=3).splitlines()[0])
        if free>1450:
            engine=ctranslate2.Translator("nllb",device="cuda",compute_type="int8_float16")
            device="GPU"
            return
    except (RuntimeError,ValueError,OSError,subprocess.SubprocessError):
        pass
    cpu()

def cpu():
    global engine,device
    engine=ctranslate2.Translator("nllb",device="cpu",compute_type="int8",intra_threads=4)
    device="CPU"

def release():
    global engine,device,tokenizer
    engine=device=tokenizer=None

def convert(text,source,target,final=True):
    if not text or source==target:
        return text
    prepare()
    tokens=[source]+tokenizer.encode(text,add_special_tokens=False).tokens+["</s>"]
    def run():
        return engine.translate_batch([tokens],target_prefix=[[target]],
            beam_size=3 if final else 1,max_decoding_length=140)[0].hypotheses[0][1:]
    try:
        result=run()
    except RuntimeError:
        if device!="GPU":
            raise
        cpu()
        result=run()
    return tokenizer.decode([tokenizer.token_to_id(t) for t in result]).strip()
