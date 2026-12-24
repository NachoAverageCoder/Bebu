from caption_core import decode
import subprocess as sp
import sys, time, threading, queue, select
from pathlib import Path
import numpy as np
import models, gc
import language_controls as speech
import translation as mt
import replies
preference=speech.read()
generation=0
from faster_whisper import WhisperModel
from faster_whisper.vad import get_speech_timestamps

def translate(model, audio, final=True, pair=None):
    source,task=pair or preference
    extra=task in mt.targets
    via_english=extra and source!="auto" and not mt.sources.get(source)
    job="translate" if via_english or task=="translate" else "transcribe"
    text,detected=decode(model,audio,source,job,final)
    if not extra or not text:
        return text
    code=mt.sources.get(detected)
    if not code:
        if not via_english:
            text=translate(model,audio,final,(detected,"translate"))
        code="eng_Latn"
    return mt.convert(text,code,task,final)

selected=models.initial()
switch=threading.Event()

def load(key):
    name="small" if key=="small" else "./"+key
    model=WhisperModel(name, device="cuda", compute_type="float16", local_files_only=True)
    translate(model, np.zeros(16000, np.float32),pair=("tl","transcribe"))
    return model

def monitor():
    return sp.check_output(["pactl","get-default-sink"],text=True).strip()+".monitor"

def capture(source):
    return sp.Popen(["parec","-d",source,"--format=s16le","--channels=1",
        "--rate=16000","--latency-msec=40"],stdout=sp.PIPE,bufsize=0)

if __name__ == "__main__" and "--test" in sys.argv:
    from faster_whisper.audio import decode_audio
    model=load(models.candidates(selected)[0])
    audio=decode_audio(sys.argv[-1])[:480000]
    spans=get_speech_timestamps(audio)
    print(len(audio),spans[:2])
    for span in spans[:2]:
        for n in (1,2,4):
            start=time.monotonic()
            result=translate(model,audio[span["start"]:span["start"]+16000*n],n==4)
            print(n, len(result), round(time.monotonic()-start,3))
    sys.exit()

events=queue.Queue()
paused=threading.Event()
stop=threading.Event()
reset_audio=threading.Event()

def worker():
    while not stop.is_set():
        switch.clear()
        while replies.hold.is_set() and not stop.wait(.05):
            replies.ready.set()
        preference=selected
        for key in models.candidates(preference):
            if switch.is_set() or stop.is_set():
                break
            events.put(("status","Loading "+models.names[key]+"…"))
            try:
                listen(key)
                break
            except Exception as exc:
                error=str(exc)
                if "out of memory" in error.lower():
                    error="GPU memory full. Choose Small or free GPU memory."
                events.put(("status",error))
            finally:
                mt.release()
                gc.collect()
            if "memory" not in error.lower():
                break
        while not stop.is_set() and not switch.wait(.1):
            if replies.hold.is_set(): replies.ready.set()

