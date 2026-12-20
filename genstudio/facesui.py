"""Faces tab: pull people out of photos/videos, name them, and keep them in a library."""
from __future__ import annotations

import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from . import faces

CONSENT_TEXT = ("I confirm that every face I save is me, or belongs to someone who agreed to be used here. "
                "I won't use this to make fake images of real people without their consent.")
FILETYPES = [("Photos and videos", "*.png *.jpg *.jpeg *.webp *.bmp *.mp4 *.mov *.webm *.mkv *.avi *.m4v"),
             ("All files", "*.*")]


def to_pil(crop, size: int) -> Image.Image:
    im = Image.fromarray(crop[:, :, ::-1])
    im.thumbnail((size, size))
    return im


class FacesPanel(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.lib = faces.FaceLibrary()
        self.detector = None
        self.thumbs = []
        self.found_rows = []

        body = ctk.CTkScrollableFrame(self)
        body.pack(fill="both", expand=True)
        ctk.CTkLabel(body, text="Faces", font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(body, text="Add a photo or video, pick the people you want, name them and save. Then tick them "
                                "on the Edit tab (or an image→video model that accepts references) and the app sends "
                                "their saved photos with your prompt so the face stays the same. Everything stays on "
                                "your computer except the photos sent to the model you generate with.",
                     text_color="gray", wraplength=820, justify="left").pack(anchor="w", pady=(0, 8))

        self.consent_var = ctk.BooleanVar(value=bool(app.cfg.get("faces_consent")))
        crow = ctk.CTkFrame(body, fg_color="transparent")
        crow.pack(fill="x", pady=(0, 4))
        ctk.CTkCheckBox(crow, text="", width=24, variable=self.consent_var,
                        command=self.save_consent).pack(side="left", anchor="n")
        ctk.CTkLabel(crow, text=CONSENT_TEXT, wraplength=780, justify="left", anchor="w").pack(side="left")
        ctk.CTkLabel(body, text="For safety, the “turn off safety checker” switch is ignored whenever saved faces "
                                "are attached to a generation.", text_color="gray", wraplength=820,
                     justify="left").pack(anchor="w", pady=(0, 8))

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x")
        self.add_btn = ctk.CTkButton(bar, text="Add from photo or video…", command=self.pick_file)
        self.add_btn.pack(side="left")
        self.status = ctk.CTkLabel(bar, text="", text_color="gray", wraplength=600, justify="left")
        self.status.pack(side="left", padx=10)

        self.found_frame = ctk.CTkFrame(body, fg_color="transparent")
        self.found_frame.pack(fill="x", pady=(8, 0))

        ctk.CTkLabel(body, text="Saved people", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w", pady=(16, 4))
        self.lib_frame = ctk.CTkFrame(body, fg_color="transparent")
        self.lib_frame.pack(fill="x")
        self.render_library()

    # ------------------------------------------------------------------ helpers
    def save_consent(self):
        self.app.cfg.set("faces_consent", bool(self.consent_var.get()))
        self.app.cfg.save()

    def set_status(self, text: str):
        self.status.configure(text=text)

    def ui(self, fn):
        self.app.events.put(("ui", fn))

    # ------------------------------------------------------------------ scanning
    def pick_file(self):
        path = filedialog.askopenfilename(title="Photo or video with faces", filetypes=FILETYPES)
        if not path:
            return
        self.add_btn.configure(state="disabled")
        self.set_status("Starting…")
        threading.Thread(target=self._scan, args=(path,), daemon=True).start()

    def _scan(self, path):
        try:
            if self.detector is None:
                self.detector = faces.Detector(lambda t: self.ui(lambda: self.set_status(t)))
            clusters = faces.scan(path, self.detector, lambda t: self.ui(lambda: self.set_status(t)))
            self.ui(lambda: self.show_found(clusters))
        except Exception as e:
            msg = str(e)
            self.ui(lambda: (self.set_status(""), messagebox.showerror("Faces", msg)))
        finally:
            self.ui(lambda: self.add_btn.configure(state="normal"))

    def show_found(self, clusters):
        for w in self.found_frame.winfo_children():
            w.destroy()
        self.thumbs = [t for t in self.thumbs if t[0] == "lib"]
        if not clusters:
            self.set_status("No faces found. Try a clearer, front-facing photo or video.")
            return
        note = "" if self.detector.can_group else " (couldn't download the recognition model, so people aren't auto-grouped)"
        self.set_status(f"Found {len(clusters)} {'person' if len(clusters) == 1 else 'people'}{note}. "
                        "Name the ones you want and press Save.")
        for cl in clusters:
            row = ctk.CTkFrame(self.found_frame)
            row.pack(fill="x", pady=3)
            for crop in cl["crops"][:3]:
                img = ctk.CTkImage(to_pil(crop, 96), size=to_pil(crop, 96).size)
                self.thumbs.append(("found", img))
                ctk.CTkLabel(row, image=img, text="").pack(side="left", padx=4, pady=4)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", padx=8)
            ctk.CTkLabel(info, text=f"Seen {cl['count']}×", text_color="gray").pack(anchor="w")
            name = ctk.CTkEntry(info, placeholder_text="Name (existing name adds photos)", width=240)
            name.pack(anchor="w", pady=2)
            ctk.CTkButton(info, text="Save", width=80,
                          command=lambda c=cl, n=name, r=row: self.save_person(c, n, r)).pack(anchor="w")
            ctk.CTkButton(row, text="Skip", width=60, fg_color="gray30",
                          command=row.destroy).pack(side="right", padx=8)

    def save_person(self, cluster, entry, row):
        name = entry.get().strip()
        if not name:
            messagebox.showwarning("Name", "Type a name for this person first.")
            return
        if not self.consent_var.get():
            messagebox.showwarning("Consent", "Tick the confirmation box at the top first.")
            return
        self.lib.add(name, cluster["crops"])
        row.destroy()
        self.render_library()
        self.app.refresh_people()

    # ------------------------------------------------------------------ library
    def render_library(self):
        for w in self.lib_frame.winfo_children():
            w.destroy()
        self.thumbs = [t for t in self.thumbs if t[0] == "found"]
        names = self.lib.names()
        if not names:
            ctk.CTkLabel(self.lib_frame, text="Nobody saved yet.", text_color="gray").pack(anchor="w")
            return
        for n in names:
            row = ctk.CTkFrame(self.lib_frame)
            row.pack(fill="x", pady=3)
            for p in self.lib.files(n)[:3]:
                try:
                    im = Image.open(p)
                    im.thumbnail((72, 72))
                    img = ctk.CTkImage(im.copy(), size=im.size)
                    self.thumbs.append(("lib", img))
                    ctk.CTkLabel(row, image=img, text="").pack(side="left", padx=3, pady=3)
                except Exception:
                    pass
            ctk.CTkLabel(row, text=n, font=ctk.CTkFont(weight="bold")).pack(side="left", padx=10)
            ctk.CTkLabel(row, text=f"{len(self.lib.files(n))} photo(s)", text_color="gray").pack(side="left")
            ctk.CTkButton(row, text="Delete", width=70, fg_color="#7a2222", hover_color="#992b2b",
                          command=lambda n=n: self.delete(n)).pack(side="right", padx=8)

    def delete(self, name):
        if messagebox.askyesno("Delete", f"Delete {name} and their saved photos?"):
            self.lib.remove(name)
            self.render_library()
            self.app.refresh_people()
