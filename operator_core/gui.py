import json
import tkinter as tk
from tkinter import ttk, messagebox
from .core import parse_command

def launch(engine):
    root=tk.Tk(); root.title('WENS Operator'); root.geometry('780x560'); root.minsize(590,420)
    root.columnconfigure(0,weight=1); root.rowconfigure(3,weight=1)
    ttk.Label(root,text='WENS Operator',font=('TkDefaultFont',22,'bold')).grid(row=0,column=0,sticky='w',padx=20,pady=(18,5))
    ttk.Label(root,text='Local commands  •  Preview before execution  •  Verifiable receipts').grid(row=1,column=0,sticky='w',padx=20)
    inp=ttk.Entry(root); inp.grid(row=2,column=0,sticky='ew',padx=20,pady=14); inp.insert(0,'list files')
    output=tk.Text(root,wrap='word',state='disabled',font=('TkFixedFont',10)); output.grid(row=3,column=0,sticky='nsew',padx=20)
    controls=ttk.Frame(root); controls.grid(row=4,column=0,sticky='ew',padx=20,pady=12)
    def show(value):
        output.config(state='normal'); output.delete('1.0','end'); output.insert('1.0',json.dumps(value,ensure_ascii=False,indent=2)); output.config(state='disabled')
    def action(apply=False):
        try:
            plan=parse_command(inp.get()); show(engine.execute(plan))
            if apply and messagebox.askyesno('Approve plan','Execute the displayed plan?'):
                show(engine.execute(plan,approved=True))
        except Exception as e: messagebox.showerror('Cannot execute',str(e))
    def history():
        try:
            with engine.lock(): show(engine.history())
        except Exception as e: messagebox.showerror('History',str(e))
    ttk.Button(controls,text='Preview',command=action).pack(side='left',padx=(0,8)); ttk.Button(controls,text='Review & execute',command=lambda:action(True)).pack(side='left',padx=8); ttk.Button(controls,text='Receipts',command=history).pack(side='left',padx=8)
    root.mainloop()
