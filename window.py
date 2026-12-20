"""Japanese text entry. Native confirmation always happens in MMDAgent-EX."""

import socket
import sys
import tkinter as tk
from array import array
from concurrent.futures import ThreadPoolExecutor
from queue import SimpleQueue

BG, INK, MUTED = "#f7f9fc", "#162238", "#54647d"
BLUE, GREEN, RED = "#1956db", "#0c7565", "#bd392e"
FONT = {"darwin": "Hiragino Sans", "win32": "Yu Gothic UI"}.get(sys.platform, "IPAPGothic")
READY = "Plugin_Remote に接続済み"


def run(session, key, validate):
    try:
        root = tk.Tk(className="Waffle")
    except tk.TclError:
        raise RuntimeError(
            "入力画面を開けません。端末で --gui を外して起動してください。"
        ) from None
    root.title("Aniwaffle • MMDAgent-EX")
    root.geometry("420x540-20+50")
    root.configure(bg=BG)
    root.resizable(False, False)

    def label(x, y, text, size, color=INK, bold=False):
        widget = tk.Label(
            root,
            text=text,
            font=(FONT, -size, "bold" if bold else "normal"),
            fg=color,
            bg=BG,
            bd=0,
            padx=0,
            pady=0,
            anchor="w",
        )
        widget.place(x=x, y=y)
        return widget

    logo = tk.Canvas(root, width=32, height=32, bg=BG, highlightthickness=0)
    logo.place(x=31, y=32)
    for i in range(3):
        for j in range(3):
            logo.create_rectangle(
                i * 10,
                j * 10,
                i * 10 + 8,
                j * 10 + 8,
                outline="",
                fill="#ffbe4b" if (i, j) == (2, 0) else "#ee9020",
            )
    label(72, 28, "Aniwaffle", 27, bold=True)
    label(222, 38, "音声連携", 17, MUTED)
    for y in (86, 365):
        tk.Frame(root, bg="#d9e1ed").place(x=30, y=y, width=360, height=1)
    label(30, 112, "読み上げるセリフ", 16, bold=True)
    count = label(319, 114, "0 / 80", 13, MUTED)
    text = tk.StringVar()
    text.trace_add("write", lambda *_: count.config(text=f"{len(text.get())} / 80"))
    box = tk.Frame(
        root, bg="white", highlightthickness=2, highlightbackground="#bbc9dd", highlightcolor=BLUE
    )
    box.place(x=30, y=146, width=360, height=57)
    entry = tk.Entry(
        box,
        textvariable=text,
        font=(FONT, -19),
        fg=INK,
        bg="white",
        bd=0,
        highlightthickness=0,
        insertbackground=BLUE,
        readonlybackground="white",
        selectbackground="#bdd6ff",
        selectforeground=INK,
        exportselection=False,
    )
    entry.pack(fill="both", expand=True, padx=12, pady=6)
    entry.bind("<FocusIn>", lambda _: box.config(highlightbackground=BLUE))
    entry.bind("<FocusOut>", lambda _: box.config(highlightbackground="#bbc9dd"))
    label(30, 286, "音声", 14, MUTED)
    label(114, 285, "Waffle Mono    /    Maki", 15, bold=True)
    label(30, 320, "接続先", 14, MUTED)
    label(114, 318, "MMDAgent-EX 2.1", 15, bold=True)
    label(30, 393, "アプリへの送信音", 16, bold=True)
    label(246, 396, "16 kHz   ·   モノラル", 13, MUTED)
    graph = tk.Canvas(root, width=360, height=42, bg=BG, highlightthickness=0)
    graph.place(x=30, y=427)
    dot = label(30, 484, "●", 13, GREEN)
    state = label(50, 483, READY, 15, GREEN, True)
    updates = SimpleQueue()
    job = failure = None

    def display(message, color=BLUE):
        state.config(text=message, fg=color)
        dot.config(fg=color)

    def waveform(pcm):
        # Show the outgoing clip, without recording or simulating host output.
        samples = array("h", pcm)
        if sys.byteorder != "little":
            samples.byteswap()
        graph.delete("all")
        for i in range(90):
            block = samples[i * len(samples) // 90 : (i + 1) * len(samples) // 90]
            peak = max(map(abs, block), default=0)
            h = max(1, round(20 * peak / 32768))
            graph.create_line(
                4 * i + 2, 21 - h, 4 * i + 2, 21 + h, width=2, fill=BLUE if peak else "#bcc9dc"
            )

    def poll():
        nonlocal job, failure
        while not updates.empty():
            message = updates.get()
            if isinstance(message, bytes):
                waveform(message)
            elif message.startswith("MMDAgent-EX で"):
                display("MMDAgent-EX で確認")
            else:
                display(message)
        if not job.done():
            root.after(50, poll)
            return
        try:
            job.result()
        except (OSError, ValueError, RuntimeError) as exc:
            failure = exc
            display("処理を中止しました。端末を確認してください", RED)
            print(f"中止しました。{exc}", file=sys.stderr)
            return
        job = None
        entry.config(state="normal")
        button.config(state="normal", bg=BLUE)
        display(READY, GREEN)
        entry.focus_set()

    def submit():
        nonlocal job
        if job is not None:
            return
        line = text.get().strip()
        try:
            validate(line)
        except ValueError:
            display("80 文字以内で入力してください（| は不可）", RED)
            return
        entry.config(state="readonly")
        button.config(state="disabled", bg="#7991bd")
        waveform(b"")
        job = worker.submit(session.speak, line, key, updates.put, updates.put)
        root.after(50, poll)

    button = tk.Button(
        root,
        text="MMDAgent-EX に送る",
        font=(FONT, -16, "bold"),
        fg=INK if sys.platform == "darwin" else "white",
        bg=BLUE,
        activebackground="#0a38a8",
        activeforeground="white",
        disabledforeground="#e4ebf8",
        highlightthickness=0,
        bd=0,
        relief="flat",
        command=submit,
    )
    button.place(x=30, y=219, width=360, height=44)
    waveform(b"")
    entry.focus_set()
    with ThreadPoolExecutor(max_workers=1) as worker:
        try:
            root.mainloop()
        finally:
            if job and not job.done():
                try:
                    session.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
    if failure:
        raise failure