def listen(key):
    proc=None
    try:
        model=load(key)
        ready="Listening   •   "+models.names[key]+"   •   RTX 4060"
        events.put(("status",ready))
        while not stop.is_set() and not switch.is_set():
            if replies.hold.is_set():
                events.put(("status","Loading reply…   •   Captions on hold"))
                mt.release()
                model.model.unload_model(to_cpu=True)
                replies.ready.set()
                while replies.hold.is_set() and not stop.wait(.05):
                    pass
                if stop.is_set() or switch.is_set(): break
                model.model.load_model()
                events.put(("status",ready))
                continue
            if paused.wait(0.01):
                time.sleep(.1)
                continue
            reset_audio.clear()
            if paused.is_set() or replies.hold.is_set():
                continue
            epoch,pair=generation,preference
            if pair[1] in mt.targets:
                if mt.engine is None:
                    events.put(("status","Loading offline translator…"))
                mt.prepare()
                events.put(("status",ready+"   •   NLLB "+mt.device))
            else:
                mt.release()
                events.put(("status",ready))
            if reset_audio.is_set() or switch.is_set():
                continue
            source=monitor()
            proc=capture(source)
            buf=np.empty(0,np.float32)
            check=time.monotonic()+2
            while not replies.hold.is_set() and not paused.is_set() and not stop.is_set() and not switch.is_set():
                raw=bytearray()
                while len(raw)<12800 or (len(raw)<64000 and select.select([proc.stdout],[],[],0)[0]):
                    chunk=proc.stdout.read(12800)
                    if not chunk: break
                    raw.extend(chunk)
                if not raw:
                    raise RuntimeError("Playback disconnected. Reopen Bebu.")
                if paused.is_set() or reset_audio.is_set():
                    break
                if time.monotonic()>check:
                    if monitor()!=source:
                        break
                    check=time.monotonic()+2
                buf=np.concatenate((buf,np.frombuffer(raw,"<i2").astype(np.float32)/32768))
                if len(buf)<12800:
                    continue
                spans=get_speech_timestamps(buf,threshold=.4,min_speech_duration_ms=160,
                                             min_silence_duration_ms=480,speech_pad_ms=120)
                if not spans:
                    buf=buf[-9600:]
                    continue
                end=spans[0]["end"]
                done=len(spans)>1 or len(buf)-end>=3800 or len(buf)>=144000
                before=mt.device
                text=translate(model,buf[:end] if done else buf,done,pair)
                if before!=mt.device:
                    events.put(("status",ready+"   •   NLLB "+mt.device))
                if (text or done) and not paused.is_set() and not reset_audio.is_set():
                    events.put(("final" if done else "caption",text,epoch))
                if done:
                    buf=buf[max(0,end-2400):]
            proc.terminate()
            proc.wait()
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait()

