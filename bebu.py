"""Bebu desktop captions preview."""
import json, os, queue, threading, time
import sys
if sys.stderr is None: sys.stderr=open(os.devnull,"w")
if sys.stdout is None: sys.stdout=open(os.devnull,"w")
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from caption_core import decode
import playback

ROOT=Path(__file__).resolve().parent
REV="536b0662742c02347bc0e980a01041f333bce120"
LANG={"Auto-detect":"auto",**{v:k for k,v in json.loads((ROOT/"languages.json").read_text()).items()}}
events=queue.Queue()
stop=threading.Event()
frames=queue.Queue(maxsize=30)
options=None

def capture():
    try:
        for chunk in playback.blocks():
            if stop.is_set(): break
            if options[2]: continue
            if frames.full():
                try: frames.get_nowait()
                except queue.Empty: pass
            frames.put((options,chunk))
    except Exception as exc:
        events.put(("error",str(exc)))

def run():
    reader=None
    try:
        import numpy as np
        from faster_whisper import WhisperModel
        from faster_whisper.vad import get_speech_timestamps
        from huggingface_hub import snapshot_download
        kwargs=dict(repo_id="Systran/faster-whisper-small",revision=REV,
                    allow_patterns=["config.json","model.bin","tokenizer.json","vocabulary.txt"])
        try:
            path=snapshot_download(**kwargs,local_files_only=True)
            if not all((Path(path)/n).exists() for n in kwargs["allow_patterns"]):
                raise FileNotFoundError()
        except (OSError,ValueError):
            events.put(("status","Downloading speech model (about 465 MB)…"))
            path=snapshot_download(**kwargs)
        model=WhisperModel(path,device="cpu",compute_type="int8",cpu_threads=min(6,os.cpu_count() or 2))
        events.put(("status","Listening to computer audio"))
        if stop.is_set(): return
        reader=threading.Thread(target=capture,daemon=True)
        reader.start()
        last=None
        buf=np.empty(0,np.float32)
        while not stop.is_set():
            try: opt,x=frames.get(timeout=.3)
            except queue.Empty: continue
            if opt is not options: continue
            if opt is not last:
                buf=np.empty(0,np.float32)
                last=opt
            buf=np.concatenate((buf,x))
            if len(buf)<16000: continue
            spans=get_speech_timestamps(buf,min_speech_duration_ms=200,min_silence_duration_ms=380,speech_pad_ms=80)
            if not spans:
                buf=buf[-6400:]
                continue
            end=spans[0]["end"]
            if len(buf)-end<3500 and len(buf)<64000: continue
            text,_=decode(model,buf[spans[0]["start"]:end],opt[0],opt[1],False)
            if text and options is opt: events.put(("caption",(opt,text)))
            buf=buf[max(0,end-1000):]
    except Exception as exc:
        events.put(("error",str(exc)))

    finally:
        if reader is not None: reader.join(2)

def main():
    global options
    w=tk.Tk()
    w.title("Bebu")
    w.attributes("-topmost",True)
    w.configure(bg="#111722")
    bar=tk.Frame(w,bg="#192335",padx=15,pady=12)
    bar.pack(fill="x")
    tk.Label(bar,text="Bebu",font=("Arial",16,"bold"),bg="#192335",fg="#80edd2").pack(side="left",padx=10)
    source=ttk.Combobox(bar,values=list(LANG),state="readonly",width=19)
    source.set("Tagalog")
    mode=ttk.Combobox(bar,values=["English translation","Original language"],state="readonly",width=21)
    mode.current(0)
    caption=tk.Label(w,text="",bg="#111722",fg="white",font=("Arial",19,"bold"),wraplength=730,padx=18,pady=25)
    caption.pack(fill="both",expand=True)
    status=tk.Label(w,text="Loading speech model…",bg="#111722",fg="#87e6d3",wraplength=730,pady=9)
    status.pack(fill="x")
    def change(event=None):
        global options
        options=(LANG[source.get()],"translate" if mode.current()==0 else "transcribe",pause["text"]=="Resume")
        caption.config(text="")
    for field in (source,mode):
        field.pack(side="left",padx=6)
        field.bind("<<ComboboxSelected>>",change)
    def toggle():
        pause.config(text="Pause" if options[2] else "Resume")
        change()
    pause=ttk.Button(bar,text="Pause",command=toggle)
    pause.pack(side="right",padx=8)
    change()
    w.geometry("800x225")
    expiry=0
    message="Loading speech model…"
    def poll():
        nonlocal expiry,message
        while not events.empty():
            kind,value=events.get()
            if kind=="caption":
                if value[0] is options:
                    caption.config(text=value[1])
                    expiry=time.monotonic()+8
            else:
                message=value
                if kind=="error":
                    message="Restart Bebu after checking audio and setup. "+value[:170]
        if time.monotonic()>expiry: caption.config(text="")
        status.config(text="Paused" if options[2] else message)
        w.after(90,poll)
    engine=threading.Thread(target=run,daemon=True)
    engine.start()
    poll()
    w.mainloop()
    stop.set()
    engine.join(15)

if __name__=="__main__":
    main()
