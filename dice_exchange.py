"""Dice Exchange. Launch the desktop simulator with python dice_exchange.py."""

import csv
import random
import tkinter as tk
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk

from engine import draw_round, settle
from research import exact_metrics


SESSION_ROUNDS = 8
LAB_ROUNDS = 2000
LAB_SEED = 417
PAPER, WHITE = "#f6f5ee", "#fffef8"
INK, MUTED, BORDER = "#182e25", "#4f655b", "#bfc9bf"
FOREST, MINT, PALE = "#164936", "#d1ebae", "#e5eddf"
ORANGE, PLUM = "#a44112", "#725387"
FONTS = ("Inter", "Instrument Sans", "Roboto", "Segoe UI", "Arial")


def compare_quotes(informed_share, seed=LAB_SEED, rounds=LAB_ROUNDS):
    """Compare all three widths on the same sequence of dice and traders."""
    rng = random.Random(seed)
    deals = [draw_round(rng, informed_share) for _ in range(rounds)]
    rows = []
    for width in (1, 2, 3):
        trades = points = 0
        for deal in deals:
            action, earned = settle(deal, deal.fair_value - width, deal.fair_value + width)
            trades += action != "pass"
            points += earned
        rows.append((width, trades, points))
    return rows


@dataclass(frozen=True)
class JournalEntry:
    session: int
    round: int
    public_die: int
    first_hidden_die: int
    second_hidden_die: int
    final_total: int
    informed: bool
    trader_value: float
    bid: int
    ask: int
    trader_action: str
    maker_points: int
    cumulative_points: int
    benchmark_bid: int
    benchmark_ask: int
    benchmark_trader_action: str
    benchmark_points: int
    cumulative_benchmark_points: int


