import json
from translation import targets
from pathlib import Path

languages = {"auto":"Auto-detect", **json.loads(Path("languages.json").read_text())}
outputs = {"translate":"English translation", "transcribe":"Original language"}
outputs.update({k:v for k,v in targets.items() if k!="eng_Latn"})
settings = Path("speech.txt")

def read():
    if settings.exists():
        pair = settings.read_text().split()
        if len(pair)==2 and pair[0] in languages and pair[1] in outputs:
            return tuple(pair)
    return ("tl","translate")

def install(Gtk, route, menu, initial, apply):
    source, task = initial
    pop = Gtk.Popover.new(route)
    layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=12)
    pop.add(layout)
    layout.add(Gtk.Label(label="Show subtitles in", xalign=0))
    output_search=Gtk.SearchEntry()
    output_search.set_placeholder_text("Find output language…")
    layout.add(output_search)
    output = Gtk.ComboBoxText()
    for key,name in outputs.items():
        output.append(key,name)
    output.set_active_id(task)
    layout.add(output)
    layout.add(Gtk.Label(label="Spoken language",xalign=0))
    search=Gtk.SearchEntry()
    search.set_placeholder_text("Search languages…")
    layout.add(search)
    scroll=Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
    scroll.set_size_request(285,230)
    rows=Gtk.ListBox()
    rows.set_selection_mode(Gtk.SelectionMode.NONE)
    scroll.add(rows)
    layout.add(scroll)
    labels={}
    radios={}
    modes={}
    def submenu(parent,title):
        holder=Gtk.MenuItem(label=title)
        parent.append(holder)
        child=Gtk.Menu()
        holder.set_submenu(child)
        return child
    panel=submenu(menu,"Spoken language")
    groups={letters:submenu(panel,letters[0]+" – "+letters[-1])
            for letters in ("ABCDE","FGHIJ","KLMN","OPQRS","TUVWXYZ")}
    order=["auto","tl"]+[k for k in languages if k not in ("auto","tl")]
    group=None
    for code in order:
        name=languages[code]
        group=Gtk.RadioMenuItem.new_with_label_from_widget(group,name)
        radios[code]=group
        if code in ("tl","auto"):
            panel.insert(group,order.index(code))
        else:
            next(child for letters,child in groups.items() if name[0] in letters).append(group)
        row=Gtk.ListBoxRow()
        row.code=code
        labels[code]=Gtk.Label(xalign=0,margin=6)
        row.add(labels[code])
        rows.add(row)
    modes_menu=submenu(menu,"Subtitle output")
    ranges=("ABCDE","FGHIJ","KLMN","OPQRS","TUVWXYZ")
    folders={r:submenu(modes_menu,r[0]+" – "+r[-1]) for r in ranges}
    group=None
    for key,name in outputs.items():
        group=Gtk.RadioMenuItem.new_with_label_from_widget(group,name)
        modes[key]=group
        if key in ("translate","transcribe","tgl_Latn"):
            modes_menu.insert(group,["translate","transcribe","tgl_Latn"].index(key))
        else:
            next((folders[r] for r in ranges if name[0].upper() in r),modes_menu).append(group)
    radios[source].set_active(True)
    modes[task].set_active(True)
    def display():
        title=languages[source]+"  →  "+targets.get(task,"English" if task=="translate" else "Original")
        route.set_label(title+"   ▾")
        route.set_tooltip_text("Change spoken language and subtitle output")
        for k,label in labels.items():
            label.set_text(("✓  " if k==source else "     ")+languages[k])
    def change(item,code,mode):
        nonlocal source,task
        if not item.get_active():
            return
        source,task=code or source,mode or task
        output_search.set_text("")
        output.set_active_id(task)
        display()
        settings.write_text(source+" "+task)
        apply((source,task))
    for code,item in radios.items():
        item.connect("toggled",change,code,None)
    for key,item in modes.items():
        item.connect("toggled",change,None,key)
    def selected(combo):
        key=combo.get_active_id()
        if key and key!=task:
            modes[key].set_active(True)
    output.connect("changed",selected)
    def filter_output(entry):
        query=entry.get_text().strip().lower()
        output.remove_all()
        for key,name in outputs.items():
            if query in (name+(" Filipino" if key=="tgl_Latn" else "")).lower():
                output.append(key,name)
        output.set_active_id(task)
        output.set_sensitive(bool(len(output.get_model())))
        output.set_tooltip_text(f"{len(output.get_model())} matches · Enter selects the first")
    output_search.connect("changed",filter_output)
    output_search.connect("activate",lambda *_:output.set_active(0))
    output.set_tooltip_text("Filter above and press Enter for the first match, or choose from the list")
    def activate(_,row):
        radios[row.code].set_active(True)
        pop.popdown()
    rows.connect("row-activated",activate)
    rows.set_filter_func(lambda row:search.get_text().strip().lower() in
        (languages[row.code]+" "+row.code+(" filipino" if row.code=="tl" else "")).lower())
    search.connect("changed",lambda *_:rows.invalidate_filter())
    def show(*_):
        output_search.set_text("")
        search.set_text("")
        scroll.get_vadjustment().set_value(0)
        pop.popup()
        search.grab_focus()
    route.connect("clicked",show)
    layout.show_all()
    display()
    return pop,output,rows,radios,modes
