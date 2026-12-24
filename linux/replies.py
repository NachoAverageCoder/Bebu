import json, os, threading, subprocess as sp
from pathlib import Path
import translation as mt

root=Path.home()/".local/share/mimvox"
python=root/"runtime/voxcpm/.venv/bin/python"
prefs=Path("reply.json")
hold=threading.Event()
ready=threading.Event()
cancel=threading.Event()
worker=player=None
codes="tl ar my zh da nl en fi fr de el he hi id it ja km ko lo ms no pl pt ru es sw th tr vi"
from language_controls import languages
targets={mt.sources[k]:languages[k] for k in codes.split()}

def profiles():
    result={}
    for path in (root/"voices").glob("*/voice.json"):
        try:
            item=json.loads(path.read_text())
            ref=(path.parent/item["reference"]).resolve()
            if ref.parent==path.parent.resolve() and ref.is_file() and ref.suffix==".wav":
                result[item["id"]]=(item["name"],str(ref))
        except (ValueError,KeyError,TypeError,OSError):
            continue
    return result

# Keep a separate CPU translator so it can work while Whisper leaves the GPU.
from functools import lru_cache
@lru_cache(maxsize=1)
def reply_model():
    return (mt.Tokenizer.from_file("nllb/tokenizer.json"),
            mt.ctranslate2.Translator("nllb",device="cpu",compute_type="int8",intra_threads=4))

def translate_reply(text,lang):
    if lang=="eng_Latn": return text
    tokenizer,engine=reply_model()
    tokens=["eng_Latn"]+tokenizer.encode(text,add_special_tokens=False).tokens+["</s>"]
    result=engine.translate_batch([tokens],target_prefix=[[lang]],beam_size=3,
                                  max_decoding_length=180)[0].hypotheses[0][1:]
    return tokenizer.decode([tokenizer.token_to_id(t) for t in result]).strip()

def warm():
    global worker
    if not worker or worker.poll() is not None:
        env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
        env.pop("LD_LIBRARY_PATH",None)
        worker=sp.Popen([str(python),"-u","voice_worker.py"],env=env,stdin=sp.PIPE,stdout=sp.PIPE)
    return worker

def stream(text,voice,steps=5):
    proc=warm()
    proc.stdin.write((json.dumps(dict(text=text,voice=voice,steps=steps))+"\n").encode())
    proc.stdin.flush()
    while True:
        header=proc.stdout.readline().split()
        if header==[b"DONE"]:
            return
        if header==[b"OOM"]:
            raise RuntimeError("GPU memory full. Close other GPU apps and retry.")
        if len(header)!=2:
            raise RuntimeError("Mimvox voice generation failed. Check the selected profile.")
        rate,size=map(int,header)
        pcm=proc.stdout.read(size)
        if len(pcm)!=size:
            raise RuntimeError("Incomplete audio from Mimvox.")
        yield rate,pcm

def render(text,voice):
    chunks=list(stream(text,voice))
    return chunks[0][0],b"".join(chunk for _,chunk in chunks)

def shutdown():
    cancel.set()
    for proc in (worker,player):
        if proc and proc.poll() is None:
            proc.terminate()

