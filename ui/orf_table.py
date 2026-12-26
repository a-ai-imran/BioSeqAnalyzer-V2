"""A bounded, reusable table for complete ORFs; no result is discarded."""
import customtkinter as ctk

from ui.theme_mode import color


PAGE_SIZE = 8


def page_bounds(total, page, page_size=PAGE_SIZE):
    """Clamp the zero-based page and return its inclusive/exclusive slice."""
    if page_size <= 0:
        raise ValueError("Page size must be positive")
    count = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(int(page), count - 1))
    return page, page * page_size, min(total, (page + 1) * page_size), count


def show_sequence_dialog(owner, title, sequence):
    win = ctk.CTkToplevel(owner)
    win.title(title)
    win.geometry("660x390")
    win.transient(owner.winfo_toplevel())
    win.grab_set()
    ctk.CTkLabel(win, text=title, font=("Segoe UI", 17, "bold"),
                 text_color=color("#0f172a", "text")).pack(anchor="w", padx=18, pady=(18, 4))
    ctk.CTkLabel(win, text=f"{len(sequence):,} characters",
                 text_color=color("#64748b", "text")).pack(anchor="w", padx=18, pady=(0, 8))
    box = ctk.CTkTextbox(win, font=("Consolas", 13), wrap="word")
    box.pack(fill="both", expand=True, padx=18, pady=(0, 12))
    box.insert("1.0", sequence)
    box.configure(state="disabled")

    def copy():
        owner.clipboard_clear()
        owner.clipboard_append(sequence)

    ctk.CTkButton(win, text="Copy sequence", command=copy).pack(side="left", padx=18, pady=(0, 14))
    ctk.CTkButton(win, text="Close", command=win.destroy, width=84).pack(side="right", padx=18, pady=(0, 14))


def render_orf_table(parent, orfs, unit, font, text_color, muted, on_view):
    """Render at most eight rows; page changes update existing native widgets."""
    total = len(orfs)
    if not total:
        ctk.CTkLabel(parent, text="No complete start-to-stop ORFs detected.",
                     font=(font, 12), text_color=muted).pack(anchor="w", padx=16, pady=(4, 16))
        return

    table = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
    table.pack(fill="x", padx=12, pady=(0, 10))
    weights = (1, 1, 1, 1, 3, 1)

    def configure_columns(row):
        for col, weight in enumerate(weights):
            row.grid_columnconfigure(col, weight=weight, uniform="orf")

    header = ctk.CTkFrame(table, fg_color=color("#f4f5fc", "surface"), corner_radius=7)
    header.pack(fill="x", pady=(0, 4))
    configure_columns(header)
    for col, name in enumerate(("FRAME", "START", "END", "LENGTH", "SEQUENCE", "")):
        ctk.CTkLabel(header, text=name, font=(font, 10, "bold"), text_color=muted,
                     width=12).grid(row=0, column=col, padx=3, pady=6, sticky="ew")
    rows_frame = ctk.CTkFrame(table, fg_color="transparent", corner_radius=0)
    rows_frame.pack(fill="x")
    rows = []
    for i in range(min(total, PAGE_SIZE)):
        row = ctk.CTkFrame(rows_frame, fg_color=color("#f8f9fd" if i % 2 else "#ffffff", "surface"),
                           corner_radius=6)
        configure_columns(row)
        labels = []
        for col in range(5):
            label = ctk.CTkLabel(row, text="", width=12, font=("Consolas" if col == 4 else font, 10),
                                 text_color=text_color, anchor="w" if col == 4 else "center")
            label.grid(row=0, column=col, padx=4, pady=6, sticky="ew")
            labels.append(label)
        view = ctk.CTkButton(row, text="View", width=42, height=23, corner_radius=6,
                             fg_color=color("#edf0ff", "surface"),
                             hover_color=color("#dce1ff", "surface"), text_color=color("#485be3", "text"),
                             font=(font, 10, "bold"))
        view.grid(row=0, column=5, padx=4, pady=4, sticky="e")
        rows.append((row, labels, view))

    page = [0]
    if total > PAGE_SIZE:
        footer = ctk.CTkFrame(table, fg_color="transparent", corner_radius=0)
        footer.pack(fill="x", pady=(6, 0))
        previous = ctk.CTkButton(footer, text="Previous", width=76, height=26,
                                 fg_color=color("#edf0ff", "surface"), text_color=color("#485be3", "text"),
                                 font=(font, 10, "bold"), command=lambda: show(page[0] - 1))
        previous.pack(side="left")
        status = ctk.CTkLabel(footer, text="", font=(font, 11), text_color=muted)
        status.pack(side="left", fill="x", expand=True)
        following = ctk.CTkButton(footer, text="Next", width=76, height=26,
                                  fg_color=color("#edf0ff", "surface"), text_color=color("#485be3", "text"),
                                  font=(font, 10, "bold"), command=lambda: show(page[0] + 1))
        following.pack(side="right")
        jump_entry = ctk.CTkEntry(footer, width=64, height=26, placeholder_text="Page",
                                  fg_color=color("#f8f9fd", "surface"), text_color=text_color,
                                  border_color=color("#d8e5f3", "border"), font=(font, 10))
        def jump():
            try:
                requested = int(jump_entry.get())
                if not 1 <= requested <= page_bounds(total, 0)[3]:
                    raise ValueError
            except (ValueError, TypeError):
                status.configure(text=f"Enter page 1–{page_bounds(total, 0)[3]:,}")
                return
            show(requested - 1)
        ctk.CTkButton(footer, text="Go", width=38, height=26,
                      fg_color=color("#edf0ff", "surface"), text_color=color("#485be3", "text"),
                      font=(font, 10, "bold"), command=jump).pack(side="right", padx=(3, 4))
        jump_entry.pack(side="right")
        jump_entry.bind("<Return>", lambda event: jump(), add="+")
    else:
        previous = following = status = None

    def show(requested):
        current, start, end, count = page_bounds(total, requested)
        page[0] = current
        for i, (row, labels, view) in enumerate(rows):
            if start + i >= end:
                row.pack_forget()
                continue
            frame, left, right, length, sequence = orfs[start + i]
            row.pack(fill="x", pady=1)
            values = (frame, str(left), str(right), f"{length} {unit}",
                      sequence[:18] + ("…" if len(sequence) > 18 else ""))
            for label, value in zip(labels, values):
                label.configure(text=value)
            labels[0].configure(text_color=color("#485be3" if frame.startswith("+") else "#db2777", "text"))
            view.configure(command=lambda f=frame, a=left, b=right, s=sequence:
                           on_view(f"ORF {f} · {a:,}–{b:,}", s))
        if status is not None:
            status.configure(text=f"{start + 1:,}–{end:,} of {total:,} · Page {current + 1}/{count}")
            previous.configure(state="normal" if current else "disabled")
            following.configure(state="normal" if current + 1 < count else "disabled")

    show(0)
