import os
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

import search
from maze_recognition import recognize
from search import ALGORITHMS, DIR_LONG, DR, DC

COLOR_PATH = "#e0182d"
COLOR_FWD = "#1f5fe0"
COLOR_BWD = "#a070e0"
COLOR_GOAL = "#0a9d58"
ANY_DIR = "libovolná"
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp")


def app_folder():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def find_images():
    here = app_folder()
    for base in (here, os.path.dirname(here), os.getcwd()):
        found = []
        for folder in (base, os.path.join(base, "mazes")):
            if os.path.isdir(folder):
                found += [os.path.join(folder, n) for n in sorted(os.listdir(folder), key=str.lower)
                          if n.lower().endswith(IMAGE_EXT)]
        if found:
            return found
    return []


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("NNUI1 – agent v bludišti (A* / BIDI)")
        self.geometry("1280x820")
        self.images = find_images()
        self.mazes = {}
        self.maze = None
        self.start = None
        self.goal = None
        self.search = None
        self.paused = False
        self.timer = None
        self.expanded = []
        self.result = None
        self.photo = None
        self.build_window()

        if self.images:
            names = [os.path.basename(p).lower() for p in self.images]
            self.cb_maze.current(names.index("bludiste.bmp") if "bludiste.bmp" in names else 0)
            self.after(50, self.load_maze)
        else:
            self.after(50, lambda: messagebox.showwarning(
                "Žádné bludiště", "Nenašel jsem žádný obrázek bludiště (.png, .jpg, .bmp).\n\n"
                                  f"Zkopírujte obrázky do složky:\n{app_folder()}\na spusťte program znovu."))

    def build_window(self):
        panel = ttk.Frame(self, padding=8)
        panel.pack(side=tk.LEFT, fill=tk.Y)
        right = ttk.Frame(self, padding=(0, 8, 8, 8))
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        def heading(text, pady=0):
            ttk.Label(panel, text=text, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(pady, 0))

        heading("Bludiště")
        self.cb_maze = ttk.Combobox(panel, state="readonly", width=34,
                                    values=[os.path.basename(p) for p in self.images])
        self.cb_maze.pack(fill=tk.X)
        self.cb_maze.bind("<<ComboboxSelected>>", lambda e: self.load_maze())
        self.var_grid = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, text="Zobrazit rozpoznanou mřížku", variable=self.var_grid,
                        command=self.redraw).pack(anchor="w", pady=(4, 0))
        self.txt_info = tk.Text(panel, width=40, height=6, wrap=tk.WORD, font=("Segoe UI", 8),
                                relief=tk.FLAT, background=self.cget("background"))
        self.txt_info.pack(fill=tk.X, pady=(2, 6))

        heading("Algoritmus")
        self.cb_algo = ttk.Combobox(panel, state="readonly", values=list(ALGORITHMS))
        self.cb_algo.current(0)
        self.cb_algo.pack(fill=tk.X)

        heading("Start a cíl (x = sloupec, y = řádek)", 8)
        grid = ttk.Frame(panel)
        grid.pack(fill=tk.X)
        self.var_sx, self.var_sy, self.var_gx, self.var_gy = (tk.StringVar() for _ in range(4))
        self.var_sd = tk.StringVar(value="východ")
        self.var_gd = tk.StringVar(value=ANY_DIR)
        rows = [("Start", self.var_sx, self.var_sy, self.var_sd, DIR_LONG),
                ("Cíl", self.var_gx, self.var_gy, self.var_gd, [ANY_DIR] + DIR_LONG)]
        for i, (name, vx, vy, vd, dirs) in enumerate(rows):
            ttk.Label(grid, text=f"{name}  x").grid(row=i, column=0, sticky="w")
            ttk.Label(grid, text="y").grid(row=i, column=2)
            for col, var in ((1, vx), (3, vy)):
                entry = ttk.Entry(grid, textvariable=var, width=5)
                entry.grid(row=i, column=col)
                entry.bind("<Return>", lambda e: self.read_inputs())
            cb = ttk.Combobox(grid, textvariable=vd, values=dirs, state="readonly", width=9)
            cb.grid(row=i, column=4, padx=4)
            cb.bind("<<ComboboxSelected>>", lambda e: self.read_inputs())
        ttk.Label(panel, text="Levé tlačítko myši = start, pravé = cíl", foreground="#666").pack(anchor="w")

        heading("Doba kroku [ms] (10–1000)", 8)
        self.var_delay = tk.IntVar(value=30)
        ttk.Spinbox(panel, from_=10, to=1000, increment=10, textvariable=self.var_delay, width=8).pack(anchor="w")
        self.var_instant = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, text="Bez animace (hned výsledek)", variable=self.var_instant).pack(anchor="w")

        row = ttk.Frame(panel)
        row.pack(fill=tk.X, pady=(8, 0))
        self.btn_run = ttk.Button(row, text="▶ Spustit", command=self.run)
        self.btn_pause = ttk.Button(row, text="⏸ Zastavit", command=self.toggle_pause, state=tk.DISABLED)
        for i, btn in enumerate((self.btn_run, self.btn_pause, ttk.Button(row, text="Vymazat", command=self.clear_search))):
            btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2 if i == 1 else 0)

        self.canvas = tk.Canvas(right, background="#f4f4f4", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", lambda e: self.on_click(e, True))
        self.canvas.bind("<Button-3>", lambda e: self.on_click(e, False))

        legend = ttk.Frame(right)
        legend.pack(fill=tk.X, pady=(4, 0))
        for color, text in ((COLOR_PATH, "start / výsledná cesta"),
                            (COLOR_FWD, "prohledaný prostor (A*, BIDI od startu)"),
                            (COLOR_BWD, "prohledaný prostor (BIDI od cíle)"),
                            (COLOR_GOAL, "cíl")):
            tk.Label(legend, background=color, width=2).pack(side=tk.LEFT, padx=(8, 3))
            ttk.Label(legend, text=text).pack(side=tk.LEFT)

        self.txt_res = tk.Text(right, height=6, wrap=tk.NONE, font=("Consolas", 10))
        self.txt_res.pack(fill=tk.X, pady=(6, 0))

    def load_maze(self):
        idx = self.cb_maze.current()
        if idx < 0:
            return
        self.stop()
        path = self.images[idx]
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            if path not in self.mazes:
                self.mazes[path] = recognize(path)
            self.maze = self.mazes[path]
        except Exception as ex:
            messagebox.showerror("Chyba", f"Bludiště se nepodařilo rozpoznat:\n{ex}")
            return
        finally:
            self.config(cursor="")
        self.set_text(self.txt_info, self.maze.describe())
        self.start = self.goal = self.photo = None
        self.write_inputs()
        self.clear_search()

    def redraw(self):
        cv = self.canvas
        cv.delete("all")
        m = self.maze
        if m is None:
            return
        x0, y0, x1, y1 = m.bbox
        self.pad = max(2, int(0.02 * max(x1 - x0, y1 - y0)))
        w, h = (x1 - x0) + 2 * self.pad, (y1 - y0) + 2 * self.pad
        cw, ch = max(cv.winfo_width(), 50), max(cv.winfo_height(), 50)
        self.scale = min((cw - 10) / w, (ch - 10) / h)
        self.offset = ((cw - w * self.scale) / 2, (ch - h * self.scale) / 2)

        size = (max(1, int(w * self.scale)), max(1, int(h * self.scale)))
        if self.photo is None or self.photo_size != size:
            crop = Image.new("RGB", (w, h), "white")
            crop.paste(m.image, (self.pad - x0, self.pad - y0))
            resample = Image.NEAREST if self.scale >= 2 else Image.LANCZOS
            self.photo = ImageTk.PhotoImage(crop.resize(size, resample))
            self.photo_size = size
        cv.create_image(*self.offset, image=self.photo, anchor="nw")

        if self.var_grid.get():
            self.draw_grid()
        for r, c, side in self.expanded:
            self.draw_square(r, c, COLOR_FWD if side == "F" else COLOR_BWD)
        if self.result and self.result["found"]:
            self.draw_path(self.result["path"])
        self.draw_start_goal()

    def cell_center(self, r, c):
        m = self.maze
        return (self.offset[0] + (m.xs[c] - m.bbox[0] + self.pad) * self.scale,
                self.offset[1] + (m.ys[r] - m.bbox[1] + self.pad) * self.scale)

    def canvas_to_cell(self, x, y):
        m = self.maze
        if m is None:
            return None
        ix = (x - self.offset[0]) / self.scale + m.bbox[0] - self.pad
        iy = (y - self.offset[1]) / self.scale + m.bbox[1] - self.pad
        if not (m.bbox[0] <= ix < m.bbox[2] and m.bbox[1] <= iy < m.bbox[3]):
            return None
        return int(abs(m.ys - iy).argmin()), int(abs(m.xs - ix).argmin())

    def half_size(self, frac=0.36):
        return max(1.0, self.maze.agent_size * self.scale * frac)

    def draw_square(self, r, c, color, frac=0.36, outline=""):
        x, y = self.cell_center(r, c)
        h = self.half_size(frac)
        self.canvas.create_rectangle(x - h, y - h, x + h, y + h, fill=color, outline=outline)

    def draw_arrow(self, r, c, d, size):
        x, y = self.cell_center(r, c)
        dx, dy = DC[d] * size, DR[d] * size
        self.canvas.create_polygon(x + dx, y + dy,
                                   x - dx * 0.6 - dy * 0.75, y - dy * 0.6 + dx * 0.75,
                                   x - dx * 0.6 + dy * 0.75, y - dy * 0.6 - dx * 0.75, fill="white")

    def draw_grid(self):
        m = self.maze
        h = self.half_size(0.18)
        for r in range(m.rows):
            for c in range(m.cols):
                if not m.free[r, c]:
                    self.draw_square(r, c, "#222222", 0.18)
                    continue
                self.draw_square(r, c, "white", 0.18, "#2ca02c")
                x, y = self.cell_center(r, c)
                if m.open_e[r, c]:
                    self.canvas.create_line(x + h, y, self.cell_center(r, c + 1)[0] - h, y, fill="#2ca02c")
                if m.open_s[r, c]:
                    self.canvas.create_line(x, y + h, x, self.cell_center(r + 1, c)[1] - h, fill="#2ca02c")

    def draw_path(self, path):
        points = []
        for r, c, _ in path:
            self.draw_square(r, c, COLOR_PATH)
            points += self.cell_center(r, c)
        if len(points) >= 4:
            self.canvas.create_line(*points, fill="#8a0012", width=max(1, self.half_size(0.12)))

    def draw_start_goal(self):
        if self.start:
            r, c, d = self.start
            self.draw_square(r, c, COLOR_PATH, 0.45)
            self.draw_arrow(r, c, d, self.half_size(0.4))
        if self.goal:
            r, c = self.goal
            x, y = self.cell_center(r, c)
            h = self.half_size(0.45)
            self.canvas.create_oval(x - h, y - h, x + h, y + h, fill=COLOR_GOAL, outline="white", width=2)
            if self.goal_dir() is not None:
                self.draw_arrow(r, c, self.goal_dir(), self.half_size(0.35))

    def goal_dir(self):
        d = self.var_gd.get()
        return DIR_LONG.index(d) if d in DIR_LONG else None

    def write_inputs(self):
        self.var_sx.set(self.start[1] if self.start else "")
        self.var_sy.set(self.start[0] if self.start else "")
        if self.start:
            self.var_sd.set(DIR_LONG[self.start[2]])
        self.var_gx.set(self.goal[1] if self.goal else "")
        self.var_gy.set(self.goal[0] if self.goal else "")

    def read_cell(self, var_x, var_y):
        try:
            x, y = int(var_x.get()), int(var_y.get())
        except ValueError:
            return None
        return (y, x) if self.maze.inside(y, x) else None

    def read_inputs(self):
        if self.maze is None:
            return
        start = self.read_cell(self.var_sx, self.var_sy)
        if start:
            self.start = (*start, DIR_LONG.index(self.var_sd.get()))
        self.goal = self.read_cell(self.var_gx, self.var_gy) or self.goal
        if self.search is None:
            self.redraw()

    def on_click(self, event, is_start):
        cell = self.canvas_to_cell(event.x, event.y)
        if cell and self.search is None:
            if is_start:
                self.start = (*cell, DIR_LONG.index(self.var_sd.get()))
            else:
                self.goal = cell
            self.write_inputs()
            self.clear_search()

    def run(self):
        if self.maze is None:
            return
        self.read_inputs()
        if not self.start or not self.goal:
            messagebox.showinfo("Start a cíl", "Zadejte start (levé tlačítko) i cíl (pravé tlačítko).")
            return
        self.clear_search()
        name = self.cb_algo.get()
        try:
            self.search = ALGORITHMS[name](self.maze, self.start, self.goal, self.goal_dir())
            first = next(self.search)
        except ValueError as ex:
            self.search = None
            messagebox.showwarning("Neplatný stav", str(ex))
            return
        if search.DEBUG_PRINT:
            print(f"\n=== {name}: start {self.start}, cíl {self.goal}, bludiště {self.cb_maze.get()} ===")
        self.btn_run.config(state=tk.DISABLED)
        self.btn_pause.config(state=tk.NORMAL)
        self.handle_event(first)
        if self.var_instant.get():
            while self.search:
                self.handle_event(next(self.search), draw=False)
        else:
            self.next_step()

    def handle_event(self, event, draw=True):
        if event[0] == "done":
            self.result = event[1]
            self.stop()
            self.redraw()
            self.show_result()
            return
        _, (r, c, _), side = event
        self.expanded.append((r, c, side))
        if draw:
            self.draw_square(r, c, COLOR_FWD if side == "F" else COLOR_BWD)
            self.set_text(self.txt_res, f"Probíhá {self.cb_algo.get()}…\nprohledáno stavů: {len(self.expanded)}")

    def next_step(self):
        self.timer = None
        if self.search is None or self.paused:
            return
        self.handle_event(next(self.search))
        if self.search is not None:
            try:
                delay = max(10, min(1000, self.var_delay.get()))
            except tk.TclError:
                delay = 30
            self.timer = self.after(delay, self.next_step)

    def toggle_pause(self):
        if self.search is None:
            return
        self.paused = not self.paused
        self.btn_pause.config(text="▶ Pokračovat" if self.paused else "⏸ Zastavit")
        if not self.paused:
            self.next_step()

    def stop(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        self.search = None
        self.paused = False
        self.btn_pause.config(text="⏸ Zastavit", state=tk.DISABLED)
        self.btn_run.config(state=tk.NORMAL)

    def clear_search(self):
        self.stop()
        self.expanded = []
        self.result = None
        self.set_text(self.txt_res, "")
        self.redraw()

    @staticmethod
    def set_text(widget, text):
        widget.delete("1.0", tk.END)
        widget.insert(tk.END, text)

    def show_result(self):
        res = self.result
        left = [f"Algoritmus:           {res['algorithm']}"]
        if res["found"]:
            left += [f"CENA CESTY:           {res['cost']}",
                     f"Počet akcí (d):       {res['depth']}",
                     f"  kroků / otočení:    {res['steps']} / {res['turns']}",
                     f"Efektivní větvení b*: {res['ebf']:.4f}"]
        else:
            left += ["CESTA NENALEZENA", "(cíl není ze startu dosažitelný)", "", ""]
        right = [f"Prohledáno stavů:   {res['expanded']}",
                 f"Vygenerováno stavů: {res['generated']}",
                 f"Max. velikost OPEN: {res['max_frontier']}",
                 f"Čas výpočtu:        {res['time_ms']:.1f} ms", ""]
        text = "".join(f"{a:<44}{b}\n" for a, b in zip(left, right))
        if res["found"]:
            text += "Akce (F = vpřed, L/R = otočení o 90°, U = o 180°): " + "".join(res["actions"])
        self.set_text(self.txt_res, text)


if __name__ == "__main__":
    App().mainloop()
