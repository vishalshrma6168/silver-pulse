"""Beginner-friendly Tkinter UDP group chat client. Start using python -m client.gui."""
import os
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from datetime import datetime
from client.network import NetworkClient

class ChatGUI:
    def __init__(self, root):
        self.root=root; root.title("UDP Group Chat"); root.geometry("900x600"); root.minsize(720,480)
        self.username=None; self.room=None; self.private_to=None
        self.inbox=[]; self.network=NetworkClient(os.getenv("SERVER_ADDRESS","127.0.0.1"),int(os.getenv("SERVER_PORT","5000")),self.enqueue)
        self.show_login(); root.protocol("WM_DELETE_WINDOW",self.close)

    def enqueue(self,packet): self.inbox.append(packet)

    def poll(self):
        while self.inbox:
            p=self.inbox.pop(0); self.handle(p)
        if self.username: self.network.send("heartbeat")
        self.root.after(5000,self.poll)

    def clear(self):
        for widget in self.root.winfo_children(): widget.destroy()

    def show_login(self):
        self.clear(); frame=ttk.Frame(self.root,padding=40); frame.place(relx=.5,rely=.5,anchor="center")
        ttk.Label(frame,text="UDP Group Chat",font=("Segoe UI",22,"bold")).grid(row=0,column=0,columnspan=2,pady=(0,20))
        ttk.Label(frame,text="Username").grid(row=1,column=0,sticky="w",pady=5)
        self.user_entry=ttk.Entry(frame,width=30); self.user_entry.grid(row=1,column=1,pady=5)
        ttk.Label(frame,text="Password").grid(row=2,column=0,sticky="w",pady=5)
        self.pass_entry=ttk.Entry(frame,width=30,show="•"); self.pass_entry.grid(row=2,column=1,pady=5)
        ttk.Button(frame,text="Log in",command=self.login).grid(row=3,column=0,sticky="ew",pady=12)
        ttk.Button(frame,text="Register",command=self.register).grid(row=3,column=1,sticky="ew",padx=(8,0),pady=12)
        ttk.Label(frame,text="Server: 127.0.0.1:5000 (set SERVER_ADDRESS to change)",foreground="#666").grid(row=4,column=0,columnspan=2)
        self.root.after(250,self.poll)

    def credentials(self): return self.user_entry.get().strip(),self.pass_entry.get()
    def register(self):
        username,password=self.credentials()
        p=self.network.request("register",username=username,password=password)
        if not p: messagebox.showerror("Connection", "No response from server."); return
        (messagebox.showinfo if p.get("type")=="register_result" else messagebox.showerror)("Registration",p.get("message","Registration complete."))
    def login(self):
        username,password=self.credentials()
        p=self.network.request("login",username=username,password=password)
        if not p: messagebox.showerror("Connection", "No response from server."); return
        if not p.get("ok"): messagebox.showerror("Login",p.get("message","Login failed.")); return
        self.username=p["username"]; self.show_dashboard(); self.network.send("list_rooms"); self.network.send("list_users")

    def show_dashboard(self):
        self.clear(); self.root.title(f"UDP Group Chat — {self.username}")
        top=ttk.Frame(self.root,padding=12); top.pack(fill="x")
        ttk.Label(top,text=f"Welcome, {self.username}",font=("Segoe UI",16,"bold")).pack(side="left")
        ttk.Button(top,text="Log out",command=self.logout).pack(side="right")
        body=ttk.Frame(self.root,padding=12); body.pack(fill="both",expand=True)
        left=ttk.LabelFrame(body,text="Chat rooms",padding=10); left.pack(side="left",fill="both",expand=True,padx=(0,8))
        self.room_list=tk.Listbox(left,exportselection=False); self.room_list.pack(fill="both",expand=True)
        buttons=ttk.Frame(left); buttons.pack(fill="x",pady=(8,0))
        ttk.Button(buttons,text="Join selected",command=self.join_room).pack(side="left")
        ttk.Button(buttons,text="Create room",command=self.create_room).pack(side="right")
        right=ttk.LabelFrame(body,text="Online users",padding=10); right.pack(side="right",fill="both",expand=True,padx=(8,0))
        self.users_list=tk.Listbox(right,exportselection=False); self.users_list.pack(fill="both",expand=True)
        ttk.Button(right,text="Private message",command=self.open_private).pack(fill="x",pady=(8,0))

    def handle(self,p):
        kind=p.get("type")
        if kind=="rooms" and hasattr(self,"room_list"):
            self.rooms=p.get("rooms",[]); self.room_list.delete(0,"end")
            for r in self.rooms: self.room_list.insert("end",f'{r["name"]}  ·  {r["room_id"]}')
        elif kind=="users" and hasattr(self,"users_list"):
            self.users_list.delete(0,"end")
            for u in p.get("users",[]): self.users_list.insert("end",u)
        elif kind=="joined_room":
            self.room=p.get("room"); self.private_to=None; self.show_chat(p.get("history",[]))
        elif kind=="private_history_result":
            if self.private_to and p.get("username")==self.private_to and hasattr(self,"chat_text"):
                self.chat_text.configure(state="normal"); self.chat_text.delete("1.0","end"); self.chat_text.configure(state="disabled")
                for item in p.get("messages",[]): self.append_message(item)
        elif kind=="room_created": self.network.send("list_rooms")
        elif kind in ("chat_message","system","private_message"):
            if kind=="private_message" and self.private_to in (p.get("sender"),p.get("receiver")): self.append_message(p)
            elif kind!="private_message" and self.room and p.get("room_id")==self.room["room_id"]: self.append_message(p)
        elif kind=="notice": messagebox.showwarning("Session",p.get("message",""))
        elif kind=="error": messagebox.showerror("Chat",p.get("message","Request failed."))

    def create_room(self):
        name=simpledialog.askstring("Create room","Room name (up to 40 characters):",parent=self.root)
        if name: self.network.send("create_room",name=name)
    def join_room(self):
        selected=self.room_list.curselection()
        if not selected: messagebox.showinfo("Join room","Select a room first."); return
        self.network.send("join_room",room_id=self.rooms[selected[0]]["room_id"])
    def open_private(self):
        selected=self.users_list.curselection()
        if not selected: messagebox.showinfo("Private chat","Select an online user first."); return
        target=self.users_list.get(selected[0])
        if target==self.username: messagebox.showinfo("Private chat","Choose another user."); return
        self.private_to=target; self.room=None; self.network.send("private_history",username=target); self.show_chat([])

    def show_chat(self,history):
        self.clear(); title=self.room["name"] if self.room else f"Private chat with {self.private_to}"
        header=ttk.Frame(self.root,padding=10); header.pack(fill="x")
        ttk.Button(header,text="← Dashboard",command=self.back_dashboard).pack(side="left")
        ttk.Label(header,text=title,font=("Segoe UI",15,"bold")).pack(side="left",padx=15)
        if self.room: ttk.Button(header,text="Leave room",command=self.leave_room).pack(side="right")
        self.chat_text=tk.Text(self.root,state="disabled",wrap="word",font=("Segoe UI",10),padx=10,pady=10)
        self.chat_text.pack(fill="both",expand=True,padx=12)
        self.chat_text.tag_configure("meta",foreground="#687386"); self.chat_text.tag_configure("system",foreground="#687386",font=("Segoe UI",9,"italic"))
        bottom=ttk.Frame(self.root,padding=12); bottom.pack(fill="x")
        self.message_entry=ttk.Entry(bottom); self.message_entry.pack(side="left",fill="x",expand=True); self.message_entry.bind("<Return>",lambda e:self.send_message())
        ttk.Button(bottom,text="Send",command=self.send_message).pack(side="left",padx=(8,0))
        for item in history: self.append_message(item)
        self.message_entry.focus_set()

    def append_message(self,p):
        if not hasattr(self,"chat_text"): return
        stamp=p.get("timestamp","")
        try: stamp=datetime.fromisoformat(stamp.replace("Z","+00:00")).astimezone().strftime("%H:%M")
        except (ValueError,TypeError): stamp=""
        self.chat_text.configure(state="normal")
        if p.get("type")=="system": self.chat_text.insert("end",f'• {p.get("text","")}  {stamp}\n',"system")
        else:
            sender=p.get("sender",""); body=p.get("content","")
            self.chat_text.insert("end",f"{sender}  {stamp}\n","meta"); self.chat_text.insert("end",body+"\n\n")
        self.chat_text.configure(state="disabled"); self.chat_text.see("end")

    def send_message(self):
        content=self.message_entry.get().strip()
        if not content: return
        if self.private_to: self.network.send("private_message",receiver=self.private_to,content=content)
        elif self.room: self.network.send("group_message",room_id=self.room["room_id"],content=content)
        self.message_entry.delete(0,"end")
    def leave_room(self): self.network.send("leave_room"); self.back_dashboard()
    def back_dashboard(self):
        self.room=None; self.private_to=None; self.show_dashboard(); self.network.send("list_rooms"); self.network.send("list_users")
    def logout(self):
        self.network.send("logout"); self.username=None; self.room=None; self.show_login()
    def close(self):
        if self.username: self.network.send("logout")
        self.network.close(); self.root.destroy()

if __name__=="__main__":
    root=tk.Tk(); app=ChatGUI(root); root.mainloop()