def main():
    sys.path.append("/usr/lib/python3/dist-packages")
    import gi
    gi.require_version("Gtk","3.0")
    gi.require_version("AyatanaAppIndicator3","0.1")
    from gi.repository import Gtk, GLib, Gdk, AyatanaAppIndicator3 as Panel

    win=Gtk.Window(title="Bebu")
    win.set_keep_above(True)
    win.set_icon_name("preferences-desktop-locale")
    screen=Gdk.Display.get_default().get_primary_monitor().get_workarea()
    width=min(940,screen.width-40)
    win.set_default_size(width,340)
    win.set_gravity(Gdk.Gravity.SOUTH_WEST)
    win.move(screen.x+(screen.width-width)//2,screen.y+screen.height-470)
    from gi.repository import Pango
    css=Gtk.CssProvider()
    css.load_from_path("style.css")
    Gtk.StyleContext.add_provider_for_screen(win.get_screen(),css,600)
    win.set_name("live")
    def named(widget,name):
        widget.set_name(name)
        return widget
    top=named(Gtk.Box(spacing=8),"top")
    win.set_titlebar(top)
    logo=Gtk.DrawingArea()
    logo.set_size_request(32,32)
    def waveform(widget,ctx):
        ctx.set_line_cap(1)
        ctx.set_line_width(3)
        ctx.set_source_rgb(.47,.92,.80)
        mid=widget.get_allocated_height()/2
        for i,h in enumerate([5,14,24,10,18,6]):
            x=3.5+5*i
            ctx.move_to(x,mid-h/2)
            ctx.line_to(x,mid+h/2)
            ctx.stroke()
    logo.connect("draw",waveform)
    top.add(logo)
    top.add(named(Gtk.Label(label="Bebu"),"brand"))
    route=named(Gtk.Button(halign=Gtk.Align.START),"route")
    route.set_margin_start(14)
    top.pack_start(route,True,True,0)
    box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    win.add(box)
    body=named(Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6,valign=Gtk.Align.CENTER),"body")
    box.pack_start(body,True,True,0)
    def line(name):
        item=named(Gtk.Label(),name)
        item.set_line_wrap(True)
        item.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        item.set_max_width_chars(55)
        item.set_justify(Gtk.Justification.CENTER)
        body.add(item)
        item.connect("notify::label",lambda w,_:w.set_visible(bool(w.get_text())))
        return item
    previous=line("previous")
    current=line("current")
    idle=line("idle")
    reply_ui=replies.install(Gtk,GLib,box,reset_audio)
    foot=named(Gtk.Box(spacing=8),"foot")
    box.pack_end(foot,False,False,0)
    dot=Gtk.Label()
    foot.add(dot)
    status=named(Gtk.Label(xalign=0),"status")
    status.set_ellipsize(Pango.EllipsizeMode.END)
    foot.pack_start(status,True,True,0)
    def update_status():
        listening=state.startswith("Listening")
        color="#75e7c5" if listening else "#f5c678"
        hint="Waiting for speech…" if listening else "Preparing captions…"
        if replies.hold.is_set():
            hint="Captions on hold during your reply"
        if paused.is_set():
            color="#f5c678"
            hint="Captions paused"
        elif not listening and not state.startswith("Loading"):
            hint="Translation unavailable"
            color="#ff8c99"
        dot.set_markup(f'<span foreground="{color}">●</span>')
        idle.set_text(hint)
        status.set_text("Paused" if paused.is_set() else state)
        status.set_tooltip_text(status.get_text())
    tray=Panel.Indicator.new("bebu","preferences-desktop-locale",
                             Panel.IndicatorCategory.APPLICATION_STATUS)
    tray.set_title("Bebu")
    menu=Gtk.Menu()
    def action(title,fn):
        item=Gtk.MenuItem(label=title)
        item.connect("activate",fn)
        menu.append(item)
        return item
    def icon(name):
        return Gtk.Image.new_from_icon_name(name+"-symbolic",Gtk.IconSize.MENU)
    def button(title,fn,image,name):
        b=named(Gtk.Button(),name)
        b.set_tooltip_text(title)
        b.set_image(icon(image))
        b.set_always_show_image(True)
        b.connect("clicked",fn)
        top.add(b)
        return b
    def visibility(*args):
        if win.get_visible() and not win.get_window().get_state() & Gdk.WindowState.ICONIFIED:
            win.hide()
            show.set_label("Show captions")
        else:
            win.present()
            show.set_label("Hide captions")
    show=action("Hide captions",visibility)
    state="Loading Whisper…"
    def toggle(*args):
        if paused.is_set():
            paused.clear()
        else:
            paused.set()
            reset_audio.set()
            current.set_text("")
            previous.set_text("")
        title="Resume" if paused.is_set() else "Pause"
        pause.set_label(title)
        control.set_label(title)
        control.set_image(icon("media-playback-start" if paused.is_set() else "media-playback-pause"))
        control.set_name(title.lower())
        control.set_tooltip_text(title)
        update_status()
    pause=action("Pause",toggle)
    control=button("Pause",toggle,"media-playback-pause","pause")
    control.set_label("Pause")
    button("Hide to panel",visibility,"window-minimize","hide")
    button("Quit Bebu",lambda *_:win.destroy(),"window-close","close")
    def change_speech(pair):
        global preference,generation
        nonlocal complete
        preference=pair
        generation+=1
        reset_audio.set()
        current.set_text("")
        previous.set_text("")
        complete=False
    language_ui=speech.install(Gtk,route,menu,preference,change_speech)
    model_button=named(Gtk.Button(),"clock")
    model_button.set_tooltip_text("Choose a translation model")
    foot.add(model_button)
    model_picker=Gtk.Popover.new(model_button)
    model_picker.set_position(Gtk.PositionType.TOP)
    model_list=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,margin=8,spacing=3)
    model_picker.add(model_list)
    model_list.add(Gtk.Label(label="Translation model",margin=5))
    model_button.connect("clicked",lambda *_:model_picker.popup())
    model_holder=Gtk.MenuItem(label="Translation model")
    model_menu=Gtk.Menu()
    model_holder.set_submenu(model_menu)
    menu.append(model_holder)
    radios={}
    buttons={}
    def mark_model():
        model_button.set_label(models.names.get(selected,"Auto")+"  ▾")
        for key,b in buttons.items():
            b.set_label(("✓  " if key==selected else "     ")+models.choices[key])
    def select_model(item,key):
        global selected
        nonlocal state,complete
        if not item.get_active():
            return
        selected=key
        if "--switch-test" not in sys.argv:
            models.settings.write_text(key)
        mark_model()
        previous.set_text("")
        current.set_text("")
        complete=False
        state="Loading model…"
        update_status()
        reset_audio.set()
        switch.set()
    def choose_model(_,key):
        model_picker.popdown()
        if radios[key].get_active():
            select_model(radios[key],key)
        else:
            radios[key].set_active(True)
    group=None
    for key,title in models.choices.items():
        group=Gtk.RadioMenuItem.new_with_label_from_widget(group,title)
        radios[key]=group
        model_menu.append(group)
        b=Gtk.Button(relief=Gtk.ReliefStyle.NONE)
        b.connect("clicked",choose_model,key)
        model_list.add(b)
        buttons[key]=b
    radios[selected].set_active(True)
    for key,item in radios.items():
        item.connect("toggled",select_model,key)
    mark_model()
    model_list.show_all()
    settings=Path("duration.txt")
    choices=(4,6,8,10,12,15)
    duration=8
    if settings.exists() and settings.read_text().strip() in map(str,choices):
        duration=int(settings.read_text())
    clock=named(Gtk.Button(label=f"{duration} sec"),"clock")
    clock.set_image(icon("alarm"))
    clock.set_always_show_image(True)
    clock.set_tooltip_text("Change caption duration")
    foot.add(clock)
    picker=Gtk.Popover.new(clock)
    picker.set_position(Gtk.PositionType.TOP)
    durations=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,margin=6)
    picker.add(durations)
    durations.add(Gtk.Label(label="Caption duration",margin=6))
    clock.connect("clicked",lambda *_:picker.popup())
    def choose(_,option):
        option.set_active(True)
        picker.popdown()
    def change(item,value):
        nonlocal duration
        if item.get_active():
            duration=value
            clock.set_label(f"{duration} sec")
            settings.write_text(str(value))
    submenu=Gtk.Menu()
    holder=Gtk.MenuItem(label="Caption duration")
    menu.append(holder)
    holder.set_submenu(submenu)
    group=None
    for seconds in choices:
        option=Gtk.RadioMenuItem.new_with_label_from_widget(group,f"{seconds} seconds")
        choice=Gtk.Button(label=f"{seconds} seconds",relief=Gtk.ReliefStyle.NONE)
        choice.connect("clicked",choose,option)
        durations.add(choice)
        group=option
        option.set_active(seconds==duration)
        option.connect("toggled",change,seconds)
        submenu.append(option)
    durations.show_all()
    action("Quit Bebu",lambda *_:win.destroy())
    menu.show_all()
    tray.set_menu(menu)
    tray.set_status(Panel.IndicatorStatus.ACTIVE)
    win.connect("destroy",lambda *_:Gtk.main_quit())
    win.connect("key-press-event",lambda _,e:win.destroy() if e.keyval==Gdk.KEY_Escape else False)
    win.show_all()
    previous.hide()
    current.hide()
    update_status()
    last=older=0
    complete=False
    def refresh():
        nonlocal last,older,complete,state
        now=time.monotonic()
        while not events.empty():
            kind,msg,*stamp=events.get()
            if stamp and stamp[0]!=generation:
                continue
            if kind=="status":
                state=msg
                if not paused.is_set():
                    update_status()
            elif not paused.is_set():
                if msg:
                    if complete:
                        previous.set_text(current.get_text())
                        older=last
                    current.set_text(msg)
                    last=now
                if msg or kind=="final":
                    complete=kind=="final"
        if now-last>duration and current.get_text():
            current.set_text("")
        if now-older>duration and previous.get_text():
            previous.set_text("")
        idle.set_visible(not (current.get_text() or previous.get_text()))
        return True
    GLib.timeout_add(35,refresh)
    thread=threading.Thread(target=worker,daemon=True)
    preview="--preview" in sys.argv
    if preview:
        reply_ui[2].set_text("Thanks for calling. How was your day?")
        events.put(("status","Listening   •   RTX 4060"))
        events.put(("final","I thought you were coming home tomorrow."))
        events.put(("caption","I wanted to surprise you."))
        def snapshot():
            import cairo
            surface=cairo.ImageSurface(cairo.FORMAT_ARGB32,win.get_allocated_width(),win.get_allocated_height())
            win.draw(cairo.Context(surface))
            surface.write_to_png("preview.png")
            win.destroy()
            return False
        GLib.timeout_add(650,snapshot)
    else:
        thread.start()
    if "--reply-test" in sys.argv:
        import tempfile
        temp=tempfile.TemporaryDirectory()
        replies.prefs=Path(temp.name)/"test.json"
        voice,target,entry,button,result=reply_ui
        replies.stream=lambda *_:iter([(48000,bytes(16000))]*5)
        def click_reply():
            voice.set_active(1)
            target.set_active_id("tgl_Latn")
            entry.set_text("How are you?")
            button.clicked()
            return False
        def verify_reply():
            if result.get_text().startswith("Kumusta") and state.startswith("Listening"):
                print("Reply, silent playback, caption resume OK",state)
                win.destroy()
                return False
            return True
        GLib.timeout_add(4500,click_reply)
        GLib.timeout_add(500,verify_reply)
        GLib.timeout_add(15000,win.destroy)
    if "--language-test" in sys.argv:
        import tempfile
        with_file=tempfile.TemporaryDirectory()
        speech.settings=Path(with_file.name)/"speech.txt"
        def check_languages():
            pop,output,rows,radios,modes=language_ui
            route.clicked()
            assert pop.get_visible()
            output.set_active_id("transcribe")
            rows.emit("row-activated",rows.get_row_at_index(0))
            assert preference==speech.read()==("auto","transcribe")
            output.set_active_id("tgl_Latn")
            assert preference==speech.read()==("auto","tgl_Latn")
            modes["spa_Latn"].set_active(True)
            assert output.get_active_id()=="spa_Latn"
            radios["es"].set_active(True)
            modes["translate"].set_active(True)
            assert preference==speech.read()==("es","translate")
            radios["tl"].set_active(True)
            events.put(("final","obsolete",generation-1))
            refresh()
            assert current.get_text()!="obsolete"
            print("Language controls OK",len(radios)-1,route.get_label(),status.get_text())
            return False
        GLib.timeout_add(4500,check_languages)
        GLib.timeout_add(5600,win.destroy)
    if "--switch-test" in sys.argv:
        order=iter(["medium","small","large-v3"])
        def check():
            if not state.startswith("Listening"):
                if state.startswith("Loading"):
                    return True
                print(state)
                win.destroy()
                return False
            print(selected,state,flush=True)
            key=next(order,None)
            if key is None:
                win.destroy()
                return False
            if key=="small":
                radios[key].set_active(True)
            else:
                model_button.clicked()
                buttons[key].clicked()
            return True
        GLib.timeout_add(1000,check)
        GLib.timeout_add(45000,win.destroy)
    if "--smoke" in sys.argv:
        def test():
            print(status.get_text(), "panel connected:",tray.get_property("connected"))
            clock.clicked()
            assert picker.get_visible()
            picker.popdown()
            show.activate()
            assert not win.get_visible()
            show.activate()
            pause.activate()
            assert paused.is_set()
            control.clicked()
            assert not paused.is_set()
            events.put(("final","First"))
            events.put(("caption","Next"))
            refresh()
            assert previous.get_text()=="First" and current.get_text()=="Next"
            print("controls and captions OK",duration)
            nonlocal last,older
            older=last=time.monotonic()-duration+0.5
            refresh()
            assert current.get_text()=="Next"
            older=last=time.monotonic()-duration-0.5
            refresh()
            assert not current.get_text() and not previous.get_text()
            print("expiry OK")
            return False
        GLib.timeout_add(6000,test)
        GLib.timeout_add(6600,win.destroy)
    Gtk.main()
    stop.set()
    replies.shutdown()
    if not preview: thread.join(12)

if __name__=="__main__":
    main()
