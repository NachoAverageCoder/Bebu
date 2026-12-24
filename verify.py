"""Run from a staged install with the pinned model in the local HF cache."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import bebu
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from huggingface_hub import snapshot_download
model=WhisperModel(snapshot_download("Systran/faster-whisper-small",revision=bebu.REV,local_files_only=True),
                   device="cpu",compute_type="int8",cpu_threads=6)
audio=decode_audio(sys.argv[2])
from faster_whisper.vad import get_speech_timestamps
audio=audio[get_speech_timestamps(audio)[0]["start"]:]
for task in ("translate","transcribe"):
    text,code=bebu.decode(model,audio,"tl",task,False)
    print(task,code,len(text))
    assert text and code=="tl"
import numpy as np
import threading
clip=np.pad(decode_audio(sys.argv[2]),(0,16000))
bebu.options=("tl","translate",False)
bebu.playback.blocks=lambda: (clip[i:i+3200] for i in range(0,len(clip),3200))
thread=threading.Thread(target=bebu.run)
thread.start()
try:
    while True:
        kind,payload=bebu.events.get(timeout=15)
        if kind=="error": raise RuntimeError(payload)
        if kind=="caption":
            print("Streamed caption length",len(payload[1]))
            break
finally:
    bebu.stop.set()
    thread.join()