def install(Gtk,GLib,box,reset_audio):
    voices=profiles()
    saved=json.loads(prefs.read_text()) if prefs.exists() else {}
    panel=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=9)
    panel.set_name("reply")
    box.pack_start(panel,False,False,0)
    row=Gtk.Box(spacing=10)
    panel.add(row)
    title=Gtk.Label(label="Your reply")
    title.set_name("replytitle")
    row.add(title)
    speed=Gtk.ComboBoxText()
    speed.append("5","Fast")
    speed.append("10","Quality")
    speed.set_active_id(saved.get("steps","5"))
    speed.set_tooltip_text("Fast streams speech. Quality uses more processing and buffers the full reply.")
    row.add(speed)
    row.pack_start(Gtk.Label(label="English  →",xalign=1),True,True,0)
    target=Gtk.ComboBoxText()
    for key,name in targets.items():
        target.append(key,name)
    target.set_active_id(saved.get("target","tgl_Latn"))
    if target.get_active()<0: target.set_active(0)
    row.add(target)
    row.add(Gtk.Label(label="Voice"))
    voice=Gtk.ComboBoxText()
    voice.append("","Choose a Mimvox profile")
    for key,(name,_) in voices.items():
        voice.append(key,name)
    voice.set_active_id(saved.get("voice",""))
    if voice.get_active()<0: voice.set_active(0)
    row.add(voice)
    line=Gtk.Box(spacing=10)
    panel.add(line)
    entry=Gtk.Entry()
    entry.set_placeholder_text("Type your reply in English…")
    entry.set_max_length(350)
    line.pack_start(entry,True,True,0)
    generate=Gtk.Button(label="Generate & Play")
    generate.set_name("resume")
    line.add(generate)
    result=Gtk.Label(xalign=0)
    result.set_line_wrap(True)
    result.set_max_width_chars(85)
    result.set_selectable(True)
    result.set_name("replytext")
    panel.add(result)
    result.set_text("Select your own voice and press Enter to play a translated reply." if voices else "No Mimvox profiles found.")
    busy=False
    def update(*_):
        generate.set_sensitive(busy or bool(voice.get_active_id() and entry.get_text().strip()))
    def finish(message):
        nonlocal busy
        busy=False
        for control in (voice,target,entry,speed): control.set_sensitive(True)
        result.set_text(message)
        generate.set_label("Generate & Play")
        entry.grab_focus()
        entry.select_region(0,-1)
        update()
    def run(text,key,lang,steps):
        global player
        message="Stopped"
        success=False
        try:
            text=translate_reply(text,lang)
            if not text: raise RuntimeError("Translation was empty. Try another phrase.")
            if not ready.wait(25):
                raise RuntimeError("Caption engine busy. Try again after it loads.")
            if cancel.is_set(): return
            GLib.idle_add(result.set_text,"Preparing voice…   "+text)
            player=None
            pending=bytearray()
            for rate,pcm in stream(text,voices[key][1],steps):
                if cancel.is_set(): return
                pending.extend(pcm)
                if player is None and (steps==10 or len(pending)<rate*.9):
                    continue
                if player is None:
                    GLib.idle_add(result.set_text,"Playing   •   "+text)
                    player=sp.Popen(["paplay","--raw","--format=s16le","--channels=1",
                                     "--latency-msec=150",f"--rate={rate}"],stdin=sp.PIPE)
                player.stdin.write(pending)
                player.stdin.flush()
                pending.clear()
            if cancel.is_set(): return
            if player is None:
                GLib.idle_add(result.set_text,"Playing   •   "+text)
                player=sp.Popen(["paplay","--raw","--format=s16le","--channels=1",f"--rate={rate}"],stdin=sp.PIPE)
            player.communicate(bytes(pending))
            if player.returncode: raise RuntimeError("Playback failed. Check your audio output.")
            message=text
            success=True
        except Exception as exc:
            message=str(exc)
        finally:
            if not success:
                for proc in (worker,player):
                    if proc and proc.poll() is None: proc.terminate()
            hold.clear()
            GLib.idle_add(finish,"Stopped" if cancel.is_set() else message)
    def start(*_):
        nonlocal busy
        if busy:
            result.set_text("Stopping…")
            shutdown()
            return
        key=voice.get_active_id()
        text=entry.get_text().strip()
        if not key or not text: return
        lang=target.get_active_id()
        steps=speed.get_active_id() or "5"
        prefs.write_text(json.dumps(dict(voice=key,target=lang,steps=steps)))
        cancel.clear()
        ready.clear()
        hold.set()
        reset_audio.set()
        busy=True
        for control in (voice,target,entry,speed): control.set_sensitive(False)
        generate.set_label("Stop")
        result.set_text("Preparing reply…   •   Captions on hold")
        threading.Thread(target=run,args=(text,key,lang,int(steps)),daemon=True).start()
    def prepare_typing(*_):
        if not busy and entry.get_text().strip() and voice.get_active_id():
            warm()
    entry.connect("changed",prepare_typing)
    entry.connect("changed",update)
    voice.connect("changed",update)
    entry.connect("activate",start)
    generate.connect("clicked",start)
    update()
    return voice,target,entry,generate,result