def write_journal(path, entries):
    with open(path, "w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[field.name for field in fields(JournalEntry)])
        writer.writeheader()
        writer.writerows(asdict(entry) for entry in entries)


class ScrollPage(tk.Frame):
    """Give smaller screens access to the entire tab at their native text size."""

    def __init__(self, parent):
        super().__init__(parent, bg=PAPER)
        self.canvas = tk.Canvas(self, bg=PAPER, highlightthickness=0, takefocus=False)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.body = tk.Frame(self.canvas, bg=PAPER, padx=20, pady=12)
        self.window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.bind("<Configure>", self.fit)
        self.body.bind("<Configure>", self.fit)
        self.bind("<Map>", lambda _event: self.after_idle(self.fit))

    def fit(self, _event=None):
        width = self.canvas.winfo_width()
        if width <= 1:
            return
        self.canvas.itemconfigure(self.window, width=width)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        if self.body.winfo_reqheight() > self.canvas.winfo_height():
            self.bar.grid(row=0, column=1, sticky="ns")
        else:
            self.bar.grid_remove()
            self.canvas.yview_moveto(0)

    def scroll_to_focus(self, widget):
        """Make a keyboard-focused control visible inside a short viewport."""
        height = self.canvas.winfo_height()
        top = widget.winfo_rooty() - self.body.winfo_rooty()
        view_top = self.canvas.canvasy(0)
        bottom = top + widget.winfo_height()
        if bottom > view_top + height:
            self.canvas.yview_moveto((bottom - height + 4) / max(1, self.body.winfo_height()))
        elif top < view_top:
            self.canvas.yview_moveto(max(0, top - 4) / max(1, self.body.winfo_height()))


DIE_PIPS = {
    1: ((1, 1),),
    2: ((0, 0), (2, 2)),
    3: ((0, 0), (1, 1), (2, 2)),
    4: ((0, 0), (2, 0), (0, 2), (2, 2)),
    5: ((0, 0), (2, 0), (1, 1), (0, 2), (2, 2)),
    6: ((0, 0), (2, 0), (0, 1), (2, 1), (0, 2), (2, 2)),
}


def show_die(canvas, value, font, public=False):
    canvas.delete("all")
    if value is None:
        canvas.create_rectangle(3, 3, 57, 57, fill=FOREST, outline="#96ac9e", dash=(3, 3))
        canvas.create_text(30, 30, text="?", fill="#d9e8db", font=(font, 20))
        return
    canvas.create_rectangle(3, 3, 57, 57, fill=MINT if public else WHITE, outline="")
    for col, row in DIE_PIPS[value]:
        x, y = 16 + col * 14, 16 + row * 14
        canvas.create_oval(x - 3.6, y - 3.6, x + 3.6, y + 3.6, fill=INK, outline="")


class DiceExchange:
    def __init__(self, root, rng=None):
        self.root = root
        self.rng = random.Random() if rng is None else rng
        self.sessions = []
        self.root.title("Dice Exchange")
        self.root.configure(bg=PAPER)
        families = set(tkfont.families(root))
        self.font = next((font for font in FONTS if font in families), "TkDefaultFont")
        self.configure_styles()

        banner = tk.Frame(root, bg=INK, padx=20, pady=12)
        banner.pack(fill="x")
        self.label(banner, "Dice Exchange", 22, True, WHITE).pack(side="left")
        self.button(banner, "How to play", self.show_rules, secondary=True).pack(side="right")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True)
        self.tabs.enable_traversal()
        self.pages = [ScrollPage(self.tabs) for _ in range(3)]
        for page, title in zip(self.pages, ("Trading desk", "Strategy lab", "Session journal")):
            self.tabs.add(page, text=title)
        self.desk, self.lab, self.journal = (page.body for page in self.pages)
        self.make_desk()
        self.make_lab()
        self.make_journal()
        self.new_session()
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind(sequence, self.wheel, add="+")
        self.root.bind("<FocusIn>", self.focus_changed, add="+")

    def configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TNotebook", background=INK, borderwidth=0)
        style.configure("TNotebook.Tab", font=(self.font, 10, "bold"), padding=(16, 8),
                        background=INK, foreground="#d1dcd1", borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", PAPER), ("active", FOREST)],
                  foreground=[("selected", INK), ("active", WHITE)])
        style.configure("Treeview", font=(self.font, 10), rowheight=29, fieldbackground=WHITE,
                        background=WHITE, foreground=INK, borderwidth=0)
        style.map("Treeview", background=[("selected", FOREST)], foreground=[("selected", WHITE)])
        style.configure("Treeview.Heading", font=(self.font, 9, "bold"), background=PALE,
                        foreground=INK, relief="flat")

    def label(self, parent, text="", size=10, bold=False, color=INK, **kwargs):
        return tk.Label(parent, text=text, font=(self.font, size, "bold" if bold else "normal"),
                        bg=parent["bg"], fg=color, anchor="w", justify="left", **kwargs)

    def paragraph(self, parent, text="", color=MUTED, size=10):
        label = self.label(parent, text, size, color=color, wraplength=450)
        label.pack(fill="x", anchor="w")
        label.bind("<Configure>", lambda event: label.configure(wraplength=max(100, event.width - 4)))
        return label

    def button(self, parent, text, command, secondary=False):
        return tk.Button(parent, text=text, command=command, font=(self.font, 10, "bold"),
                         bg=PALE if secondary else FOREST, fg=INK if secondary else WHITE,
                         activebackground=MINT, activeforeground=INK, highlightcolor=ORANGE,
                         relief="flat", padx=12, pady=5, cursor="hand2")

    def page_for(self, widget):
        for page in self.pages:
            if str(widget).startswith(str(page.body) + "."):
                return page
        return None

    def wheel(self, event):
        page = self.page_for(event.widget)
        if page is None or not page.bar.winfo_ismapped() or isinstance(event.widget, ttk.Treeview):
            return
        if event.num in (4, 5):
            direction = -1 if event.num == 4 else 1
        else:
            direction = -1 if event.delta > 0 else 1
        page.canvas.yview_scroll(direction * 2, "units")

    def focus_changed(self, event):
        page = self.page_for(event.widget)
        if page and page.bar.winfo_ismapped() and event.widget.winfo_ismapped():
            page.scroll_to_focus(event.widget)

    def show_rules(self):
        messagebox.showinfo(
            "How to play",
            "You make a market in the final sum of three fair dice. One die is public. "
            "Before a trade, each unseen die averages 3.5.\n\n"
            "Your bid is what you’ll pay. Your ask is what you’ll accept. If the trader’s "
            "personal value is below your bid, they sell to you at the bid. If it’s above your "
            "ask, they buy at the ask. Otherwise they pass, including on a tie.\n\n"
            "Informed traders see the first hidden die. Casual traders add an equally likely "
            "whole-number preference from −4 to +4 to the public estimate. Each round has "
            "a 25% chance of an informed trader.\n\n"
            "If you buy, you earn total minus bid. If you sell, you earn ask minus total. "
            "A pass earns 0. All scores are play points.", parent=self.root)

    def make_desk(self):
        strip = tk.Frame(self.desk, bg=PAPER)
        strip.pack(fill="x", pady=(0, 4))
        self.round_label = self.label(strip, size=16, bold=True)
        self.round_label.pack(side="left")
        self.score_label = self.label(strip, size=14, bold=True)
        self.score_label.pack(side="right")
        self.paragraph(self.desk, "Quote the sum of three dice before the trader chooses a side.")

        board = tk.Frame(self.desk, bg=FOREST, padx=14, pady=10)
        board.pack(fill="x", pady=(10, 8))
        self.dice = []
        for col, title in enumerate(("PUBLIC", "HIDDEN 1", "HIDDEN 2")):
            cell = tk.Frame(board, bg=FOREST)
            cell.grid(row=0, column=col, padx=(0, 12))
            canvas = tk.Canvas(cell, width=60, height=60, bg=FOREST, highlightthickness=0)
            canvas.pack()
            self.label(cell, title, 8, True, "#d9e8db").pack()
            self.dice.append(canvas)
        board.columnconfigure(3, weight=1)
        self.value_label = self.label(board, size=12, bold=True, color=WHITE)
        self.value_label.grid(row=0, column=3, padx=4, sticky="e")

        quotes = tk.Frame(self.desk, bg=PAPER)
        quotes.pack(fill="x", pady=(0, 9))
        self.bid, self.ask = tk.StringVar(), tk.StringVar()
        self.entries = []
        for col, (title, variable) in enumerate((("Bid · I buy at", self.bid), ("Ask · I sell at", self.ask))):
            self.label(quotes, title, 10, True).grid(row=0, column=col, sticky="w")
            entry = tk.Spinbox(quotes, from_=3, to=18, width=7, textvariable=variable,
                               font=(self.font, 14), justify="center", bg=WHITE, fg=INK,
                               relief="solid", borderwidth=1, disabledforeground=MUTED)
            entry.grid(row=1, column=col, sticky="w", padx=(0, 16), pady=(2, 0))
            entry.bind("<Return>", lambda _event: self.submit())
            self.entries.append(entry)
        self.action = self.button(quotes, "Post prices", self.submit)
        self.action.grid(row=1, column=2, sticky="w")
        self.feedback = tk.Frame(self.desk, bg=PALE, padx=12, pady=9)
        self.feedback.pack(fill="x")
        self.feedback_title = self.label(self.feedback, size=12, bold=True)
        self.feedback_title.pack(anchor="w")
        self.feedback_text = self.paragraph(self.feedback, color=INK)
        self.stats = self.label(self.desk, size=10, color=MUTED)
        self.stats.pack(anchor="w", pady=(7, 0))
        graph = tk.Frame(self.desk, bg=WHITE, padx=10, pady=5)
        graph.pack(fill="x", pady=(8, 0))
        legend = tk.Frame(graph, bg=WHITE)
        legend.pack(fill="x")
        self.label(legend, "Cumulative points", 10, True).pack(side="left")
        self.label(legend, "— You", 9, True, FOREST).pack(side="left", padx=12)
        self.label(legend, "– – ±2 maker", 9, True, ORANGE).pack(side="left")
        self.equity = tk.Canvas(graph, bg=WHITE, width=300, height=96, highlightthickness=0)
        self.equity.pack(fill="x")
        self.equity.bind("<Configure>", lambda _event: self.draw_equity())

    def draw_equity(self):
        chart = self.equity
        width, height = chart.winfo_width(), chart.winfo_height()
        if not self.sessions or width < 95:
            return
        chart.delete("all")
        entries = self.sessions[-1]
        yours = [0] + [row.cumulative_points for row in entries]
        bench = [0] + [row.cumulative_benchmark_points for row in entries]
        low, high = min(-1, *yours, *bench), max(1, *yours, *bench)
        left, right, top, bottom = 28, width - 14, 12, height - 22

        def pos(index, total):
            return (left + index * (right - left) / SESSION_ROUNDS,
                    top + (high - total) * (bottom - top) / (high - low))

        for value in (low, 0, high):
            _, y = pos(0, value)
            chart.create_line(left, y, right, y, fill=BORDER if value == 0 else PALE)
            chart.create_text(left - 6, y, anchor="e", text=str(value), font=(self.font, 8), fill=MUTED)
        for i in range(SESSION_ROUNDS + 1):
            x, _ = pos(i, 0)
            chart.create_text(x, bottom + 12, text=str(i), font=(self.font, 8), fill=MUTED)
        for scores, color, dash in ((yours, FOREST, ()), (bench, ORANGE, (4, 4))):
            points = [pos(index, score) for index, score in enumerate(scores)]
            if len(points) >= 2:
                chart.create_line(*points, fill=color, width=2, dash=dash)
            x, y = points[-1]
            chart.create_oval(x - 2.5, y - 2.5, x + 2.5, y + 2.5, fill=color, outline=color)

    def new_session(self):
        self.sessions.append([])
        self.points = self.benchmark = self.trades = 0
        self.session_select.configure(values=[f"Session {i + 1}" for i in range(len(self.sessions))])
        self.session_select.current(len(self.sessions) - 1)
        self.refresh_journal()
        self.new_round()

    def new_round(self):
        self.number = len(self.sessions[-1]) + 1
        self.deal = draw_round(self.rng, 0.25)
        self.revealed = False
        self.round_label.configure(text=f"Round {self.number} of {SESSION_ROUNDS}")
        self.update_score()
        for idx, canvas in enumerate(self.dice):
            show_die(canvas, self.deal.public if idx == 0 else None, self.font, public=(idx == 0))
        self.value_label.configure(text=f"Public estimate\n{self.deal.public} + 7 = {self.deal.fair_value}")
        for entry in self.entries:
            entry.configure(state="normal")
        self.bid.set(str(self.deal.fair_value - 1))
        self.ask.set(str(self.deal.fair_value + 1))
        self.action.configure(text="Post prices", command=self.submit)
        self.feedback_title.configure(text="Choose your bid and ask")
        self.feedback_text.configure(text="Each hidden die averages 3.5. One in four traders can see "
                                     "the first hidden die. A wider quote earns more on some trades "
                                     "but gives the trader more room to pass.")

    def update_score(self):
        self.score_label.configure(text=f"{self.points:+d} pts")
        self.stats.configure(text=f"Fills   {self.trades}/{len(self.sessions[-1])}       "
                             f"Same-roll ±2 benchmark   {self.benchmark:+d} pts")
        self.draw_equity()

    def submit(self):
        if self.revealed:
            return
        try:
            bid, ask = int(self.bid.get()), int(self.ask.get())
        except ValueError:
            self.feedback_title.configure(text="Enter two whole numbers")
            self.feedback_text.configure(text="Choose a bid and a higher ask between 3 and 18.")
            return
        try:
            action, earned = settle(self.deal, bid, ask)
        except ValueError as error:
            self.feedback_title.configure(text="Check your prices")
            self.feedback_text.configure(text=str(error))
            return
        self.revealed = True
        deal = self.deal
        ref_bid, ref_ask = deal.fair_value - 2, deal.fair_value + 2
        ref_action, ref_points = settle(deal, ref_bid, ref_ask)
        self.points += earned
        self.benchmark += ref_points
        self.trades += action != "pass"
        self.sessions[-1].append(JournalEntry(
            len(self.sessions), self.number, deal.public, deal.private, deal.last, deal.total,
            deal.informed, deal.estimate, bid, ask, action, earned, self.points, ref_bid,
            ref_ask, ref_action, ref_points, self.benchmark))
        self.update_score()
        for entry in self.entries:
            entry.configure(state="disabled")
        show_die(self.dice[1], deal.private, self.font)
        show_die(self.dice[2], deal.last, self.font)
        self.value_label.configure(text=f"Final sum\n{deal.public} + {deal.private} + {deal.last} = {deal.total}")
        if action == "buy":
            title = f"You sold at {ask}"
            result = f"You earned {ask} − {deal.total} = {earned:+d}."
        elif action == "sell":
            title = f"You bought at {bid}"
            result = f"You earned {deal.total} − {bid} = {earned:+d}."
        else:
            title, result = "The trader passed", "Neither price crossed their value."
        if deal.informed:
            reason = f"The informed trader saw a {deal.private} and valued the dice at {deal.estimate:g}."
        else:
            reason = f"The casual trader applied a {deal.offset:+d} preference and valued the dice at {deal.estimate:g}."
        self.feedback_title.configure(text=f"{title}   ·   {earned:+d} pts")
        if self.number == SESSION_ROUNDS:
            self.round_label.configure(text="Session complete")
            difference = self.points - self.benchmark
            reason += f" Across all eight rolls you scored {difference:+d} points relative to the ±2 benchmark."
            self.action.configure(text="Play again", command=self.new_session)
        else:
            self.action.configure(text="Next round", command=self.new_round)
        self.feedback_text.configure(text=f"{result} {reason}")
        self.refresh_journal()
        self.action.focus_set()

    def make_lab(self):
        self.label(self.lab, "How wide should you quote?", 16, True).pack(anchor="w")
        self.paragraph(self.lab, "Choose the chance a trader sees a hidden die. Compare three quote "
                       "widths on identical rolls, then check the sample against the exact model.")
        controls = tk.Frame(self.lab, bg=PAPER)
        controls.pack(fill="x", pady=7)
        self.label(controls, "Informed share (%)", 9, True).grid(row=0, column=0, sticky="w")
        self.share = tk.IntVar(value=25)
        slider = tk.Scale(controls, from_=0, to=100, resolution=1, orient="horizontal",
                          length=180, variable=self.share, bg=PAPER, fg=INK, troughcolor=PALE,
                          font=(self.font, 9), highlightthickness=1, relief="flat")
        slider.grid(row=1, column=0, sticky="w")
        self.label(controls, "Random seed", 9, True).grid(row=0, column=1, sticky="w", padx=12)
        self.seed = tk.StringVar(value=str(LAB_SEED))
        seed_box = tk.Entry(controls, textvariable=self.seed, width=8, font=(self.font, 11),
                            fg=INK, bg=WHITE, relief="solid", bd=1)
        seed_box.grid(row=1, column=1, padx=12, sticky="w")
        seed_box.bind("<Return>", lambda _event: self.update_lab())
        self.button(controls, "Run comparison", self.update_lab).grid(row=1, column=2, sticky="w")
        self.lab_status = self.label(self.lab, size=10, bold=True)
        self.lab_status.pack(anchor="w", pady=(2, 4))
        table = tk.Frame(self.lab, bg=WHITE, padx=7, pady=4)
        table.pack(fill="x")
        headings = ("Half-width", "Filled", "Sample pts/round", "Exact pts/round")
        for col, heading in enumerate(headings):
            self.label(table, heading, 9, True, MUTED).grid(row=0, column=col, sticky="w", padx=4)
            table.columnconfigure(col, weight=1)
        self.rows = []
        for row in range(1, 4):
            cells = []
            for col in range(4):
                cell = self.label(table, size=11, bold=(col == 0))
                cell.grid(row=row, column=col, sticky="w", padx=4, pady=2)
                cells.append(cell)
            self.rows.append(cells)
        self.lab_summary = self.paragraph(self.lab, color=FOREST)
        self.label(self.lab, "Expected points per round", 12, True).pack(anchor="w", pady=(7, 0))
        self.chart = tk.Canvas(self.lab, bg=WHITE, width=360, height=150, highlightthickness=0)
        self.chart.pack(fill="x", pady=(3, 4))
        self.chart.bind("<Configure>", lambda _event: self.draw_chart())
        self.paragraph(self.lab, "Each line shows the exact average over fair dice and trader "
                       "preferences. The sample includes passes. Changing the seed deals a fresh series.")
        self.lab_share = 0.25
        self.update_lab()

    def update_lab(self):
        try:
            seed = int(self.seed.get())
        except ValueError:
            self.lab_status.configure(text="Enter a whole-number seed and run the comparison again.", fg=ORANGE)
            return
        self.lab_share = self.share.get() / 100
        self.lab_status.configure(text=f"{LAB_ROUNDS:,} rounds   ·   {self.share.get()}% informed   ·   Seed {seed}", fg=INK)
        expectations = []
        for cells, (width, trades, points) in zip(self.rows, compare_quotes(self.lab_share, seed)):
            exact = exact_metrics(self.lab_share, width).points_per_round
            expectations.append((exact, width))
            values = (f"±{width}", f"{trades / LAB_ROUNDS:.1%}", f"{points / LAB_ROUNDS:+.3f}", f"{exact:+.3f}")
            for cell, value in zip(cells, values):
                cell.configure(text=value)
        best, width = max(expectations)
        self.lab_summary.configure(text=f"At this mix, ±{width} leads the three fixed widths in expectation "
                                   f"({best:+.3f} points per offered round).")
        self.draw_chart()

    def draw_chart(self):
        chart = self.chart
        width, height = chart.winfo_width(), chart.winfo_height()
        if width < 130 or height < 40:
            return
        chart.delete("all")
        left, right, top, bottom = 42, width - 43, 13, height - 28

        def position(x, value):
            return left + x * (right - left), top + (1 - value) / 1.8 * (bottom - top)

        for value in (1, 0.5, 0, -0.5):
            _, y = position(0, value)
            chart.create_line(left, y, right, y, fill=BORDER if value == 0 else PALE)
            chart.create_text(left - 7, y, text=f"{value:g}", font=(self.font, 8), anchor="e", fill=MUTED)
        for pct in (0, 25, 50, 75, 100):
            x, _ = position(pct / 100, 0)
            chart.create_text(x, bottom + 12, text=f"{pct}%", font=(self.font, 8), fill=MUTED)
        marker_x, _ = position(self.lab_share, 0)
        chart.create_line(marker_x, top, marker_x, bottom, fill=MUTED, dash=(2, 3))
        for half_width, color, dash in ((1, PLUM, (4, 2)), (2, FOREST, ()), (3, ORANGE, (2, 2))):
            # The expectation is a mixture of two conditional means, hence linear.
            x0, y0 = position(0, exact_metrics(0.0, half_width).points_per_round)
            x1, y1 = position(1, exact_metrics(1.0, half_width).points_per_round)
            chart.create_line(x0, y0, x1, y1, fill=color, width=2, dash=dash)
            x, y = position(self.lab_share, exact_metrics(self.lab_share, half_width).points_per_round)
            chart.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline=color)
            # Separate endpoint labels at wider rendering scales and at short heights.
            offset = -3 if half_width == 3 else (3 if half_width == 2 else 0)
            chart.create_text(x1 + 7, y1 + offset, text=f"±{half_width}", font=(self.font, 9, "bold"),
                              anchor="w", fill=color)

    def make_journal(self):
        self.label(self.journal, "Session journal", 16, True).pack(anchor="w")
        self.paragraph(self.journal, "Replay your quotes against a maker who always quotes two points "
                       "on either side of the public estimate. Both face the same trader on every roll.")
        controls = tk.Frame(self.journal, bg=PAPER)
        controls.pack(fill="x", pady=8)
        self.session_select = ttk.Combobox(controls, state="readonly", width=15, font=(self.font, 10))
        self.session_select.pack(side="left")
        self.session_select.bind("<<ComboboxSelected>>", self.refresh_journal)
        self.export = self.button(controls, "Export session CSV", self.export_session, secondary=True)
        self.export.pack(side="right")
        frame = tk.Frame(self.journal, bg=PAPER)
        frame.pack(fill="x")
        columns = ("round", "quote", "outcome", "points", "benchmark")
        table = ttk.Treeview(frame, columns=columns, show="headings", height=SESSION_ROUNDS,
                             selectmode="browse")
        for col, name, size in zip(columns, ("Round", "Bid / ask", "Your side", "Your pts", "±2 pts"),
                                   (55, 72, 74, 64, 58)):
            table.heading(col, text=name, anchor="center")
            table.column(col, minwidth=size, width=size, anchor="center")
        table.tag_configure("alternate", background="#eef1e7")
        table.pack(fill="x")
        self.tree = table
        self.tree.bind("<<TreeviewSelect>>", self.journal_detail)
        self.summary = self.label(self.journal, size=12, bold=True)
        self.summary.pack(anchor="w", pady=(10, 4))
        self.detail = self.paragraph(self.journal)

    def refresh_journal(self, _event=None):
        selected = self.session_select.current()
        entries = self.sessions[selected]
        self.tree.delete(*self.tree.get_children())
        side = {"sell": "Bought", "buy": "Sold", "pass": "Passed"}
        for row in entries:
            self.tree.insert("", "end", iid=str(row.round), tags=("alternate",) if row.round % 2 == 0 else (),
                             values=(row.round, f"{row.bid} / {row.ask}", side[row.trader_action],
                                     f"{row.maker_points:+d}", f"{row.benchmark_points:+d}"))
        self.export.configure(state="normal" if entries else "disabled")
        if entries:
            last = entries[-1]
            self.summary.configure(text=f"You   {last.cumulative_points:+d} pts      ±2   "
                                   f"{last.cumulative_benchmark_points:+d} pts")
            self.tree.selection_set(str(last.round))
            self.tree.focus(str(last.round))
            self.journal_detail()
        else:
            self.summary.configure(text="Waiting for your first quote")
            self.detail.configure(text="Completed rounds appear here, including passes.")

    def journal_detail(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        entries = self.sessions[self.session_select.current()]
        row = entries[int(selection[0]) - 1]
        kind = "Informed" if row.informed else "Casual"
        self.detail.configure(text=f"Round {row.round}   ·   Dice {row.public_die}, {row.first_hidden_die}, "
                              f"{row.second_hidden_die} summed to {row.final_total}. {kind} trader value "
                              f"was {row.trader_value:g}. The ±2 maker quoted {row.benchmark_bid} / {row.benchmark_ask}.")

    def export_session(self):
        idx = self.session_select.current()
        entries = self.sessions[idx]
        if not entries:
            return
        path = filedialog.asksaveasfilename(parent=self.root, title="Export session journal",
                                            defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
                                            initialfile=f"dice-exchange-session-{idx + 1}.csv")
        if path:
            try:
                write_journal(path, entries)
            except OSError as error:
                messagebox.showerror("Couldn’t save the journal", str(error), parent=self.root)
                return
            self.detail.configure(text=f"Saved {len(entries)} rounds to {Path(path).name}.")


def main():
    root = tk.Tk()
    width, height = min(840, root.winfo_screenwidth() - 60), min(715, root.winfo_screenheight() - 85)
    root.geometry(f"{width}x{height}")
    root.minsize(min(510, width), min(350, height))
    DiceExchange(root)
    root.mainloop()


if __name__ == "__main__":
    main()
