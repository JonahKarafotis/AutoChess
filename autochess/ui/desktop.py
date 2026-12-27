"""AutoChess desktop application. Run with: python gui.py"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from concurrent.futures import ThreadPoolExecutor
import math

import chess
from autochess.ai import coach, engine
from autochess.core import board, game
from autochess.storage import game_history
from autochess.training import openings, puzzles
from autochess.ui.session import BoardSession, MoveResult


BG = "#101a20"
PANEL = "#1a2931"
INPUT = "#22353e"
BORDER = "#354951"
TEXT = "#eef1e9"
MUTED = "#a6b8ba"
ACCENT = "#dcb97d"
GREEN = "#96c7ac"
LIGHT_SQUARE = "#e9e1ca"
DARK_SQUARE = "#77978a"
LIGHT_LAST = "#e8d59a"
DARK_LAST = "#b3bc79"
PIECES = {"k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}
FONT = "Segoe UI"


def formatEvaluation(info):
    outcome = info["outcome"]
    if outcome is not None:
        result = "Draw" if outcome["winner"] is None else f"{outcome['winner']} wins"
        return f"{result} ({outcome['reason'].replace('_', ' ').title()})"
    if info["mateIn"] is not None:
        mate = info["mateIn"]
        return f"{'White' if mate > 0 else 'Black'} mate in {abs(mate)}"
    score = info["centipawns"]
    return f"{score / 100:+.2f} ({'White advantage' if score > 0 else 'Black advantage' if score < 0 else 'Equal'})"


class ChessBoardView(tk.Canvas):
    """Scalable, clickable view of the simulated physical board."""

    def __init__(self, parent, onSquare):
        super().__init__(parent, bg=PANEL, highlightthickness=0, cursor="hand2")
        self.onSquare = onSquare
        self.placement = board.createBoard()
        board.setupBoard(self.placement)
        self.orientation = chess.WHITE
        self.selected = None
        self.targets = set()
        self.lastMove = None
        self.pendingMove = None
        self.evaluation = None
        self.geometryData = None
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<Button-1>", self.onClick)

    def setPosition(self, placement, orientation=chess.WHITE, selected=None, targets=(),
                    lastMove=None, pendingMove=None, evaluation=None):
        self.placement = placement
        self.orientation = orientation
        self.selected = selected
        self.targets = set(targets)
        self.lastMove = lastMove
        self.pendingMove = pendingMove
        self.evaluation = evaluation
        self.draw()

    def displaySquare(self, row, column):
        file = column if self.orientation == chess.WHITE else 7 - column
        rank = 7 - row if self.orientation == chess.WHITE else row
        return chess.square(file, rank)

    def squareAt(self, x, y):
        if self.geometryData is None:
            return None
        left, top, size = self.geometryData
        column = (x - left) // size
        row = (y - top) // size
        if 0 <= row < 8 and 0 <= column < 8:
            return self.displaySquare(row, column)
        return None

    def onClick(self, event):
        square = self.squareAt(event.x, event.y)
        if square is not None:
            self.onSquare(square)

    def evaluationFraction(self):
        info = self.evaluation
        if info is None:
            return 0.5, "—"
        if info["outcome"] is not None:
            winner = info["outcome"]["winner"]
            return (1.0 if winner == "White" else 0.0 if winner == "Black" else 0.5), info["outcome"]["result"]
        if info["mateIn"] is not None:
            mate = info["mateIn"]
            return (0.98 if mate > 0 else 0.02), f"{'+' if mate > 0 else '-'}M{abs(mate)}"
        cp = info["centipawns"]
        return 0.5 + 0.46 * math.tanh(cp / 350), f"{cp / 100:+.2f}"

    def draw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        size = int(min((width - 96) / 8, (height - 48) / 8))
        if size < 14:
            self.geometryData = None
            return
        boardSize = size * 8
        left = (width - boardSize) // 2 + 18
        top = (height - boardSize) // 2 - 2
        self.geometryData = (left, top, size)
        self.create_rectangle(left - 2, top - 2, left + boardSize + 2, top + boardSize + 2, fill=BORDER, outline="")

        # Evaluation always stores White's perspective, even when the board flips.
        fraction, label = self.evaluationFraction()
        barX = left - 42
        self.create_rectangle(barX, top, barX + 12, top + boardSize, fill="#2b383c", outline=BORDER)
        whiteHeight = boardSize * fraction
        if self.orientation == chess.WHITE:
            self.create_rectangle(barX, top + boardSize - whiteHeight, barX + 12, top + boardSize, fill=TEXT, outline="")
        else:
            self.create_rectangle(barX, top, barX + 12, top + whiteHeight, fill=TEXT, outline="")
        self.create_text(barX + 6, top - 11, text=label, fill=MUTED, font=(FONT, 8, "bold"))

        last = set() if self.lastMove is None else {self.lastMove.from_square, self.lastMove.to_square}
        pending = set() if self.pendingMove is None else {self.pendingMove.from_square, self.pendingMove.to_square}
        glyphFont = ("Segoe UI Symbol", -int(size * 0.78))
        for row in range(8):
            for column in range(8):
                square = self.displaySquare(row, column)
                file, rank = chess.square_file(square), chess.square_rank(square)
                x, y = left + column * size, top + row * size
                dark = (file + rank) % 2 == 0
                color = (DARK_LAST if dark else LIGHT_LAST) if square in last else (DARK_SQUARE if dark else LIGHT_SQUARE)
                if square == self.selected:
                    color = "#d7bd71"
                self.create_rectangle(x, y, x + size, y + size, fill=color, outline="")
                if square in pending:
                    self.create_rectangle(x + 3, y + 3, x + size - 3, y + size - 3, outline="#f9c768", width=3)

                symbol = self.placement[7 - rank][file]
                centerX, centerY = x + size / 2, y + size / 2
                if symbol != ".":
                    glyph = PIECES[symbol.lower()]
                    foreground = "#fff9e9" if symbol.isupper() else "#24312f"
                    outline = "#46544d" if symbol.isupper() else "#e7e4d2"
                    # A one-pixel contrasting edge keeps both solid glyph sets legible.
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        self.create_text(centerX + dx, centerY + dy, text=glyph, font=glyphFont, fill=outline)
                    self.create_text(centerX, centerY, text=glyph, font=glyphFont, fill=foreground)
                if square in self.targets:
                    if symbol == ".":
                        radius = max(3, size * 0.085)
                        self.create_oval(centerX - radius, centerY - radius, centerX + radius, centerY + radius,
                                         fill="#536c5e", outline="")
                    else:
                        self.create_oval(x + 4, y + 4, x + size - 4, y + size - 4, outline="#506b5b", width=3)
                if column == 0:
                    self.create_text(left - 14, centerY, text=str(rank + 1), fill=MUTED, font=(FONT, 10, "bold"))
                if row == 7:
                    self.create_text(centerX, top + boardSize + 13, text=chess.FILE_NAMES[file], fill=MUTED, font=(FONT, 10, "bold"))


class AutoChessApp:
    def __init__(self, root, saveDirectory=game_history.GAMES_DIRECTORY,
                 puzzlePath=None, openingPath=None, puzzleProgressPath=puzzles.PROGRESS_PATH,
                 openingProgressPath=openings.PROGRESS_PATH):
        self.root = root
        self.saveDirectory = saveDirectory
        self.puzzlePath, self.openingPath = puzzlePath, openingPath
        self.puzzleProgressPath, self.openingProgressPath = puzzleProgressPath, openingProgressPath
        self.view = "play"
        self.session = None
        self.orientation = chess.WHITE
        self.selected = None
        self.pendingMove = None
        self.evaluation = None
        self.stockfish = None
        self.engineName = "Stockfish"
        self.busy = False
        self.closing = False
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.puzzleCollection = None
        self.openingCollection = None
        self.puzzleProgress = {}
        self.openingProgress = {}
        self.puzzleSeen = set()
        self.coachCache = {}
        self.openingMatches = []
        self.openingPage = 0
        self.selectedOpening = None

        root.title("AutoChess")
        root.geometry("1280x900")
        root.minsize(950, 690)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.setupStyles()
        self.buildLayout()
        self.buildPanel()
        self.render()

    def setupStyles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground=INPUT, background=INPUT, foreground=TEXT,
                        bordercolor=BORDER, arrowcolor=MUTED, padding=5, font=(FONT, 10))
        style.map("TCombobox", fieldbackground=[("readonly", INPUT)], foreground=[("readonly", TEXT)])
        style.configure("Vertical.TScrollbar", background=INPUT, troughcolor=PANEL, bordercolor=PANEL, arrowcolor=MUTED)
        style.configure("Treeview", background=INPUT, fieldbackground=INPUT, foreground=TEXT,
                        rowheight=25, borderwidth=0, font=(FONT, 9))
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED, font=(FONT, 9, "bold"))
        style.map("Treeview", background=[("selected", "#4b665b")], foreground=[("selected", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", INPUT)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#4b665b")

    def label(self, parent, text="", size=10, color=TEXT, bold=False, bg=PANEL, **kwargs):
        return tk.Label(parent, text=text, bg=bg, fg=color, font=(FONT, size, "bold" if bold else "normal"), **kwargs)

    def button(self, parent, text, command, primary=False, **kwargs):
        return tk.Button(parent, text=text, command=command, bg=ACCENT if primary else INPUT,
                         fg=BG if primary else TEXT, activebackground="#ebd2a2" if primary else BORDER,
                         activeforeground=BG if primary else TEXT, disabledforeground="#77888a",
                         font=(FONT, 10, "bold"), relief="flat", bd=0, padx=12, pady=7,
                         cursor="hand2", **kwargs)

    def section(self, parent, title):
        self.label(parent, title, 12, bold=True, anchor="w").pack(fill="x", pady=(0, 8))

    def divider(self, parent):
        tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", pady=13)

    def buildLayout(self):
        header = tk.Frame(self.root, bg=BG, padx=22, pady=14)
        header.pack(fill="x")
        self.label(header, "AutoChess", 21, bold=True, bg=BG).pack(side="left")
        self.label(header, "  Offline chess simulator", 10, MUTED, bg=BG).pack(side="left", padx=(8, 0))
        nav = tk.Frame(header, bg=BG)
        nav.pack(side="right")
        self.navButtons = {}
        for view, title in (("play", "Play"), ("puzzles", "Tactics"), ("openings", "Openings")):
            button = self.button(nav, title, lambda v=view: self.switchView(v))
            button.pack(side="left", padx=(6, 0))
            self.navButtons[view] = button

        body = tk.Frame(self.root, bg=BG, padx=22, pady=0)
        body.pack(fill="both", expand=True, pady=(0, 18))
        body.columnconfigure(0, weight=1, minsize=500)
        body.columnconfigure(1, weight=0, minsize=355)
        body.rowconfigure(0, weight=1)
        self.boardPanel = tk.Frame(body, bg=PANEL, padx=14, pady=11, highlightthickness=1, highlightbackground=BORDER)
        self.boardPanel.grid(row=0, column=0, sticky="nsew", padx=(0, 13))
        top = tk.Frame(self.boardPanel, bg=PANEL)
        top.pack(fill="x")
        self.topPlayer = self.label(top, "Black", 13, bold=True, anchor="w")
        self.topPlayer.pack(side="left")
        self.boardStatus = self.label(top, "Ready", 10, GREEN, anchor="e")
        self.boardStatus.pack(side="right")
        self.boardView = ChessBoardView(self.boardPanel, self.onSquare)
        self.boardView.pack(fill="both", expand=True, pady=(5, 5))
        bottom = tk.Frame(self.boardPanel, bg=PANEL)
        bottom.pack(fill="x")
        self.bottomPlayer = self.label(bottom, "White", 13, bold=True, anchor="w")
        self.bottomPlayer.pack(side="left")
        self.button(bottom, "Flip board", self.flipBoard).pack(side="right")
        self.syncLabel = self.label(bottom, "Boards synchronized", 10, GREEN)
        self.syncLabel.pack(side="right", padx=12)
        self.statusLabel = self.label(self.boardPanel, "Choose a mode and start a session.", 10, MUTED,
                                      anchor="w", justify="left", wraplength=620)
        self.statusLabel.pack(fill="x", pady=(10, 0))

        # Scrollable control column keeps training forms usable on smaller displays.
        sidebar = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=BORDER, width=380)
        sidebar.grid(row=0, column=1, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.columnconfigure(0, weight=1)
        sidebar.rowconfigure(0, weight=1)
        self.sideCanvas = tk.Canvas(sidebar, bg=PANEL, highlightthickness=0, width=355)
        scroll = ttk.Scrollbar(sidebar, orient="vertical", command=self.sideCanvas.yview)
        self.sideCanvas.configure(yscrollcommand=scroll.set)
        self.sideCanvas.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.controls = tk.Frame(self.sideCanvas, bg=PANEL, padx=16, pady=15)
        self.sideWindow = self.sideCanvas.create_window((0, 0), window=self.controls, anchor="nw")
        self.controls.bind("<Configure>", lambda _: self.sideCanvas.configure(scrollregion=self.sideCanvas.bbox("all")))
        self.sideCanvas.bind("<Configure>", lambda event: self.sideCanvas.itemconfigure(self.sideWindow, width=event.width))

    def combo(self, parent, label, values, default):
        self.label(parent, label, 9, MUTED, anchor="w").pack(fill="x", pady=(4, 2))
        var = tk.StringVar(value=default)
        widget = ttk.Combobox(parent, textvariable=var, values=values, state="readonly", font=(FONT, 10))
        widget.pack(fill="x", pady=(0, 4))
        return var, widget

    def readOnlyText(self, parent, height):
        frame = tk.Frame(parent, bg=INPUT)
        frame.pack(fill="x", pady=(2, 0))
        text = tk.Text(frame, height=height, bg=INPUT, fg=TEXT, font=(FONT, 10),
                       relief="flat", bd=0, padx=9, pady=7, wrap="word", state="disabled",
                       highlightthickness=0, insertbackground=TEXT)
        scroll = ttk.Scrollbar(frame, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return text

    def setText(self, widget, value):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def buildPanel(self):
        for child in self.controls.winfo_children():
            child.destroy()
        self.sideCanvas.yview_moveto(0)
        if self.view == "play":
            self.section(self.controls, "New game")
            self.gameType, self.gameTypeBox = self.combo(self.controls, "Opponent", ["Stockfish", "Two-player"], "Stockfish")
            self.difficultyVar, self.difficultyBox = self.combo(self.controls, "Difficulty", [name.title() for name in engine.DIFFICULTY_PRESETS], "Casual")
            self.colorVar, self.colorBox = self.combo(self.controls, "Your color", ["White", "Black"], "White")
            self.autoReply = tk.BooleanVar(value=True)
            tk.Checkbutton(self.controls, text="Automatically simulate engine replies", variable=self.autoReply,
                           bg=PANEL, fg=TEXT, selectcolor=INPUT, activebackground=PANEL, activeforeground=TEXT,
                           font=(FONT, 9), command=self.autoReplyChanged, anchor="w").pack(fill="x", pady=3)
            self.startButton = self.button(self.controls, "Start game", self.startGame, primary=True)
            self.startButton.pack(fill="x", pady=(5, 0))
            self.gameTypeBox.bind("<<ComboboxSelected>>", lambda _: self.gameTypeChanged())
        elif self.view == "puzzles":
            self.section(self.controls, "Tactical puzzles")
            self.catalogueLabel = self.label(self.controls, "Loading puzzle collection…", 9, MUTED, justify="left", anchor="w", wraplength=310)
            self.catalogueLabel.pack(fill="x", pady=(0, 7))
            self.difficultyVar, self.difficultyBox = self.combo(self.controls, "Difficulty", ["Any"] + [name.title() for name in puzzles.DIFFICULTIES], "Any")
            self.themeVar, self.themeBox = self.combo(self.controls, "Theme", ["Any"] + list(puzzles.THEMES.values()), "Any")
            self.startButton = self.button(self.controls, "Start / next puzzle", self.startPuzzle, primary=True)
            self.startButton.pack(fill="x", pady=5)
        else:
            self.section(self.controls, "Opening catalogue")
            self.catalogueLabel = self.label(self.controls, "Loading opening catalogue…", 9, MUTED, anchor="w", wraplength=310)
            self.catalogueLabel.pack(fill="x", pady=(0, 5))
            self.searchVar = tk.StringVar()
            entry = tk.Entry(self.controls, textvariable=self.searchVar, bg=INPUT, fg=TEXT, insertbackground=TEXT,
                             relief="flat", font=(FONT, 11), highlightthickness=1, highlightbackground=BORDER)
            entry.pack(fill="x", ipady=6)
            self.label(self.controls, "Search by name, variation or ECO", 9, MUTED, anchor="w").pack(fill="x", pady=(3, 4))
            self.searchVar.trace_add("write", lambda *_: self.searchCatalogue())
            self.openingTree = ttk.Treeview(self.controls, columns=("eco", "name", "length"), show="headings", height=5, selectmode="browse")
            for column, title, width in (("eco", "ECO", 48), ("name", "Opening", 222), ("length", "Plies", 45)):
                self.openingTree.heading(column, text=title)
                self.openingTree.column(column, width=width, minwidth=width, stretch=column == "name", anchor="w")
            self.openingTree.pack(fill="x", pady=3)
            self.openingTree.bind("<<TreeviewSelect>>", lambda _: self.selectOpening())
            page = tk.Frame(self.controls, bg=PANEL)
            page.pack(fill="x")
            self.button(page, "‹", lambda: self.changePage(-1)).pack(side="left")
            self.pageLabel = self.label(page, "", 9, MUTED)
            self.pageLabel.pack(side="left", expand=True)
            self.button(page, "›", lambda: self.changePage(1)).pack(side="right")
            self.openingName = self.label(self.controls, "Select an opening line", 10, TEXT, bold=True,
                                          justify="left", anchor="w", wraplength=310)
            self.openingName.pack(fill="x", pady=(6, 2))
            self.sideVar, _ = self.combo(self.controls, "Practice side", ["White", "Black", "Both"], "White")
            self.trainingMode, _ = self.combo(self.controls, "Training mode", ["Guided", "Recall"], "Guided")
            self.startButton = self.button(self.controls, "Practice opening", self.startOpening, primary=True)
            self.startButton.pack(fill="x", pady=5)
        self.divider(self.controls)
        self.section(self.controls, "Session")
        self.sessionLabel = self.label(self.controls, "No session started", 11, GREEN, bold=True, justify="left", anchor="w", wraplength=310)
        self.sessionLabel.pack(fill="x", pady=(0, 5))
        if self.view == "play":
            actions = tk.Frame(self.controls, bg=PANEL)
            actions.pack(fill="x", pady=(0, 4))
            self.analyzeButton = self.button(actions, "Analyze", self.analyze)
            self.analyzeButton.pack(side="left", fill="x", expand=True, padx=(0, 3))
            self.coachButton = self.button(actions, "Coach", lambda: self.analyze(coaching=True))
            self.coachButton.pack(side="left", fill="x", expand=True, padx=(3, 0))
            actions2 = tk.Frame(self.controls, bg=PANEL)
            actions2.pack(fill="x")
            self.replyButton = self.button(actions2, "Apply reply", self.applyReply)
            self.replyButton.pack(side="left", fill="x", expand=True, padx=(0, 3))
            self.drawButton = self.button(actions2, "Claim draw", self.claimDraw)
            self.drawButton.pack(side="left", fill="x", expand=True, padx=(3, 0))
        else:
            actions = tk.Frame(self.controls, bg=PANEL)
            actions.pack(fill="x")
            self.hintButton = self.button(actions, "Hint", self.hint)
            self.hintButton.pack(side="left", fill="x", expand=True)
            if self.view == "openings":
                self.lineButton = self.button(actions, "Show line", self.showLine)
                self.lineButton.pack(side="left", fill="x", expand=True, padx=(5, 0))
        self.endButton = self.button(self.controls, "End & save" if self.view == "play" else "End attempt", self.endSession)
        self.endButton.pack(fill="x", pady=(5, 0))
        self.divider(self.controls)
        self.label(self.controls, "Move history", 10, MUTED, bold=True, anchor="w").pack(fill="x")
        self.historyText = self.readOnlyText(self.controls, 3)
        self.label(self.controls, "Feedback", 10, MUTED, bold=True, anchor="w").pack(fill="x", pady=(10, 0))
        self.feedbackText = self.readOnlyText(self.controls, 6)
        self.setText(self.feedbackText, "Start a session to begin.")
        self.updateNavigation()

    def gameTypeChanged(self):
        state = "readonly" if self.gameType.get() == "Stockfish" else "disabled"
        self.difficultyBox.configure(state=state)
        self.colorBox.configure(state=state)

    def updateNavigation(self):
        for name, button in self.navButtons.items():
            button.configure(bg=ACCENT if name == self.view else INPUT, fg=BG if name == self.view else TEXT)

    def feedback(self, message):
        self.setText(self.feedbackText, message)

    def status(self, message):
        self.statusLabel.configure(text=message)

    def setEnabled(self, widget, enabled):
        widget.configure(state="normal" if enabled else "disabled")

    def render(self):
        session = self.session
        if session is None:
            placement = board.createBoard()
            board.setupBoard(placement)
            self.boardView.setPosition(placement, self.orientation)
            self.topPlayer.configure(text="Black" if self.orientation else "White")
            self.bottomPlayer.configure(text="White" if self.orientation else "Black")
            self.boardStatus.configure(text="Ready")
            self.syncLabel.configure(text="Boards synchronized", fg=GREEN)
            self.sessionLabel.configure(text="No session started")
            self.setText(self.historyText, "No committed moves")
        else:
            logical = session.logicalBoard
            targets = [move.to_square for move in logical.legal_moves if move.from_square == self.selected] if self.selected is not None else []
            self.boardView.setPosition(session.physicalBoard, self.orientation, self.selected, targets,
                                       logical.peek() if logical.move_stack else None, self.pendingMove, self.evaluation)
            if session.mode == "stockfish":
                white = "You · White" if session.humanColor else f"{self.engineName} · White"
                black = f"{self.engineName} · Black" if session.humanColor else "You · Black"
            else:
                white, black = "White", "Black"
            self.topPlayer.configure(text=black if self.orientation else white)
            self.bottomPlayer.configure(text=white if self.orientation else black)
            turn = "White" if logical.turn else "Black"
            status = ("Complete" if session.outcome is not None or session.completed else "Ended") if session.finished else "Thinking…" if self.busy else "Reply ready" if self.pendingMove else f"{turn} to move"
            self.boardStatus.configure(text=status)
            self.syncLabel.configure(text="Boards synchronized" if session.synchronized else "Boards differ", fg=GREEN if session.synchronized else ACCENT)
            if session.mode == "puzzles":
                subtitle = f"{session.puzzle.difficulty.title()} puzzle • Step {(session.index + 1)//2}/{len(session.puzzle.moves)//2}"
            elif session.mode == "openings":
                subtitle = f"{session.opening.name}\n{min(session.index, len(session.opening.moves))}/{len(session.opening.moves)} plies • {session.trainingMode.title()}"
            elif session.mode == "stockfish":
                subtitle = f"{self.engineName} · {session.difficulty.title()}\nYou play {'White' if session.humanColor else 'Black'}"
            else:
                subtitle = "Two-player game"
            self.sessionLabel.configure(text=subtitle)
            self.setText(self.historyText, game_history.formatMoveHistory(logical) or "No committed moves")
        active = session is not None and not session.finished
        ready = not self.busy and not self.closing
        if self.view == "play":
            self.setEnabled(self.startButton, ready)
            self.setEnabled(self.analyzeButton, ready and session is not None)
            eligible = session is not None and coach.getReviewBoard(session.logicalBoard, session.humanColor if session.mode == "stockfish" else None) is not None
            self.setEnabled(self.coachButton, ready and eligible)
            self.setEnabled(self.replyButton, ready and active and self.pendingMove is not None)
            self.setEnabled(self.drawButton, ready and active and session.playerTurn and game.getClaimableDraw(session.logicalBoard) is not None)
        else:
            available = self.puzzleCollection is not None if self.view == "puzzles" else self.selectedOpening is not None
            self.setEnabled(self.startButton, ready and available)
            self.setEnabled(self.hintButton, ready and active and session.playerTurn)
            if self.view == "openings":
                self.setEnabled(self.lineButton, ready and (session is not None or self.selectedOpening is not None))
        self.setEnabled(self.endButton, ready and active)

    def flipBoard(self):
        self.orientation = not self.orientation
        self.render()

    def job(self, message, work, success, failure=None):
        if self.busy or self.closing:
            return
        self.busy = True
        self.status(message)
        self.render()
        future = self.executor.submit(work)

        def poll():
            if not future.done():
                self.root.after(50, poll)
                return
            self.busy = False
            try:
                value = future.result()
            except Exception as error:
                self.feedback(f"{message.rstrip('…')} failed: {error}")
                self.status("Operation failed. You can start another session or retry.")
                if failure is not None:
                    failure(error)
            else:
                success(value)
            if self.closing:
                self.finishClose()
            else:
                self.render()
        self.root.after(50, poll)

    def stopStockfish(self):
        if self.stockfish is not None:
            try:
                engine.stopEngine(self.stockfish)
            except (OSError, RuntimeError):
                try:
                    self.stockfish.close()
                except (OSError, RuntimeError):
                    pass
            self.stockfish = None

    def recordSession(self):
        session = self.session
        if session is None or session.recorded:
            return True
        try:
            if session.isGame:
                if (session.logicalBoard.move_stack or session.outcome is not None) and self.saveDirectory is not None:
                    white, black = "White", "Black"
                    if session.mode == "stockfish":
                        white, black = ("Human", self.engineName) if session.humanColor else (self.engineName, "Human")
                    path = game_history.saveGame(session.logicalBoard, session.outcome, white, black,
                                                 session.difficulty if session.mode == "stockfish" else None, self.saveDirectory)
                    self.status(f"Saved {path.name}")
            elif session.mode == "puzzles":
                # Copy before recording, so a failed save cannot double-count a retry.
                progress = {key: value.copy() for key, value in self.puzzleProgress.items()}
                puzzles.recordAttempt(progress, session.puzzle.puzzleId,
                                      {"solved": session.completed, "wrongMoves": session.wrongMoves, "hints": session.hints})
                puzzles.saveProgress(progress, self.puzzleProgressPath)
                self.puzzleProgress = progress
            else:
                progress = {key: value.copy() for key, value in self.openingProgress.items()}
                openings.recordAttempt(progress, session.opening, session.side, session.trainingMode,
                                       {"completed": session.completed, "wrongMoves": session.wrongMoves, "hints": session.hints})
                openings.saveProgress(progress, self.openingProgressPath)
                self.openingProgress = progress
        except (OSError, ValueError) as error:
            self.feedback(f"Could not save session: {error}")
            return False
        session.recorded = True
        return True

    def leaveSession(self, confirm=True):
        if self.busy:
            self.status("Please wait for the current operation.")
            return False
        if self.session is not None and not self.session.finished and confirm:
            if not messagebox.askyesno("End session?", "End the current session and save its progress?", parent=self.root):
                return False
        if not self.recordSession():
            return False
        self.stopStockfish()
        self.session = None
        self.pendingMove = None
        self.selected = None
        self.evaluation = None
        self.coachCache = {}
        return True

    def switchView(self, view):
        if view == self.view:
            return
        if not self.leaveSession():
            return
        self.view = view
        self.orientation = chess.WHITE
        self.selectedOpening = None
        self.buildPanel()
        self.status("Choose a training session." if view != "play" else "Choose an opponent and start a game.")
        if view == "puzzles":
            if self.puzzleCollection is None:
                self.job("Loading puzzles…", lambda: (puzzles.loadPuzzles(self.puzzlePath), puzzles.loadProgress(self.puzzleProgressPath)), self.puzzlesLoaded)
            else:
                self.updateCatalogueLabel()
        elif view == "openings":
            if self.openingCollection is None:
                self.job("Loading openings…", lambda: (openings.loadOpenings(self.openingPath), openings.loadProgress(self.openingProgressPath)), self.openingsLoaded)
            else:
                self.searchCatalogue()
                self.updateCatalogueLabel()
        self.render()

    def puzzlesLoaded(self, result):
        self.puzzleCollection, self.puzzleProgress = result
        self.updateCatalogueLabel()
        self.status("Choose your difficulty and theme, then start a puzzle.")

    def openingsLoaded(self, result):
        self.openingCollection, self.openingProgress = result
        self.searchCatalogue()
        self.updateCatalogueLabel()
        self.status("Search for an opening and select a line.")

    def updateCatalogueLabel(self):
        if self.view == "puzzles" and self.puzzleCollection is not None:
            solved = sum(bool(self.puzzleProgress.get(p.puzzleId, {}).get("solved", 0)) for p in self.puzzleCollection)
            self.catalogueLabel.configure(text=f"{len(self.puzzleCollection):,} puzzles · {solved} solved")
        elif self.view == "openings" and self.openingCollection is not None:
            practiced = sum(any(self.openingProgress.get(openings.progressKey(o, side), {}).get("guidedCompleted", 0)
                                or self.openingProgress.get(openings.progressKey(o, side), {}).get("recallCompleted", 0)
                                for side in ("white", "black", "both")) for o in self.openingCollection)
            self.catalogueLabel.configure(text=f"{len(self.openingCollection):,} opening lines · {practiced} practiced")

    def searchCatalogue(self):
        if self.openingCollection is None:
            return
        self.openingMatches = openings.searchOpenings(self.openingCollection, self.searchVar.get())
        self.openingPage = 0
        self.showOpeningPage()

    def showOpeningPage(self):
        self.openingTree.delete(*self.openingTree.get_children())
        start = self.openingPage * 12
        for index, opening in enumerate(self.openingMatches[start:start + 12], start=start):
            self.openingTree.insert("", "end", iid=str(index), values=(opening.eco, opening.name, len(opening.moves)))
        pages = max(1, (len(self.openingMatches) + 11) // 12)
        self.pageLabel.configure(text=f"{len(self.openingMatches):,} matches · {self.openingPage + 1}/{pages}")
        self.selectedOpening = None
        self.openingName.configure(text="Select an opening line" if self.openingMatches else "No matches found")
        self.render()

    def changePage(self, delta):
        pages = max(1, (len(self.openingMatches) + 11) // 12)
        self.openingPage = min(pages - 1, max(0, self.openingPage + delta))
        self.showOpeningPage()

    def selectOpening(self):
        selected = self.openingTree.selection()
        if selected:
            self.selectedOpening = self.openingMatches[int(selected[0])]
            self.openingName.configure(text=f"{self.selectedOpening.eco} · {self.selectedOpening.name}")
        else:
            self.selectedOpening = None
        self.render()

    def beginSession(self, session, orientation):
        self.session = session
        self.orientation = orientation
        self.selected = None
        self.pendingMove = None
        self.evaluation = None
        self.coachCache = {}
        self.status("Click a piece, then its destination square.")
        self.render()

    def startGame(self):
        if not self.leaveSession():
            return
        mode = "stockfish" if self.gameType.get() == "Stockfish" else "two-player"
        color = chess.WHITE if self.colorVar.get() == "White" or mode == "two-player" else chess.BLACK
        difficulty = self.difficultyVar.get().lower()
        self.beginSession(BoardSession(mode, humanColor=color, difficulty=difficulty), color)
        if mode == "two-player":
            self.feedback("Two-player game. Select a piece on the board to move.")
            return

        def connect():
            process = engine.startEngine()
            try:
                engine.configureDifficulty(process, difficulty)
                return process
            except Exception:
                engine.stopEngine(process)
                raise

        def connected(process):
            self.stockfish = process
            self.engineName = process.id.get("name", "Stockfish")
            self.feedback(f"Playing against {self.engineName}.\nDifficulty: {difficulty.title()}")
            self.status("Stockfish ready.")
            self.advanceReply()

        self.job("Starting Stockfish…", connect, connected)

    def startPuzzle(self):
        if self.puzzleCollection is None:
            return
        difficulty = self.difficultyVar.get().lower()
        difficulty = None if difficulty == "any" else difficulty
        themes = {label: key for key, label in puzzles.THEMES.items()}
        theme = themes.get(self.themeVar.get())
        matches = puzzles.filterPuzzles(self.puzzleCollection, difficulty, theme)
        if not matches:
            self.feedback("No puzzles match these filters. Choose another theme or difficulty.")
            return
        if not self.leaveSession():
            return
        choices = [p for p in matches if p.puzzleId not in self.puzzleSeen]
        if not choices:
            self.puzzleSeen.clear()
            choices = matches
        puzzle = puzzles.selectPuzzle(choices, self.puzzleProgress)
        self.puzzleSeen.add(puzzle.puzzleId)
        session = BoardSession("puzzles", puzzle=puzzle)
        self.beginSession(session, session.humanColor)
        self.feedback(f"Find the best move.\n{puzzle.difficulty.title()}" + (f" · Rating {puzzle.rating}" if puzzle.rating is not None else ""))

    def startOpening(self):
        opening = self.selectedOpening
        side = self.sideVar.get().lower()
        mode = self.trainingMode.get().lower()
        if opening is None:
            return
        if not openings.supportsSide(opening, side):
            self.feedback("This one-ply opening has no Black move to practice. Choose White or both.")
            return
        if not self.leaveSession():
            return
        self.beginSession(BoardSession("openings", opening=opening, side=side, trainingMode=mode), chess.BLACK if side == "black" else chess.WHITE)
        self.feedback(self.session.guidedMove() or "Follow the selected opening line. Use a hint or show the line if needed.")
        self.advanceReply()

    def onSquare(self, square):
        session = self.session
        if session is None or self.busy or self.closing or not session.playerTurn or (session.mode == "stockfish" and self.stockfish is None):
            return
        logical = session.logicalBoard
        piece = logical.piece_at(square)
        if square == self.selected:
            self.selected = None
            self.render()
            return
        if piece is not None and piece.color == logical.turn:
            self.selected = square
            self.render()
            return
        if self.selected is None:
            self.status("Select a piece belonging to the side to move.")
            return
        start = self.selected
        promotions = [move.promotion for move in logical.legal_moves if move.from_square == start and move.to_square == square and move.promotion is not None]
        promotion = None
        if promotions:
            answer = simpledialog.askstring("Pawn promotion", "Choose q (queen), r (rook), b (bishop), or n (knight):", initialvalue="q", parent=self.root)
            if answer is None:
                return
            choices = {"q": chess.QUEEN, "r": chess.ROOK, "b": chess.BISHOP, "n": chess.KNIGHT}
            promotion = choices.get(answer.strip().lower())
            if promotion not in promotions:
                self.status("Choose a valid promotion piece.")
                return
        self.selected = None
        result = session.submitMove(chess.Move(start, square, promotion=promotion))
        if result.accepted:
            self.afterMove(result)
        else:
            self.feedback(result.message)
            self.status(result.message)
            self.render()

    def afterMove(self, result):
        session = self.session
        self.evaluation = None
        self.selected = None
        self.status(result.message)
        if session.finished:
            if session.isGame:
                resultText = formatEvaluation({"outcome": session.outcome, "mateIn": None, "centipawns": None})
                self.feedback(f"Game over\n{resultText}\nResult: {session.outcome['result']}")
            else:
                label = "Puzzle solved!" if session.mode == "puzzles" else "Opening line completed!"
                self.feedback(f"{label}\n{session.wrongMoves} deviations · {session.hints} hints/line reveals")
            self.recordSession()
            if not session.isGame:
                self.updateCatalogueLabel()
        elif not session.isGame:
            if session.mode == "openings" and session.guidedMove():
                self.feedback(f"{result.message}\n\n{session.guidedMove()}")
            else:
                self.feedback(f"{result.message}\nContinue with the recorded line." if session.mode == "openings" else f"{result.message}\nFind the best move.")
        else:
            self.feedback(f"{result.message}\nChoose Analyze for a position evaluation or Coach to review your move.")
        self.render()
        self.advanceReply()

    def advanceReply(self):
        session = self.session
        if self.closing or self.busy or session is None or not session.needsReply:
            return
        if session.isGame:
            if self.stockfish is None or self.pendingMove is not None:
                return
            snapshot = session.logicalBoard.copy()
            process = self.stockfish

            def ready(move):
                if move is None or move not in session.logicalBoard.legal_moves:
                    self.feedback("Stockfish did not return a legal move.")
                    return
                self.pendingMove = move
                self.status(f"Stockfish selected {session.logicalBoard.san(move)} ({move.uci()}).")
                self.render()
                if self.autoReply.get() and not self.closing:
                    self.root.after(180, self.applyReply)

            self.job("Stockfish is thinking…", lambda: engine.getEngineMove(process, snapshot), ready)
        else:
            self.root.after(180, lambda current=session: self.applyTrainingReply(current))

    def applyTrainingReply(self, session):
        if self.closing or self.session is not session or not session.needsReply or session.expectedMove is None:
            return
        result = session.submitMove(session.expectedMove, reply=True)
        if result.accepted:
            self.afterMove(result)
        else:
            self.feedback(result.message)

    def applyReply(self):
        if self.pendingMove is None or self.session is None or self.busy or self.closing:
            return
        result = self.session.submitMove(self.pendingMove, reply=True)
        if result.accepted:
            self.pendingMove = None
            self.afterMove(result)
        else:
            self.feedback(result.message)
            self.render()

    def autoReplyChanged(self):
        if self.autoReply.get() and self.pendingMove is not None:
            self.applyReply()

    def analyze(self, coaching=False):
        session = self.session
        if session is None or self.busy:
            return
        snapshot = session.logicalBoard.copy()
        color = session.humanColor if session.mode == "stockfish" else None
        key = None
        if coaching:
            review = coach.getReviewBoard(snapshot, color)
            if review is None:
                self.feedback("No move to coach yet.")
                return
            key = (review.root().fen(), tuple(review.move_stack))
            if key in self.coachCache:
                self.showCoaching(self.coachCache[key])
                return
        existing = self.stockfish

        def work():
            process = existing if existing is not None else engine.startEngine()
            try:
                return coach.coachLastMove(process, snapshot, color) if coaching else engine.analyzePosition(process, snapshot)
            finally:
                if existing is None:
                    engine.stopEngine(process)

        def done(result):
            if coaching:
                self.coachCache[key] = result
                self.showCoaching(result)
            else:
                self.evaluation = result
                best = result["bestMove"]
                self.feedback(f"Evaluation: {formatEvaluation(result)}\n" +
                              (f"Best move: {snapshot.san(best)} ({best.uci()})\n" if best else "") +
                              (f"Search depth: {result['depth']}\n" if result["depth"] is not None else "") +
                              "Scores use White's perspective.")
            self.status("Analysis complete.")
            self.render()
            if self.pendingMove is not None and self.autoReply.get() and not self.closing:
                self.root.after(180, self.applyReply)
        self.job("Stockfish is analyzing…", work, done)

    def showCoaching(self, result):
        text = f"{result['moveSan']} · {result['classification']}\nBefore: {formatEvaluation(result['before'])}\nAfter: {formatEvaluation(result['after'])}\n"
        if result["centipawnLoss"] is not None:
            text += f"Estimated centipawn loss: {result['centipawnLoss']}\n"
        text += f"\n{result['feedback']}"
        if result["advice"]:
            text += f"\n{result['advice']}"
        self.feedback(text)

    def claimDraw(self):
        if self.session is not None and self.session.claimDraw():
            self.afterMove(MoveResult(True, "Draw claimed."))

    def hint(self):
        if self.session is not None:
            self.feedback(self.session.hint())
            self.render()

    def showLine(self):
        if self.session is not None and self.session.mode == "openings" and not self.session.finished:
            self.feedback(self.session.revealLine())
        elif self.selectedOpening is not None:
            self.feedback(self.selectedOpening.pgn)
        elif self.session is not None and self.session.mode == "openings":
            self.feedback(self.session.opening.pgn)

    def endSession(self):
        if self.session is None or self.session.finished or self.busy:
            return
        if not messagebox.askyesno("End session?", "End this session and save progress?", parent=self.root):
            return
        if self.recordSession():
            self.session.finished = True
            self.pendingMove = None
            self.selected = None
            self.feedback("Session ended. Progress saved.")
            self.updateCatalogueLabel()
        self.render()

    def close(self):
        self.closing = True
        if self.busy:
            self.status("Waiting for the engine before closing…")
            self.render()
        else:
            self.finishClose()

    def finishClose(self):
        if not self.recordSession():
            if not messagebox.askyesno("Save failed", "Close without saving this session?", parent=self.root):
                self.closing = False
                self.render()
                return
        self.stopStockfish()
        self.executor.shutdown(wait=False)
        self.root.destroy()


def main():
    root = tk.Tk()
    AutoChessApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
