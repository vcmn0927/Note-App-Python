"""
note.py — 아이디어가 뻗어 나가는 메모장 (마인드맵 + 자동 연결)
원본: https://github.com/q31r/Note-App-Python (MIT License, Copyright (c) 2023 Qmir)

[원본] 탭 하나에 메모 하나. 제목/내용 저장, 삭제.
[개선]
  화면 전체가 아이디어 지도. 메모 하나 = 점 하나.
  - 가지 추가(Tab)  : 선택한 아이디어에서 새 아이디어가 뻗어 나감 (실선)
  - 숨은 연결       : 직접 잇지 않았어도 내용이 비슷한 아이디어를 앱이 찾아 점선으로 연결   ← 연관성 분석·자동 연결
  - 관련 메모       : 쓰고 있는 내용과 비슷한 메모를 오른쪽 패널에 실시간 추천            ← 자동 추천
  - 주제별 통합     : 비슷한 메모를 주제로 묶고 하나의 통합 메모로 합치기
  - 확대/축소·이동·검색 강조·가운데 정렬·자동 정리
  + 원본 버그 수정: 저장한 메모 수정 불가, 같은 제목 덮어쓰기, 저장 안 한 탭 삭제 시 오류, 한글 저장 깨짐

분석 원리는 relation.py, 마인드맵 배치는 mindmap.py, 저장은 memo_store.py 에 있다.
"""

import tkinter as tk
from tkinter import messagebox, ttk

from memo_store import MemoStore
from mindmap import (bbox, depth_of, is_close_in_tree, parent_map, place_child,
                     radial_layout, root_of, subtree, children_map)
from relation import RelationEngine
from sample_notes import sample_trees

# ---------- 색 ----------
BG = "#12141c"           # 지도 배경
PANEL = "#1b1e2b"        # 오른쪽 패널
PANEL_INPUT = "#252a3b"
TEXT = "#e6e8f0"
MUTED = "#8a90a6"
TREE_EDGE = "#3b4260"
AUTO_EDGE = "#7b6cf6"
HILITE = "#ffb703"
SEARCH_HIT = "#ffd166"
PALETTE = ["#ef476f", "#06d6a0", "#118ab2", "#ffd166", "#9b5de5", "#f78c6b",
           "#00bbf9", "#8ac926", "#f15bb5", "#4cc9f0", "#c77dff", "#ff924c"]
FONT = "Helvetica"


def dark_listbox(parent, height):
    frame = tk.Frame(parent, bg=PANEL)
    listbox = tk.Listbox(frame, height=height, activestyle="none", exportselection=False,
                         bg=PANEL_INPUT, fg=TEXT, selectbackground="#3a4160", selectforeground="white",
                         highlightthickness=0, borderwidth=0)
    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=listbox.yview)
    listbox.config(yscrollcommand=scrollbar.set)
    listbox.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    return frame, listbox


