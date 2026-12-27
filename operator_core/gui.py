"""Local workflow dashboard. Only the main thread accesses Tk."""
import json
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from pathlib import Path

from . import __version__
from .com_worker import keep_mta_alive, mta_worker
from .voice import voice_preview
from .memory import suggest
from .workflow import compile_flow, load_flow, run_flow, save_flow

BG, INK, MUTED, BLUE = "#f1f5f9", "#12253b", "#48627b", "#1359cd"


def describe(item):
    kind = item["action"]
    if kind == "semantic_calculate":
        plan=item["plan"]
        return f'Native Calculator (clears current display)   {plan["expression"]} = {plan["answer"]}'
    if kind == "calculate":
        plan = item["plan"]
        return f'Calculator   {plan["expression"]} = {plan["answer"]}   (focus and clear Calculator before input)'
    if kind == "fill_form":
        return f'Temporary form test (no submit)  {item["url"]}  {item["label"]}={item["value"]}'
    if kind == "verify_page":
        return f'Check page   {item["url"]}   for   {item["phrase"]}'
    return kind.replace("_", " ").title() + "   " + "   ".join(
        f"{k}={v}" for k,v in item.items() if k != "action")


class Dashboard:
    def __init__(self, root, engine):
        self.root, self.engine = root, engine
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.busy = False
        self.reviewed = None
        self.pending_source = None
        self.last_recordable = None
        from .local_server import ManagedServer
        self.local_server = ManagedServer()
        self.model = tk.StringVar()
        self.device = tk.StringVar()
        self.speech = tk.StringVar(value="English")
        self.saved = tk.StringVar()
        self.state = tk.StringVar(value="Ready")
        self.controls = []
        root.title("WENS Operator")
        root.geometry("1020x710")
        root.minsize(820, 600)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda event: self.cancel())
        bar = tk.Frame(root, bg=INK)
        bar.pack(fill="x")
        self.label(bar, "WENS Operator", 18, "white", True).pack(side="left",padx=(22,8),pady=16)
        self.label(bar, "v"+__version__, 10, "#b9cce0").pack(side="left")
        self.halt = self.button(bar, "Stop  (Esc)", self.cancel, "#b5273a", track=False)
        self.halt.pack(side="right",padx=20)
        self.halt.config(state="disabled")
        self.label(bar, self.state, 11, "white").pack(side="right")
        body = tk.Frame(root, bg=BG)
        body.pack(fill="both",expand=True,padx=18,pady=18)
        body.columnconfigure(0, weight=5,uniform="pane")
        body.columnconfigure(1, weight=6,uniform="pane")
        body.rowconfigure(0,weight=1)
        left = tk.Frame(body,bg="white",padx=16,pady=14)
        left.grid(row=0,column=0,sticky="nsew",padx=(0,8))
        right = tk.Frame(body,bg="white",padx=16,pady=14)
        right.grid(row=0,column=1,sticky="nsew",padx=(8,0))
        self.label(left,"Workflow",15,INK,True).pack(anchor="w")
        self.label(left,"One command per line",10,MUTED).pack(anchor="w",pady=(4,10))
        self.editor = self.textbox(left,7)
        self.editor.insert("1.0","list files")
        self.editor.edit_modified(False)
        self.editor.bind("<<Modified>>", self.changed)
        row = self.row(left)
        self.button(row,"Preview", self.preview,BLUE).pack(side="left")
        self.button(row,"Draft",self.make_draft).pack(side="left",padx=(6,0))
        self.run_button = self.button(row,"Approve & run", self.run,"#087760",track=False)
        self.run_button.pack(side="left",padx=8)
        self.run_button.config(state="disabled")
        self.label(left,"Saved workflows",11,INK,True).pack(anchor="w",pady=(10,0))
        row = self.row(left)
        self.combo = ttk.Combobox(row,textvariable=self.saved,state="readonly",width=12)
        self.combo.pack(side="left",expand=True,fill="x")
        self.button(row,"Load",self.load).pack(side="left",padx=5)
        self.button(row,"Save as",self.save).pack(side="left")
        self.refresh()
        self.button(left,"Find related saved workflows",self.recall).pack(anchor="w")
        self.label(left,"Offline voice",11,INK,True).pack(anchor="w",pady=(10,4))
        row = self.row(left)
        ttk.Entry(row,textvariable=self.model,width=16).pack(side="left",expand=True,fill="x")
        self.button(row,"Model folder",self.folder).pack(side="left",padx=(6,0))
        row = self.row(left)
        ttk.Combobox(row,textvariable=self.speech,values=("English","Assamese"),state="readonly",width=10).pack(side="left",padx=(0,6))
        self.label(row,"Mic ID",10,MUTED).pack(side="left")
        ttk.Entry(row,textvariable=self.device,width=5).pack(side="left",padx=8)
        self.button(row,"Listen 5s",self.listen,BLUE).pack(side="left")
        self.label(left,"Speech opens a preview for approval.",10,MUTED).pack(anchor="w")
        row = self.row(right)
        self.label(row,"Activity",15,INK,True).pack(side="left")
        self.button(row,"Receipts",self.history).pack(side="right")
        self.button(row,"Audit last run",self.audit_last).pack(side="right",padx=5)
        tools = tk.Menubutton(row,text="Tools",bg=INK,fg="white",font=("Segoe UI",10,"bold"),
                              padx=10,pady=6,relief="flat",direction="below")
        menu = tk.Menu(tools,tearoff=False)
        for title, command in (
            ("Start managed Local AI", self.start_local_ai),
            ("Stop managed Local AI", self.stop_local_ai),
            ("Dependency check", self.dependency_check),
            ("Record last complete workflow", self.record_last),
            ("Load a recording", self.load_recording),
            ("Remember task alias", self.remember_task),
            ("List task memory", self.list_task_memory),
            ("Forget task alias", self.forget_task),
            ("Diagnose last run", self.diagnose_last),
            ("Preview recovery follow-up", self.recover_last),
            ("Schedule reviewed workflow", self.schedule_reviewed),
            ("List schedules", self.schedule_list),
            ("Run one due job", self.schedule_due),
            ("Cancel pending job", self.cancel_job),
            ("System resources", self.resources),
            ("Recorded outcomes", self.outcomes)):
            menu.add_command(label=title,command=command)
        tools.configure(menu=menu)
        tools.pack(side="right")
        self.controls.append(tools)
        self.output = self.textbox(right,12)
        self.output.config(state="disabled")
        self.show("Select Preview to review the steps.\n\nExample workflow\n\nopen calculator\ncalculate seven plus five\nlist files\n\nStop cancels pending actions. Completed actions remain.")
        root.after(75,self.poll)

    def label(self,parent,value,size,color,bold=False):
        arg = {"textvariable":value} if isinstance(value,tk.Variable) else {"text":value}
        return tk.Label(parent,**arg,bg=parent["bg"],fg=color,anchor="w",
                        font=("Segoe UI",size,"bold" if bold else "normal"))

    def button(self,parent,label,fn,bg=INK,track=True):
        widget=tk.Button(parent,text=label,command=fn,bg=bg,fg="white",relief="flat",
                         activebackground=BLUE,activeforeground="white",padx=10,pady=6,
                         disabledforeground="#aab6c6",font=("Segoe UI",10,"bold"),cursor="hand2")
        if track:
            self.controls.append(widget)
        return widget

    def row(self,parent):
        row=tk.Frame(parent,bg=parent["bg"])
        row.pack(fill="x",pady=6)
        return row

    def textbox(self,parent,height):
        from tkinter.scrolledtext import ScrolledText
        widget=ScrolledText(parent,wrap="word",width=12,height=height,font=("Segoe UI",11),
                            bg="#f5f8fc",fg=INK,relief="flat",padx=10,pady=10,spacing3=5,undo=True)
        widget.pack(fill="both",expand=True)
        return widget

    def show(self,text,append=False):
        self.output.config(state="normal")
        if not append:
            self.output.delete("1.0","end")
        self.output.insert("end",text+"\n")
        self.output.see("end" if append else "1.0")
        self.output.config(state="disabled")

    def source(self):
        return self.editor.get("1.0","end-1c")

    def invalidate(self):
        self.reviewed=None
        self.run_button.config(state="disabled")

    def changed(self,event):
        if self.editor.edit_modified():
            self.editor.edit_modified(False)
            # Tk can deliver a queued modification event after Preview.
            # Only invalidate an approved snapshot when its text actually differs.
            if self.reviewed is not None and self.source()==self.reviewed:
                return
            self.invalidate()
            if not self.busy:
                self.state.set("Ready")

    def replace(self,text):
        self.editor.delete("1.0","end")
        self.editor.insert("1.0",text)
        self.editor.edit_modified(False)
        self.invalidate()

    def preview(self):
        self.invalidate()
        try:
            text=self.source()
            self.editor.edit_modified(False)
            plan=compile_flow(text)
            self.show("\n\n".join(f"{i}.  {describe(item)}" for i,item in enumerate(plan,1)))
            self.reviewed=text
            self.state.set("Review")
            self.run_button.config(state="normal")
        except Exception as exc:
            self.show(str(exc))
            self.state.set("Invalid")

    def start(self,fn,label):
        self.invalidate()
        self.busy=True
        self.stop.clear()
        self.state.set(label)
        self.show(label)
        self.editor.config(state="disabled")
        self.halt.config(state="normal")
        for control in self.controls:
            control.config(state="disabled")
        def worker():
            try:
                with mta_worker():
                    result = fn()
                self.events.put(("done",result))
            except Exception as exc:
                self.events.put(("error",str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def run(self):
        text=self.source()
        if self.busy or text!=self.reviewed:
            return
        self.pending_source=text
        self.last_recordable=None
        self.start(lambda:run_flow(self.engine,text,approved=True,stop=self.stop,
                    emit=lambda msg:self.events.put(("step",msg))),"Running")

    def cancel(self):
        if self.busy:
            self.stop.set()
            self.state.set("Stopping")
            self.show("Stop requested. Waiting for the current operation.",True)

    def close(self):
        if self.busy:
            self.cancel()
        else:
            try:
                self.local_server.stop()
            except Exception as exc:
                return messagebox.showerror("Local AI",str(exc))
            self.root.destroy()

    def poll(self):
        while not self.events.empty():
            kind,value=self.events.get_nowait()
            if kind=="step":
                self.show(value,True)
                continue
            source,self.pending_source=self.pending_source,None
            if (source is not None and kind=="done" and value.get("status") in ("verified","dispatched")
                    and value.get("verification",{}).get("receipt_chain")=="valid"):
                self.last_recordable=(source,value["run"])
            self.busy=False
            self.editor.config(state="normal")
            self.halt.config(state="disabled")
            for control in self.controls:
                control.config(state="normal")
            if kind=="error":
                self.state.set("Stopped" if self.stop.is_set() else "Error")
                self.show(value,True)
            elif "draft" in value:
                if self.stop.is_set():
                    self.state.set("Stopped")
                    self.show("Draft discarded.")
                else:
                    self.replace(value["draft"])
                    self.preview()
                    self.show_draft_details(value)
            elif "receipt_chain" in value or ("receipts" not in value and "transcript" not in value):
                self.state.set(value["status"].replace("_"," ").title())
                self.show(json.dumps(value,ensure_ascii=False,indent=2))
            elif "transcript" in value:
                if self.stop.is_set() or not value.get("plan"):
                    self.state.set("Stopped" if self.stop.is_set() else "No command")
                    self.show("Recording discarded." if self.stop.is_set() else "No matching command. Check model and microphone.")
                else:
                    self.replace(value.get("command",value["transcript"]))
                    self.preview()
            else:
                self.state.set(value["status"].title())
                self.show(value.get("reason",value["status"].upper()),True)
                for record in value["receipts"]:
                    if record["action"] in ("list_files","find_files","search_text"):
                        self.show("\n".join(record["evidence"].get("names",[])) or "No matching files",True)
                    elif record["action"] in ("list_apps","inspect_page"):
                        self.show(json.dumps(record["evidence"],ensure_ascii=False,indent=2),True)
                if "verification" in value:
                    v=value["verification"]
                    self.show("Receipt chain: "+v.get("receipt_chain","unverified"),True)
                    self.show(f"Verified steps: {v.get('verified_steps',0)} · Dispatch only: {v.get('dispatch_only_steps',0)}",True)
        self.root.after(75,self.poll)

    def make_draft(self):
        from .reasoning import plan_request
        from .core import OperatorError
        self.invalidate()
        text=self.source()
        try:
            value=plan_request(self.engine,text)
        except OperatorError:
            if self.local_server.active():
                port,key=self.local_server.port,self.local_server.key
                self.start(lambda:plan_request(self.engine,text,port,"local",api_key=key),"Generating managed local draft")
                return
            port=simpledialog.askinteger("Optional local AI","Rules did not match. Enter the port of your trusted local model server, or cancel.",minvalue=1,maxvalue=65535)
            if port is None:
                self.show("No draft generated. Use supported commands or a trusted local model.")
                return
            model=simpledialog.askstring("Local AI model","Model name used by your local server:",initialvalue="local")
            if model is None:
                return
            self.start(lambda:plan_request(self.engine,text,port,model),"Generating local draft")
        else:
            self.replace(value["draft"])
            self.preview()
            self.show_draft_details(value)

    def start_local_ai(self):
        if self.local_server.active():
            return self.show("Managed server already running.")
        exe=filedialog.askopenfilename(title="Select trusted llama-server executable")
        if not exe:
            return
        model=filedialog.askopenfilename(title="Select trusted GGUF model",filetypes=[("GGUF","*.gguf")])
        if not model:
            return
        mode=simpledialog.askstring("Resource profile","Enter low-ram, cpu or gpu (GPU requires compatible runtime).",initialvalue="low-ram")
        if mode is None:
            return
        if messagebox.askyesno("Start local AI","Start the selected executable and model on an authenticated local port?"):
            self.start(lambda:self.local_server.start(exe,model,mode,stop=self.stop),"Starting local AI")

    def stop_local_ai(self):
        self.start(self.local_server.stop,"Stopping managed local AI")

    def dependency_check(self):
        from .doctor import inspect_dependencies
        self.start(lambda:inspect_dependencies(self.engine),"Checking dependencies")

    def show_draft_details(self,value):
        self.show("Draft route: "+value["route"]+" · Review before approval.",True)
        if value.get("guidance"):
            self.show(value["guidance"],True)
        for effect in value.get("effects",[]):
            self.show(f'Step {effect["step"]}: {effect["effect"]}',True)
        for warning in value.get("warnings",[]):
            self.show(f'Warning (step {warning["step"]}): {warning["message"]}',True)

    def remember_task(self):
        from .reasoning import remember
        from .operations import recordings
        try:
            names=recordings(self.engine)
            if not names:
                return self.show("Record a completed workflow first.")
            name=simpledialog.askstring("Task memory","Recording name:\n"+", ".join(names[:30]))
            if not name:
                return
            request=simpledialog.askstring("Task memory","Exact request alias (do not enter secrets):")
            if request and messagebox.askyesno("Task memory","Remember this alias for future previews?"):
                self.start(lambda:remember(self.engine,request,name,approved=True),"Saving task memory")
        except Exception as exc:
            messagebox.showerror("Task memory",str(exc))

    def list_task_memory(self):
        from .reasoning import memories
        self.start(lambda:memories(self.engine),"Reading task memory")

    def forget_task(self):
        from .reasoning import forget
        request=simpledialog.askstring("Task memory","Exact request alias to forget:")
        if request and messagebox.askyesno("Task memory","Remove this alias? Recording and receipts remain."):
            self.start(lambda:forget(self.engine,request,approved=True),"Forgetting task alias")

    def diagnose_last(self):
        from .reasoning import diagnose
        self.start(lambda:diagnose(self.engine),"Diagnosing receipts")

    def recover_last(self):
        from .reasoning import recovery_preview
        self.start(lambda:recovery_preview(self.engine),"Preparing read-only recovery preview")

    def record_last(self):
        from .operations import record_flow
        if self.last_recordable is None:
            return messagebox.showerror("Recording","Run a complete reviewed workflow first.")
        name=simpledialog.askstring("Record workflow","Name (ASCII). Source is stored in plain text. Do not record secrets.")
        if name:
            source,run=self.last_recordable
            self.start(lambda:record_flow(self.engine,name,source,run,approved=True),"Recording workflow")

    def load_recording(self):
        from .operations import recordings,recording_source
        try:
            names=recordings(self.engine)
            if not names:
                return self.show("No recordings.")
            name=simpledialog.askstring("Load recording","Choose a name to replace the editor:\n"+", ".join(names[:30]))
            if name:
                self.replace(recording_source(self.engine,name))
                self.preview()
        except Exception as exc:
            messagebox.showerror("Recording",str(exc))

    def schedule_reviewed(self):
        from .operations import schedule_add
        source=self.source()
        if source!=self.reviewed:
            return messagebox.showerror("Schedule","Preview the workflow first.")
        name=simpledialog.askstring("Schedule","Unique name (ASCII). Read-only commands only.")
        if not name:
            return
        at=simpledialog.askstring("Schedule","ISO date/time with timezone offset, e.g. 2026-12-19T09:00:00+05:30")
        if not at:
            return
        try:
            plan=schedule_add(self.engine,name,at,source)
            if messagebox.askyesno("Approve schedule","Run this read-only workflow once when a scheduler is active?\n"+plan["due_utc"]):
                self.start(lambda:schedule_add(self.engine,name,at,source,approved=True),"Saving schedule")
        except Exception as exc:
            messagebox.showerror("Schedule",str(exc))

    def schedule_list(self):
        from .operations import schedules
        self.start(lambda:{"status":"observed","jobs":schedules(self.engine)},"Reading schedules")

    def schedule_due(self):
        from .operations import schedule_tick
        self.start(lambda:schedule_tick(self.engine,stop=self.stop),"Checking due jobs")

    def cancel_job(self):
        from .operations import schedule_cancel
        name=simpledialog.askstring("Cancel schedule","Name of pending job")
        if name and messagebox.askyesno("Cancel schedule","Cancel this pending job?"):
            self.start(lambda:schedule_cancel(self.engine,name,approved=True),"Cancelling schedule")

    def resources(self):
        from .resources import snapshot
        self.start(lambda:snapshot(self.engine.root),"Reading system resources")

    def outcomes(self):
        from .operations import outcomes
        self.start(lambda:outcomes(self.engine),"Reading verified receipt outcomes")

    def audit_last(self):
        from .audit import audit_run
        self.start(lambda:audit_run(self.engine),"Checking recorded file outcomes")

    def folder(self):
        folder=filedialog.askdirectory(title="Select local speech model")
        if folder:
            self.model.set(folder)

    def listen(self):
        model=self.model.get().strip()
        device=self.device.get().strip()
        if not model or not Path(model).is_dir() or (device and not re_device(device)):
            return messagebox.showerror("Voice","Select a model folder. Mic ID must be blank or a number.")
        if self.source().strip() and not messagebox.askyesno("Voice","Replace editor text if a command is recognized?"):
            return
        language=self.speech.get()
        def recognize():
            opts=dict(device=int(device) if device else None,stop=self.stop,
                      on_ready=lambda:self.events.put(("step","Speak now for 5 seconds.")))
            if language=="Assamese":
                from .assamese import assamese_preview
                return assamese_preview(model,**opts)
            return voice_preview(model,commands=True,**opts)
        self.start(recognize,"Loading voice")

    def recall(self):
        self.invalidate()
        names=suggest(self.engine,self.source())
        self.combo["values"]=names
        if names:
            self.saved.set(names[0])
        self.show("Related saved workflows:\n"+"\n".join(names) if names else "No saved workflow matches.")
        self.state.set("Suggestions")

    def refresh(self):
        self.combo["values"]=sorted(p.name[5:-4] for p in self.engine.root.glob("flow-*.txt") if not p.is_symlink())

    def save(self):
        name=simpledialog.askstring("Save locally","Name (ASCII). Commands are stored as plain text.")
        if name:
            try:
                save_flow(self.engine,name,self.source())
                self.refresh()
                self.saved.set(name)
            except Exception as exc:
                messagebox.showerror("Save",str(exc))

    def load(self):
        try:
            text=load_flow(self.engine,self.saved.get())
            if self.source().strip() and not messagebox.askyesno("Load","Replace current editor text?"):
                return
            self.replace(text)
            self.preview()
        except Exception as exc:
            messagebox.showerror("Load",str(exc))

    def history(self):
        self.invalidate()
        try:
            with self.engine.lock():
                rows=self.engine.history()
            self.show("\n\n".join(json.dumps(r,ensure_ascii=False,indent=2) for r in reversed(rows[-50:])) or "No receipts.")
            self.state.set("Receipts")
        except Exception as exc:
            self.show(str(exc))


def re_device(value):
    return value.isascii() and value.isdigit() and len(value)<=5


def launch(engine):
    from .desktop import configure_dpi
    configure_dpi()
    with keep_mta_alive():
        root=tk.Tk()
        Dashboard(root,engine)
        root.mainloop()