class NoteApp:
    def __init__(self, root):
        self.root = root
        self.store = MemoStore("notes.json")
        self.engine = RelationEngine(self.store.memos)

        self.current_id = None           # 선택한 아이디어
        self.saved_snapshot = ("", "")
        self.after_id = None
        self.related = []

        # 지도 보기 상태: 화면좌표 = 월드좌표 * scale + offset
        self.scale = 1.0
        self.ox, self.oy = 450.0, 320.0
        self.hover_id = None
        self.press = None
        self.item_to_id = {}
        self.search_hits = set()
        self.auto_links = []

        self._build_ui()
        self.ensure_positions()
        self.root.after(80, self.fit_all)
        self.update_panel()

    # =================================================================
    # 화면 구성
    # =================================================================
    def _build_ui(self):
        root = self.root
        root.configure(bg=BG)

        toolbar = tk.Frame(root, bg=PANEL, padx=10, pady=8)
        toolbar.pack(fill="x")
        tk.Label(toolbar, text="아이디어 맵", bg=PANEL, fg=TEXT, font=(FONT, 15, "bold")).pack(side="left", padx=(0, 12))
        for text, command in [("가지 추가 (Tab)", self.add_branch), ("새 아이디어", self.new_root),
                              ("삭제", self.delete_selected)]:
            ttk.Button(toolbar, text=text, command=command).pack(side="left", padx=3)
        ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=8)
        for text, command in [("자동 정리", self.auto_arrange), ("주제별 통합", lambda: TopicWindow(self)),
                              ("예시 불러오기", self.load_samples)]:
            ttk.Button(toolbar, text=text, command=command).pack(side="left", padx=3)

        paned = ttk.PanedWindow(root, orient="horizontal")
        paned.pack(fill="both", expand=True)

        # ---------------- 지도 (캔버스) ----------------
        map_frame = tk.Frame(paned, bg=BG)
        self.canvas = tk.Canvas(map_frame, bg=BG, highlightthickness=0, width=880, height=620)
        self.canvas.pack(fill="both", expand=True)

        # 오른쪽 위에 떠 있는 검색·보기 도구 (이미지의 검색창처럼)
        overlay = tk.Frame(map_frame, bg=PANEL, padx=8, pady=6)
        overlay.place(relx=1.0, x=-12, y=12, anchor="ne")
        row1 = tk.Frame(overlay, bg=PANEL)
        row1.pack(fill="x")
        tk.Label(row1, text="찾기", bg=PANEL, fg=MUTED).pack(side="left")
        self.search_entry = tk.Entry(row1, width=16, bg=PANEL_INPUT, fg=TEXT, insertbackground=TEXT,
                                     relief="flat", highlightthickness=0)
        self.search_entry.pack(side="left", padx=4)
        self.search_count = tk.Label(row1, text="", bg=PANEL, fg=MUTED, width=5)
        self.search_count.pack(side="left")
        row2 = tk.Frame(overlay, bg=PANEL)
        row2.pack(fill="x", pady=(6, 0))
        ttk.Button(row2, text="Centered", command=self.center_selected).pack(side="left")
        ttk.Button(row2, text="전체", width=4, command=self.fit_all).pack(side="left", padx=2)
        ttk.Button(row2, text="+", width=2, command=lambda: self.zoom_center(1.2)).pack(side="left")
        ttk.Button(row2, text="−", width=2, command=lambda: self.zoom_center(1 / 1.2)).pack(side="left")
        row3 = tk.Frame(overlay, bg=PANEL)
        row3.pack(fill="x", pady=(6, 0))
        self.show_auto = tk.BooleanVar(value=True)
        tk.Checkbutton(row3, text="숨은 연결 (점선)", variable=self.show_auto, command=self.draw,
                       bg=PANEL, fg=TEXT, selectcolor=PANEL_INPUT, activebackground=PANEL,
                       activeforeground=TEXT).pack(side="left")
        self.threshold = tk.Scale(row3, from_=0.05, to=0.40, resolution=0.01, orient="horizontal", length=110,
                                  showvalue=True, bg=PANEL, fg=MUTED, troughcolor=PANEL_INPUT,
                                  highlightthickness=0)
        self.threshold.set(0.15)
        self.threshold.pack(side="left")

        self.status = tk.Label(map_frame, text="", bg=BG, fg=MUTED, anchor="w", padx=10, pady=5)
        self.status.pack(fill="x", side="bottom")

        # ---------------- 오른쪽 패널 ----------------
        panel = tk.Frame(paned, bg=PANEL, padx=12, pady=10)
        self.path_label = tk.Label(panel, text="", bg=PANEL, fg=MUTED, anchor="w", justify="left", wraplength=300)
        self.path_label.pack(fill="x")
        self.title_entry = tk.Entry(panel, bg=PANEL_INPUT, fg=TEXT, insertbackground=TEXT, relief="flat",
                                    font=(FONT, 15, "bold"), highlightthickness=0)
        self.title_entry.pack(fill="x", pady=(4, 8), ipady=4)
        self.content_text = tk.Text(panel, wrap="word", height=10, undo=True, bg=PANEL_INPUT, fg=TEXT,
                                    insertbackground=TEXT, relief="flat", padx=8, pady=8, highlightthickness=0)
        self.content_text.pack(fill="both", expand=True)
        self.save_label = tk.Label(panel, text="", bg=PANEL, fg=MUTED, anchor="e")
        self.save_label.pack(fill="x", pady=(2, 8))

        tk.Label(panel, text="관련 메모", bg=PANEL, fg=TEXT, font=(FONT, 14, "bold"), anchor="w").pack(fill="x")
        tk.Label(panel, text="쓰는 내용과 비슷한 메모를 검색 없이 찾아요.  ✦ = 다른 가지에 있는 메모",
                 bg=PANEL, fg=MUTED, anchor="w", justify="left", wraplength=300).pack(fill="x")
        frame, self.related_list = dark_listbox(panel, height=7)
        frame.pack(fill="both", expand=True, pady=4)
        self.reason_label = tk.Label(panel, text="", bg=PANEL, fg=TEXT, anchor="w", justify="left", wraplength=300)
        self.reason_label.pack(fill="x")

        paned.add(map_frame, weight=3)
        paned.add(panel, weight=1)

        # ---------------- 이벤트 ----------------
        c = self.canvas
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<Double-Button-1>", self.on_double)
        c.bind("<Motion>", self.on_motion)
        c.bind("<MouseWheel>", self.on_wheel)                                   # Windows, Mac
        c.bind("<Button-4>", lambda e: self.zoom_at(e.x, e.y, 1.1))             # Linux
        c.bind("<Button-5>", lambda e: self.zoom_at(e.x, e.y, 1 / 1.1))
        c.bind("<Tab>", lambda e: (self.add_branch(), "break")[1])
        c.bind("<Configure>", lambda e: self.draw())

        self.title_entry.bind("<KeyRelease>", self.on_edit)
        self.title_entry.bind("<Return>", lambda e: (self.save_now(), self.canvas.focus_set()))
        self.content_text.bind("<KeyRelease>", self.on_edit)
        self.search_entry.bind("<KeyRelease>", self.on_search)
        self.search_entry.bind("<Return>", lambda e: self.center_first_hit())
        self.related_list.bind("<<ListboxSelect>>", self.on_related_select)
        self.related_list.bind("<Double-Button-1>", lambda e: self.open_related())
        self.threshold.config(command=lambda v: self.draw())
        for mod in ("Command", "Control"):
            root.bind(f"<{mod}-s>", lambda e: self.save_now())
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # =================================================================
    # 좌표 변환 / 보기
    # =================================================================
    def to_screen(self, x, y):
        return x * self.scale + self.ox, y * self.scale + self.oy

    def to_world(self, sx, sy):
        return (sx - self.ox) / self.scale, (sy - self.oy) / self.scale

    def canvas_size(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (w, h) if w > 50 and h > 50 else (880, 620)

    def positions(self):
        return {m["id"]: (m["x"], m["y"]) for m in self.store.memos if m["x"] is not None}

    def ensure_positions(self):
        """위치가 없는 메모(원본에서 옮겨 온 메모, 예시 메모 등)에 자리를 정해 준다."""
        missing = [m for m in self.store.memos if m["x"] is None or m["y"] is None]
        if not missing:
            return
        if len(missing) == len(self.store.memos):
            self.store.set_positions(radial_layout(self.store.memos))
            return
        parents = parent_map(self.store.memos)
        pos = self.positions()
        for memo in missing:
            if memo["parent"] in pos:
                pos[memo["id"]] = place_child(memo["parent"], pos, parents)
            else:
                x0, y0, x1, y1 = bbox(pos)
                pos[memo["id"]] = (x1 + 220, (y0 + y1) / 2)
        self.store.set_positions(pos)

    def zoom_at(self, sx, sy, factor):
        new_scale = min(3.0, max(0.2, self.scale * factor))
        wx, wy = self.to_world(sx, sy)
        self.scale = new_scale
        self.ox, self.oy = sx - wx * new_scale, sy - wy * new_scale
        self.draw()

    def zoom_center(self, factor):
        w, h = self.canvas_size()
        self.zoom_at(w / 2, h / 2, factor)

    def on_wheel(self, event):
        self.zoom_at(event.x, event.y, 1.1 if event.delta > 0 else 1 / 1.1)

    def fit_all(self):
        pos = self.positions()
        w, h = self.canvas_size()
        if not pos:
            self.scale, self.ox, self.oy = 1.0, w / 2, h / 2
            self.draw()
            return
        x0, y0, x1, y1 = bbox(pos)
        bw, bh = max(x1 - x0, 1), max(y1 - y0, 1)
        self.scale = max(0.2, min(1.3, (w - 140) / bw, (h - 140) / bh))
        self.ox = w / 2 - (x0 + x1) / 2 * self.scale
        self.oy = h / 2 - (y0 + y1) / 2 * self.scale
        self.draw()

    def center_on(self, memo_id):
        memo = self.store.get(memo_id)
        if not memo or memo["x"] is None:
            return
        w, h = self.canvas_size()
        self.scale = max(self.scale, 0.8)
        self.ox = w / 2 - memo["x"] * self.scale
        self.oy = h / 2 - memo["y"] * self.scale
        self.draw()

    def center_selected(self):
        if self.current_id:
            self.center_on(self.current_id)
        else:
            self.fit_all()

    # =================================================================
    # 그리기
    # =================================================================
    def draw(self):
        c = self.canvas
        c.delete("all")
        self.item_to_id = {}
        memos = self.store.memos
        if not memos:
            w, h = self.canvas_size()
            c.create_text(w / 2, h / 2, fill=MUTED, font=(FONT, 14),
                          text="빈 곳을 더블클릭해서 첫 아이디어를 만들어 보세요.\n"
                               "(또는 위의 '예시 불러오기')")
            self.status.config(text="")
            return

        parents = parent_map(memos)
        roots = [m["id"] for m in sorted(memos, key=lambda m: m["created"]) if parents[m["id"]] is None]
        color_of_root = {r: PALETTE[i % len(PALETTE)] for i, r in enumerate(roots)}
        depth = {m["id"]: depth_of(m["id"], parents) for m in memos}
        color = {m["id"]: color_of_root[root_of(m["id"], parents)] for m in memos}
        pos = {m["id"]: self.to_screen(m["x"], m["y"]) for m in memos}

        # 숨은 연결: 비슷하지만 가지로 직접 이어지지 않은 쌍
        self.auto_links = []
        if self.show_auto.get():
            self.auto_links = [(a, b, s) for a, b, s in self.engine.links(float(self.threshold.get()))
                               if not is_close_in_tree(a, b, parents)]

        focus = self.hover_id or self.current_id
        neighbors = set()
        if focus:
            neighbors |= {m["id"] for m in memos if m["parent"] == focus}
            if parents.get(focus):
                neighbors.add(parents[focus])
            neighbors |= {b if a == focus else a for a, b, _ in self.auto_links if focus in (a, b)}

        # 1) 가지 (실선)
        for m in memos:
            if m["parent"]:
                (x1, y1), (x2, y2) = pos[m["parent"]], pos[m["id"]]
                lit = focus in (m["id"], m["parent"])
                c.create_line(x1, y1, x2, y2, fill=HILITE if lit else TREE_EDGE,
                              width=max(1.0, (2.5 if lit else 1.6) * min(self.scale, 1.5)))
        # 2) 숨은 연결 (점선)
        for a, b, s in self.auto_links:
            (x1, y1), (x2, y2) = pos[a], pos[b]
            lit = focus in (a, b)
            c.create_line(x1, y1, x2, y2, fill=HILITE if lit else AUTO_EDGE, dash=(5, 4),
                          width=1 + s * 5 if lit else 1 + s * 3)
        # 3) 점과 이름
        label_size = int(min(14, max(9, 11 * self.scale)))
        for m in memos:
            mid = m["id"]
            x, y = pos[mid]
            r = {0: 15, 1: 10}.get(depth[mid], 7) * min(max(self.scale, 0.5), 1.6)
            if mid == self.current_id:
                outline, width = "white", 3
            elif mid in self.search_hits:
                outline, width = SEARCH_HIT, 3
            elif mid == self.hover_id:
                outline, width = HILITE, 2
            else:
                outline, width = BG, 1
            oval = c.create_oval(x - r, y - r, x + r, y + r, fill=color[mid], outline=outline, width=width)
            self.item_to_id[oval] = mid
            show_label = (self.scale >= 0.7 or depth[mid] == 0 or (depth[mid] == 1 and self.scale >= 0.35)
                          or mid == focus or mid in neighbors or mid in self.search_hits)
            if show_label:
                title = m["title"] if len(m["title"]) <= 14 else m["title"][:13] + "…"
                bold = "bold" if depth[mid] == 0 else "normal"
                fill = TEXT if (not focus or mid == focus or mid in neighbors) else MUTED
                text = c.create_text(x, y + r + 4, text=title, anchor="n", fill=fill,
                                     font=(FONT, label_size + (2 if depth[mid] == 0 else 0), bold))
                self.item_to_id[text] = mid

        info = f"아이디어 {len(memos)}개 · 가지 {sum(1 for m in memos if m['parent'])}개 · 숨은 연결 {len(self.auto_links)}개"
        if self.hover_id:
            memo = self.store.get(self.hover_id)
            hidden = [self.store.get(b if a == self.hover_id else a)["title"]
                      for a, b, _ in self.auto_links if self.hover_id in (a, b)]
            info = f"■ {memo['title']}" + (f"   ✦ 숨은 연결: {', '.join(hidden)}" if hidden else "")
        self.status.config(text=info + "     |  휠: 확대/축소 · 빈 곳 끌기: 이동 · 점 끌기: 가지째 이동 · 빈 곳 더블클릭: 새 아이디어")

    # =================================================================
    # 마우스
    # =================================================================
    def id_at_cursor(self):
        items = self.canvas.find_withtag("current")
        return self.item_to_id.get(items[0]) if items else None

    def on_motion(self, event):
        if self.press:
            return
        memo_id = self.id_at_cursor()
        if memo_id != self.hover_id:
            self.hover_id = memo_id
            self.draw()

    def on_press(self, event):
        self.canvas.focus_set()
        memo_id = self.id_at_cursor()
        self.press = {"id": memo_id, "x": event.x, "y": event.y, "moved": False}
        if memo_id:
            kids = children_map(self.store.memos)
            self.press["group"] = subtree(memo_id, kids)     # 점을 끌면 그 아래 가지도 같이 이동

    def on_drag(self, event):
        p = self.press
        if not p:
            return
        dx, dy = event.x - p["x"], event.y - p["y"]
        if not p["moved"] and abs(dx) + abs(dy) < 3:
            return
        p.update(x=event.x, y=event.y, moved=True)
        if p["id"]:
            for mid in p["group"]:
                memo = self.store.get(mid)
                memo["x"] += dx / self.scale
                memo["y"] += dy / self.scale
        else:
            self.ox += dx
            self.oy += dy
        self.draw()

    def on_release(self, event):
        p, self.press = self.press, None
        if not p:
            return
        if p["id"] and p["moved"]:
            self.store.set_positions({mid: (self.store.get(mid)["x"], self.store.get(mid)["y"])
                                      for mid in p["group"]})
        elif p["id"]:
            self.select(p["id"])

    def on_double(self, event):
        memo_id = self.id_at_cursor()
        if memo_id:
            self.select(memo_id)
            self.title_entry.focus_set()
        else:
            self.new_root(at=self.to_world(event.x, event.y))

    # =================================================================
    # 선택 / 편집 (자동 저장)
    # =================================================================
    def get_fields(self):
        return self.title_entry.get().strip(), self.content_text.get("1.0", "end-1c").strip()

    def set_fields(self, title, content):
        self.title_entry.delete(0, tk.END)
        self.title_entry.insert(0, title)
        self.content_text.delete("1.0", tk.END)
        self.content_text.insert("1.0", content)
        self.content_text.edit_reset()
        self.saved_snapshot = (title.strip(), content.strip())

    def select(self, memo_id):
        if memo_id == self.current_id:
            return
        self.save_now()
        self.current_id = memo_id
        self.update_panel()
        self.draw()

    def update_panel(self):
        memo = self.store.get(self.current_id) if self.current_id else None
        state = "normal" if memo else "disabled"
        self.title_entry.config(state="normal")
        self.content_text.config(state="normal")
        if memo:
            self.set_fields(memo["title"], memo["content"])
            parents = parent_map(self.store.memos)
            path, node = [], parents.get(memo["id"])
            while node:
                path.append(self.store.get(node)["title"])
                node = parents.get(node)
            self.path_label.config(text=" › ".join(reversed(path)) + (" ›" if path else "중심 아이디어"))
            self.save_label.config(text=f"마지막 수정 {memo['updated']}")
        else:
            self.set_fields("", "")
            self.path_label.config(text="점을 클릭하면 여기서 내용을 쓸 수 있어요.")
            self.save_label.config(text="")
        self.title_entry.config(state=state)
        self.content_text.config(state=state)
        self.update_related()

    def on_edit(self, event=None):
        if not self.current_id:
            return
        self.save_label.config(text="입력 중…")
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(600, self.save_now)   # 타자를 멈추면 자동 저장

    def save_now(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        if not self.current_id or self.get_fields() == self.saved_snapshot:
            return
        title, content = self.get_fields()
        try:
            memo = self.store.update(self.current_id, title, content)
        except (ValueError, KeyError):
            return                                   # 제목·내용을 모두 지우면 저장하지 않음
        self.saved_snapshot = (memo["title"], memo["content"])
        self.save_label.config(text=f"자동 저장됨 · {memo['updated']}")
        self.refresh_analysis()

    def refresh_analysis(self):
        """메모가 바뀌면 다시 분석하고 지도와 관련 메모를 갱신"""
        self.engine = RelationEngine(self.store.memos)
        self.update_related()
        self.draw()

    # alias: 주제 창에서 사용
    def after_data_change(self):
        self.ensure_positions()
        self.refresh_analysis()

    # =================================================================
    # 가지 추가 / 새 아이디어 / 삭제 / 정리
    # =================================================================
    def add_branch(self):
        if not self.current_id:
            self.new_root()
            return
        self.save_now()
        x, y = place_child(self.current_id, self.positions(), parent_map(self.store.memos))
        memo = self.store.add("새 아이디어", "", parent=self.current_id, x=x, y=y)
        self._start_editing(memo["id"])

    def new_root(self, at=None):
        self.save_now()
        if at is None:
            w, h = self.canvas_size()
            at = self.to_world(w / 2, h / 2)
            pos = self.positions()
            if pos:                                    # 화면 가운데가 비어 있지 않으면 옆으로
                x0, y0, x1, y1 = bbox(pos)
                at = (x1 + 220, (y0 + y1) / 2)
        memo = self.store.add("새 아이디어", "", x=at[0], y=at[1])
        self._start_editing(memo["id"])
        self.center_on(memo["id"])

    def _start_editing(self, memo_id):
        self.current_id = memo_id
        self.refresh_analysis()
        self.update_panel()
        self.title_entry.focus_set()
        self.title_entry.select_range(0, tk.END)       # 바로 타자를 치면 제목이 바뀌도록

    def delete_selected(self):
        if not self.current_id:
            messagebox.showinfo("Info", "삭제할 아이디어를 먼저 클릭하세요.")
            return
        memo = self.store.get(self.current_id)
        kids = len(self.store.children(self.current_id))
        extra = f"\n아래 가지 {kids}개는 위쪽 아이디어에 다시 이어 붙여요." if kids else ""
        if not messagebox.askyesno("Delete", f"'{memo['title']}'을(를) 삭제할까요?{extra}"):
            return
        parent = memo["parent"]
        self.store.delete(self.current_id)
        self.current_id = parent
        self.saved_snapshot = ("", "")
        self.engine = RelationEngine(self.store.memos)   # 분석을 먼저 갱신해야 지운 메모가 추천에 안 나옴
        self.update_panel()
        self.draw()

    def auto_arrange(self):
        if not self.store.memos:
            return
        if not messagebox.askyesno("자동 정리", "모든 아이디어를 중심에서 바깥으로 퍼지도록 다시 배치할까요?"):
            return
        self.store.set_positions(radial_layout(self.store.memos))
        self.fit_all()

    def load_samples(self):
        if not messagebox.askyesno("예시 불러오기",
                                   "예시 마인드맵 6개(뮤지컬·여행·운동·동아리·알바·독서)를 추가할까요?"):
            return
        self.save_now()
        added = []
        for tree in sample_trees():
            added += self.store.add_tree(tree)
        # 예시 나무만 따로 배치해서, 기존 아이디어 오른쪽에 놓는다
        layout = radial_layout(added)
        existing = {m["id"]: (m["x"], m["y"]) for m in self.store.memos
                    if m["x"] is not None and m["id"] not in layout}
        shift_x = 0.0
        if existing:
            lx0, _, _, _ = bbox(layout)
            _, _, ex1, _ = bbox(existing)
            shift_x = ex1 - lx0 + 300
        self.store.set_positions({i: (x + shift_x, y) for i, (x, y) in layout.items()})
        self.refresh_analysis()
        self.fit_all()

    # =================================================================
    # 찾기
    # =================================================================
    def on_search(self, event=None):
        query = self.search_entry.get().strip().lower()
        self.search_hits = {m["id"] for m in self.store.memos
                            if query and (query in m["title"].lower() or query in m["content"].lower())}
        self.search_count.config(text=f"{len(self.search_hits)}개" if query else "")
        self.draw()

    def center_first_hit(self):
        if self.search_hits:
            first = sorted(self.search_hits, key=lambda i: self.store.get(i)["title"])[0]
            self.select(first)
            self.center_on(first)

    # =================================================================
    # 관련 메모 (실시간 추천)
    # =================================================================
    def update_related(self):
        self.related_list.delete(0, tk.END)
        self.reason_label.config(text="")
        self.related = []
        if not self.current_id:
            self.related_list.insert(tk.END, "(아이디어를 선택하면 나타나요)")
            return
        title, content = self.get_fields()
        text = (title + " ") * 2 + content
        parents = parent_map(self.store.memos)
        my_root = root_of(self.current_id, parents)
        self.related = [r for r in self.engine.recommend(text, exclude_id=self.current_id)
                        if self.store.get(r[0])]
        if not self.related:
            self.related_list.insert(tk.END, "(아직 관련 메모가 없어요)")
        for memo_id, score, _ in self.related:
            mark = " ✦" if root_of(memo_id, parents) != my_root else ""
            self.related_list.insert(tk.END, f"{round(score * 100):>3}%  {self.store.get(memo_id)['title']}{mark}")

    def selected_related(self):
        selection = self.related_list.curselection()
        if not selection or not self.related:
            return None
        return self.related[selection[0]]

    def on_related_select(self, event=None):
        item = self.selected_related()
        if not item:
            return
        memo_id, score, keywords = item
        memo = self.store.get(memo_id)
        preview = memo["content"].replace("\n", " ")
        preview = preview[:60] + ("…" if len(preview) > 60 else "")
        self.reason_label.config(text=f"공통 키워드: {', '.join(keywords) or '-'}\n{preview}\n(더블클릭하면 이동)")
        self.hover_id = memo_id                # 지도에서 위치를 강조
        self.draw()

    def open_related(self):
        item = self.selected_related()
        if item:
            self.open_memo_from_elsewhere(item[0])

    def open_memo_from_elsewhere(self, memo_id):
        if self.store.get(memo_id):
            self.hover_id = None
            self.select(memo_id)
            self.center_on(memo_id)
            self.root.lift()

    def on_close(self):
        self.save_now()
        self.root.destroy()


# =====================================================================
# 주제별 통합 창
# =====================================================================
class TopicWindow:
    def __init__(self, app):
        app.save_now()
        self.app = app
        self.groups = []
        self.memo_ids = []

        win = self.win = tk.Toplevel(app.root)
        win.title("주제별 통합")
        win.geometry("900x580")

        top = ttk.Frame(win, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="주제별 통합", font=(FONT, 15, "bold")).pack(side="left")
        ttk.Label(top, text="   가지와 상관없이 내용이 비슷한 메모를 묶었어요. 묶는 기준:").pack(side="left")
        self.scale = tk.Scale(top, from_=0.01, to=0.15, resolution=0.01, orient="horizontal", length=160)
        self.scale.set(0.03)
        self.scale.pack(side="left")

        paned = ttk.PanedWindow(win, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=10, pady=(0, 5))
        left = ttk.Frame(paned, padding=5)
        ttk.Label(left, text="주제").pack(anchor="w")
        self.topic_list = tk.Listbox(left, height=10, exportselection=False, activestyle="none")
        self.topic_list.pack(fill="both", expand=True)
        ttk.Label(left, text="이 주제의 메모 (더블클릭하면 지도에서 보기)").pack(anchor="w", pady=(8, 0))
        self.member_list = tk.Listbox(left, height=8, exportselection=False, activestyle="none")
        self.member_list.pack(fill="both", expand=True)
        right = ttk.Frame(paned, padding=5)
        ttk.Label(right, text="통합 미리보기").pack(anchor="w")
        self.merged_text = tk.Text(right, wrap="word", padx=8, pady=8, state="disabled")
        self.merged_text.pack(fill="both", expand=True)
        paned.add(left, weight=2)
        paned.add(right, weight=3)

        bottom = ttk.Frame(win, padding=(10, 0, 10, 10))
        bottom.pack(fill="x")
        ttk.Button(bottom, text="통합 메모로 저장", command=self.save_merged).pack(side="right")

        self.topic_list.bind("<<ListboxSelect>>", lambda e: self.show_topic())
        self.member_list.bind("<Double-Button-1>", lambda e: self.open_member())
        self.refresh()
        self.scale.config(command=lambda value: self.refresh())

    def refresh(self):
        self.engine = self.app.engine
        self.groups = self.engine.topics(float(self.scale.get()))
        self.topic_list.delete(0, tk.END)
        if not self.groups:
            self.topic_list.insert(tk.END, "(메모가 없어요)")
        for i, group in enumerate(self.groups):
            name = "기타 (혼자 남은 메모)" if group.get("others") else " · ".join(group["keywords"])
            self.topic_list.insert(tk.END, f"{name}   ({len(group['ids'])}개)")
        self.member_list.delete(0, tk.END)
        self.set_merged("")
        if self.groups:
            self.topic_list.selection_set(0)
            self.show_topic()

    def selected_group(self):
        selection = self.topic_list.curselection()
        if not selection or not self.groups:
            return None
        return self.groups[selection[0]]

    def show_topic(self):
        group = self.selected_group()
        if not group:
            return
        self.memo_ids = list(group["ids"])
        self.member_list.delete(0, tk.END)
        for memo_id in self.memo_ids:
            self.member_list.insert(tk.END, self.engine.memos[memo_id]["title"])
        self.set_merged(self.engine.merge_text(self.memo_ids))

    def set_merged(self, text):
        self.merged_text.config(state="normal")
        self.merged_text.delete("1.0", tk.END)
        self.merged_text.insert("1.0", text)
        self.merged_text.config(state="disabled")

    def open_member(self):
        selection = self.member_list.curselection()
        if selection:
            self.app.open_memo_from_elsewhere(self.memo_ids[selection[0]])

    def save_merged(self):
        group = self.selected_group()
        if not group or group.get("others"):
            messagebox.showinfo("Info", "통합할 주제를 선택하세요. ('기타'는 통합할 수 없어요)", parent=self.win)
            return
        title = "[통합] " + " · ".join(group["keywords"])
        if not messagebox.askyesno("통합 메모", f"'{title}' 아이디어를 새로 만들까요?\n(원래 메모는 그대로 남아요)",
                                   parent=self.win):
            return
        memo = self.app.store.add(title, self.engine.merge_text(group["ids"]))   # 위치는 지도 오른쪽 빈 곳
        self.app.after_data_change()
        messagebox.showinfo("Saved", "통합 메모를 만들었어요. 지도에서 보여 드릴게요.", parent=self.win)
        self.refresh()
        self.app.open_memo_from_elsewhere(memo["id"])


def main():
    root = tk.Tk()
    root.title("Note App — 아이디어가 뻗어 나가는 메모장")
    root.geometry("1280x760")
    try:
        from ttkbootstrap import Style      # 원본과 같은 테마 라이브러리 (설치되어 있을 때만)
        Style(theme="darkly")
    except Exception:
        pass
    NoteApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
