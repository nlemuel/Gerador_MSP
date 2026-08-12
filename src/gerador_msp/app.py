from __future__ import annotations

import tkinter as tk
import sys
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .core import GradeOption, ModelError, Offer, School, Session, open_folder, validate_offer


BG = "#F4F6F8"
CARD = "#FFFFFF"
ACCENT = "#3157D5"
SUCCESS = "#16835D"
MUTED = "#5F6B7A"
STAGE_ORDER = ("Educação Infantil", "Ensino Fundamental I", "Ensino Fundamental II", "Ensino Médio")
STAGE_SHORT_LABELS = {
    "Educação Infantil": "Infantil",
    "Ensino Fundamental I": "Fund. I",
    "Ensino Fundamental II": "Fund. II",
    "Ensino Médio": "Médio",
}
SHIFT_ORDER = ("Manhã", "Tarde", "Integral", "Noturno", "Semi-Integral")


def resource_path(relative_path: str) -> Path:
    """Resolve assets both from the source tree and from a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / relative_path


def set_window_icon(window: tk.Tk | tk.Toplevel, *, default: bool = False) -> None:
    window_icon = resource_path("assets/gerador-msp-window.png")
    try:
        image = tk.PhotoImage(master=window, file=str(window_icon))
        window.iconphoto(default, image)
        window._gerador_msp_icon = image
    except (OSError, tk.TclError):
        try:
            window.iconbitmap(default=default, bitmap=str(resource_path("assets/gerador-msp.ico")))
        except (OSError, tk.TclError):
            # The application remains usable if an OS cannot load the icon.
            pass


def add_bindtag_tree(widget: tk.Misc, bindtag: str) -> None:
    """Insert a custom binding tag before Tk class bindings for every descendant."""
    tags = widget.bindtags()
    if bindtag not in tags:
        widget.bindtags((tags[0], bindtag, *tags[1:]))
    for child in widget.winfo_children():
        add_bindtag_tree(child, bindtag)


def parse_number(text: str, label: str) -> float:
    raw = text.strip().replace(" ", "")
    if not raw:
        raise ModelError(f"Informe {label}.")
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    else:
        raw = raw.replace(",", ".")
    try:
        return float(raw)
    except ValueError as exc:
        raise ModelError(f"Informe um valor válido para {label}.") from exc


def order_offer_combinations(
    options: tuple[GradeOption, ...], shifts: tuple[str, ...] | dict[str, tuple[str, ...]]
) -> list[tuple[GradeOption, str]]:
    """Keep each stage/shift group contiguous for faster keyboard entry and copying."""
    stage_shifts = shifts if isinstance(shifts, dict) else {step: shifts for step in STAGE_ORDER}
    ordered = []
    for step in STAGE_ORDER:
        stage_options = [option for option in options if option.step == step]
        for shift in stage_shifts.get(step, ()):
            ordered.extend((option, shift) for option in stage_options)
    remaining = [option for option in options if option.step not in STAGE_ORDER]
    for option in remaining:
        for shift in stage_shifts.get(option.step, ()):
            ordered.append((option, shift))
    return ordered


def propagated_row_values(rows, by_stage_shift: bool) -> list[tuple[str, ...]]:
    """Return copied values without depending on Tk, which also makes the rule testable."""
    if not rows:
        return []
    if not by_stage_shift:
        first = tuple(rows[0][2])
        return [first for _ in rows]
    first_by_group: dict[tuple[str, str], tuple[str, ...]] = {}
    result = []
    for option, shift, values in rows:
        key = (option.step, shift)
        first_by_group.setdefault(key, tuple(values))
        result.append(first_by_group[key])
    return result


class StageShiftMatrix(ttk.Frame):
    """Compact stage-by-shift selector with fast bulk operations."""

    def __init__(self, parent, on_change) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.on_change = on_change
        self.shifts: tuple[str, ...] = ()
        self.active_stages: tuple[str, ...] = ()
        self.grade_counts: dict[str, int] = {}
        self.variables: dict[tuple[str, str], tk.BooleanVar] = {}
        self.header_variables: dict[str, tk.BooleanVar] = {}
        self.summary_variables: dict[str, tk.StringVar] = {}
        self._render()

    def set_shifts(self, shifts) -> None:
        unique = []
        for shift in SHIFT_ORDER:
            if shift in shifts and shift not in unique:
                unique.append(shift)
        unique.extend(str(shift) for shift in shifts if str(shift) not in unique)
        self.shifts = tuple(unique)
        self.variables.clear()
        self.header_variables.clear()
        self._ensure_variables()
        self._render()

    def set_active_stages(self, grade_counts: dict[str, int]) -> None:
        self.grade_counts = {stage: count for stage, count in grade_counts.items() if count > 0}
        self.active_stages = tuple(stage for stage in STAGE_ORDER if stage in self.grade_counts)
        self._ensure_variables()
        self._render()

    def _ensure_variables(self) -> None:
        for shift in self.shifts:
            self.header_variables.setdefault(shift, tk.BooleanVar(value=False))
        for stage in self.active_stages:
            self.summary_variables.setdefault(stage, tk.StringVar(value="0 ofertas"))
            for shift in self.shifts:
                self.variables.setdefault((stage, shift), tk.BooleanVar(value=False))

    def _render(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        if not self.active_stages:
            ttk.Label(
                self,
                text="Selecione as turmas para liberar os turnos por etapa.",
                style="Muted.TLabel",
                wraplength=360,
            ).grid(row=0, column=0, sticky="w", padx=4, pady=8)
            return

        ttk.Label(self, text="Etapa", style="Section.TLabel").grid(row=0, column=0, sticky="w", padx=4, pady=(2, 6))
        for column, shift in enumerate(self.shifts, start=1):
            ttk.Checkbutton(
                self,
                text=shift,
                variable=self.header_variables[shift],
                command=lambda selected_shift=shift: self._toggle_column(selected_shift),
                takefocus=True,
            ).grid(row=0, column=column, padx=2, pady=(2, 6), sticky="w")

        for row, stage in enumerate(self.active_stages, start=1):
            ttk.Label(
                self,
                text=STAGE_SHORT_LABELS.get(stage, stage),
                style="Group.TLabel",
                width=9,
            ).grid(row=row, column=0, sticky="w", padx=4, pady=2)
            for column, shift in enumerate(self.shifts, start=1):
                ttk.Checkbutton(
                    self,
                    variable=self.variables[(stage, shift)],
                    command=self._cell_changed,
                    takefocus=True,
                ).grid(row=row, column=column, padx=4, pady=2)
            self.summary_variables[stage].set(self._stage_summary(stage))
            ttk.Label(self, textvariable=self.summary_variables[stage], style="Muted.TLabel").grid(
                row=row, column=len(self.shifts) + 1, sticky="w", padx=(6, 2)
            )
            ttk.Button(
                self,
                text="Aplicar às demais",
                style="Secondary.TButton",
                command=lambda source_stage=stage: self.copy_stage_to_all(source_stage),
            ).grid(row=row, column=len(self.shifts) + 2, sticky="ew", padx=(4, 0), pady=1)

        actions = ttk.Frame(self, style="Card.TFrame")
        actions.grid(row=len(self.active_stages) + 1, column=0, columnspan=len(self.shifts) + 3, sticky="ew", pady=(7, 0))
        ttk.Button(actions, text="Manhã + Tarde para todas", command=self.preset_morning_afternoon).pack(side="left")
        ttk.Button(actions, text="Copiar 1ª etapa", command=self.copy_first_stage).pack(side="left", padx=(5, 0))
        ttk.Button(actions, text="Limpar", command=self.clear).pack(side="left", padx=(5, 0))
        self._sync_headers()

    def _stage_summary(self, stage: str) -> str:
        turns = sum(1 for shift in self.shifts if self.variables[(stage, shift)].get())
        offers = self.grade_counts.get(stage, 0) * turns
        return f"{offers} ofertas"

    def _refresh_summaries(self) -> None:
        for stage in self.active_stages:
            self.summary_variables[stage].set(self._stage_summary(stage))
        self._sync_headers()

    def _cell_changed(self) -> None:
        self._sync_headers()
        self._refresh_summaries()
        self.on_change()

    def _toggle_column(self, shift: str) -> None:
        selected = self.header_variables[shift].get()
        for stage in self.active_stages:
            self.variables[(stage, shift)].set(selected)
        self._refresh_summaries()
        self.on_change()

    def _sync_headers(self) -> None:
        for shift in self.shifts:
            all_selected = bool(self.active_stages) and all(
                self.variables[(stage, shift)].get() for stage in self.active_stages
            )
            self.header_variables[shift].set(all_selected)

    def preset_morning_afternoon(self) -> None:
        for stage in self.active_stages:
            for shift in self.shifts:
                self.variables[(stage, shift)].set(shift in {"Manhã", "Tarde"})
        self._refresh_summaries()
        self.on_change()

    def copy_stage_to_all(self, source_stage: str) -> None:
        if source_stage not in self.active_stages:
            return
        values = {shift: self.variables[(source_stage, shift)].get() for shift in self.shifts}
        for stage in self.active_stages:
            for shift, selected in values.items():
                self.variables[(stage, shift)].set(selected)
        self._refresh_summaries()
        self.on_change()

    def copy_first_stage(self) -> None:
        if self.active_stages:
            self.copy_stage_to_all(self.active_stages[0])

    def clear(self) -> None:
        for stage in self.active_stages:
            for shift in self.shifts:
                self.variables[(stage, shift)].set(False)
        self._refresh_summaries()
        self.on_change()

    def get_stage_shifts(self) -> dict[str, tuple[str, ...]]:
        return {
            stage: tuple(shift for shift in self.shifts if self.variables[(stage, shift)].get())
            for stage in self.active_stages
        }

    def total_offers(self) -> int:
        return sum(
            self.grade_counts.get(stage, 0) * len(shifts)
            for stage, shifts in self.get_stage_shifts().items()
        )


class OfferEditor(tk.Toplevel):
    def __init__(self, parent, combinations, existing, on_save) -> None:
        super().__init__(parent)
        self.title("Configurar valores por oferta")
        set_window_icon(self)
        self.geometry("1180x680")
        self.minsize(1040, 520)
        self.configure(bg=BG)
        self.transient(parent)
        self.grab_set()
        self.on_save = on_save
        existing_map = {(o.step, o.grade, o.shift): o for o in existing}
        self.rows = []
        self.entry_widgets: list[ttk.Entry] = []
        self.entry_variables: dict[ttk.Entry, tk.StringVar] = {}
        self.entry_initial_values: dict[ttk.Entry, str] = {}
        self.undo_stack: list[list[tuple[tk.StringVar, str, str]]] = []
        self._history_suspended = False

        outer = ttk.Frame(self, padding=16)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Valores por oferta", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text=(
                "Cada linha será uma oferta no XLSX. Use Tab para avançar. "
                "Ctrl+D preenche para baixo por etapa/turno; Ctrl+S salva."
            ),
            foreground=MUTED,
        ).pack(anchor="w", pady=(0, 10))

        table_card = ttk.Frame(outer, style="Card.TFrame", padding=10)
        table_card.pack(fill="both", expand=True)
        table_card.rowconfigure(0, weight=1)
        table_card.columnconfigure(0, weight=1)
        headers = ("Etapa", "Turma", "Turno", "Mensalidade (R$)", "Desconto (%)", "Matrícula (R$)", "Vagas")
        min_widths = (225, 145, 115, 145, 130, 145, 85)

        canvas = tk.Canvas(table_card, bg=CARD, highlightthickness=0)
        scrollbar = ttk.Scrollbar(table_card, orient="vertical", command=canvas.yview)
        self.body = ttk.Frame(canvas, style="Card.TFrame")
        body_window = canvas.create_window((0, 0), window=self.body, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.body.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(body_window, width=e.width))
        self.canvas = canvas
        for col, min_width in enumerate(min_widths):
            self.body.columnconfigure(col, minsize=min_width, weight=1 if col < 6 else 0)
        for col, text in enumerate(headers):
            ttk.Label(self.body, text=text, style="Section.TLabel", anchor="w").grid(
                row=0, column=col, padx=5, pady=(2, 8), sticky="ew"
            )

        for index, (option, shift) in enumerate(combinations):
            previous = existing_map.get((option.step, option.grade, shift))
            variables = [
                tk.StringVar(value=f"{previous.monthly_fee:g}" if previous else ""),
                tk.StringVar(value=f"{previous.discount_percentage:g}" if previous else ""),
                tk.StringVar(value=f"{previous.registration_fee:g}" if previous else ""),
                tk.StringVar(value=str(previous.total_seats) if previous else ""),
            ]
            row_number = index + 1
            is_group_start = index == 0 or (combinations[index - 1][0].step, combinations[index - 1][1]) != (option.step, shift)
            top_padding = 9 if is_group_start else 3
            label_style = "Group.TLabel" if is_group_start else "Card.TLabel"
            ttk.Label(self.body, text=option.step, style=label_style, anchor="w").grid(row=row_number, column=0, padx=5, pady=(top_padding, 3), sticky="ew")
            ttk.Label(self.body, text=option.grade, style=label_style, anchor="w").grid(row=row_number, column=1, padx=5, pady=(top_padding, 3), sticky="ew")
            ttk.Label(self.body, text=shift, style=label_style, anchor="w").grid(row=row_number, column=2, padx=5, pady=(top_padding, 3), sticky="ew")
            for col, variable in enumerate(variables, start=3):
                entry = ttk.Entry(self.body, textvariable=variable, takefocus=True)
                entry.grid(row=row_number, column=col, padx=5, pady=(top_padding, 3), sticky="ew")
                self.entry_variables[entry] = variable
                entry.bind("<FocusIn>", self._entry_focus_in)
                entry.bind("<FocusOut>", self._entry_focus_out)
                self.entry_widgets.append(entry)
            self.rows.append((option, shift, variables))

        for index, entry in enumerate(self.entry_widgets):
            if index + 1 < len(self.entry_widgets):
                entry.bind("<Tab>", lambda _e, target=self.entry_widgets[index + 1]: self._focus_entry(target))
            if index > 0:
                entry.bind("<Shift-Tab>", lambda _e, target=self.entry_widgets[index - 1]: self._focus_entry(target))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(
            buttons,
            text="Aplicar 1ª linha por etapa/turno  (Ctrl+D)",
            style="Secondary.TButton",
            command=self.apply_first_by_stage_shift,
        ).pack(side="left")
        ttk.Button(
            buttons,
            text="Aplicar 1ª linha a todas  (Ctrl+A)",
            style="Secondary.TButton",
            command=self.apply_first,
        ).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="Cancelar", style="Secondary.TButton", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="Salvar ofertas  (Ctrl+S)", style="Accent.TButton", command=self.save).pack(side="right")
        ttk.Label(buttons, text="Ctrl+Z: desfazer", foreground=MUTED).pack(side="right", padx=(0, 14))

        self._shortcut_bindtag = f"OfferEditorShortcuts{id(self)}"
        self.bind_class(self._shortcut_bindtag, "<Control-KeyPress>", self._dispatch_control_shortcut)
        add_bindtag_tree(self, self._shortcut_bindtag)

        if self.entry_widgets:
            self.after_idle(self.entry_widgets[0].focus_set)

    def _focus_entry(self, target: ttk.Entry) -> str:
        target.focus_set()
        self._scroll_to_widget(target)
        return "break"

    def _entry_focus_in(self, event) -> None:
        entry = event.widget
        variable = self.entry_variables.get(entry)
        if variable is not None:
            self.entry_initial_values[entry] = variable.get()
        self.after_idle(lambda: self._scroll_to_widget(event.widget))

    def _entry_focus_out(self, event) -> None:
        self._commit_entry(event.widget)

    def _commit_entry(self, entry) -> None:
        variable = self.entry_variables.get(entry)
        if variable is None:
            return
        current = variable.get()
        previous = self.entry_initial_values.get(entry, current)
        if not self._history_suspended and previous != current:
            self._push_undo([(variable, previous, current)])
        self.entry_initial_values[entry] = current

    def _commit_active_entry(self) -> None:
        active = self.focus_get()
        if active in self.entry_variables:
            self._commit_entry(active)

    def _push_undo(self, changes: list[tuple[tk.StringVar, str, str]]) -> None:
        if not changes:
            return
        self.undo_stack.append(changes)
        if len(self.undo_stack) > 200:
            del self.undo_stack[0]

    def _sync_entry_baselines(self) -> None:
        for entry, variable in self.entry_variables.items():
            self.entry_initial_values[entry] = variable.get()

    def undo_last(self, _event=None) -> str:
        active = self.focus_get()
        if active in self.entry_variables:
            variable = self.entry_variables[active]
            initial = self.entry_initial_values.get(active, variable.get())
            if variable.get() != initial:
                self._history_suspended = True
                try:
                    variable.set(initial)
                finally:
                    self._history_suspended = False
                return "break"
        if self.undo_stack:
            changes = self.undo_stack.pop()
            self._history_suspended = True
            try:
                for variable, previous, _current in reversed(changes):
                    variable.set(previous)
            finally:
                self._history_suspended = False
            self._sync_entry_baselines()
        return "break"

    def _shortcut_apply_all(self, _event=None) -> str:
        self.apply_first()
        return "break"

    def _shortcut_apply_by_stage_shift(self, _event=None) -> str:
        self.apply_first_by_stage_shift()
        return "break"

    def _shortcut_save(self, _event=None) -> str:
        self.save()
        return "break"

    def _dispatch_control_shortcut(self, event) -> str | None:
        action = {
            "z": self.undo_last,
            "a": self._shortcut_apply_all,
            "d": self._shortcut_apply_by_stage_shift,
            "s": self._shortcut_save,
        }.get(str(event.keysym).casefold())
        if action is None:
            return None
        return action(event)

    def destroy(self) -> None:
        if hasattr(self, "_shortcut_bindtag"):
            self.unbind_class(self._shortcut_bindtag, "<Control-KeyPress>")
        super().destroy()

    def _scroll_to_widget(self, widget) -> None:
        self.update_idletasks()
        body_height = max(self.body.winfo_height(), 1)
        viewport_height = max(self.canvas.winfo_height(), 1)
        top = widget.winfo_y()
        bottom = top + widget.winfo_height()
        current_top = self.canvas.canvasy(0)
        current_bottom = current_top + viewport_height
        if top < current_top:
            self.canvas.yview_moveto(max(0, top / body_height))
        elif bottom > current_bottom:
            self.canvas.yview_moveto(max(0, (bottom - viewport_height) / body_height))

    def _apply_propagated(self, by_stage_shift: bool) -> None:
        self._commit_active_entry()
        raw_rows = [
            (option, shift, tuple(variable.get() for variable in variables))
            for option, shift, variables in self.rows
        ]
        changes = []
        propagated = propagated_row_values(raw_rows, by_stage_shift)
        for (_, _, variables), values in zip(self.rows, propagated):
            for variable, value in zip(variables, values):
                if variable.get() != value:
                    changes.append((variable, variable.get(), value))
        self._history_suspended = True
        try:
            for variable, _previous, value in changes:
                variable.set(value)
        finally:
            self._history_suspended = False
        self._push_undo(changes)
        self._sync_entry_baselines()

    def apply_first(self) -> None:
        self._apply_propagated(by_stage_shift=False)
        if self.entry_widgets:
            self.after_idle(lambda: self._focus_entry(self.entry_widgets[-1]))

    def apply_first_by_stage_shift(self) -> None:
        self._apply_propagated(by_stage_shift=True)
        self.after_idle(self._focus_next_empty_entry)

    def _focus_next_empty_entry(self) -> None:
        if not self.entry_widgets:
            return
        target = next(
            (entry for entry in self.entry_widgets if not self.entry_variables[entry].get().strip()),
            self.entry_widgets[-1],
        )
        self._focus_entry(target)

    def scroll_with_mousewheel(self, event) -> str:
        delta = int(getattr(event, "delta", 0))
        if delta:
            direction = -1 if delta > 0 else 1
            steps = max(1, abs(delta) // 120)
            self.canvas.yview_scroll(direction * steps, "units")
        return "break"

    def save(self) -> None:
        self._commit_active_entry()
        offers = []
        try:
            for option, shift, variables in self.rows:
                monthly, discount, registration, seats = variables
                seats_value = parse_number(seats.get(), f"vagas de {option.grade} / {shift}")
                if not seats_value.is_integer():
                    raise ModelError(f"Vagas de {option.grade} / {shift} deve ser um número inteiro.")
                offer = Offer(
                    step=option.step,
                    grade=option.grade,
                    shift=shift,
                    monthly_fee=parse_number(monthly.get(), f"mensalidade de {option.grade} / {shift}"),
                    discount_percentage=parse_number(discount.get(), f"desconto de {option.grade} / {shift}"),
                    registration_fee=parse_number(registration.get(), f"matrícula de {option.grade} / {shift}"),
                    total_seats=int(seats_value),
                )
                validate_offer(offer)
                offers.append(offer)
        except ModelError as exc:
            messagebox.showerror("Verifique as ofertas", str(exc), parent=self)
            return
        self.on_save(tuple(offers))
        self.destroy()


class MSPApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Gerador MSP")
        set_window_icon(self, default=True)
        self.geometry("1380x840")
        self.minsize(1120, 740)
        self.configure(bg=BG)
        self.session = Session()
        self.last_output: Path | None = None
        self.grade_options: tuple[GradeOption, ...] = ()
        self.configured_offers: tuple[Offer, ...] = ()
        self._loading_lists = False
        self._configure_style()
        self._build_ui()
        self.bind_all("<MouseWheel>", self._route_mousewheel, add="+")

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground="#17202A", font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=CARD, foreground="#17202A", font=("Segoe UI", 10))
        style.configure("Group.TLabel", background=CARD, foreground="#2748B5", font=("Segoe UI Semibold", 10))
        style.configure("Title.TLabel", background=BG, foreground="#17202A", font=("Segoe UI Semibold", 21))
        style.configure("Section.TLabel", background=CARD, foreground="#17202A", font=("Segoe UI Semibold", 12))
        style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Success.TLabel", background=CARD, foreground=SUCCESS, font=("Segoe UI Semibold", 9))
        style.configure("Accent.TButton", background=ACCENT, foreground="white", font=("Segoe UI Semibold", 10), padding=(14, 9))
        style.map("Accent.TButton", background=[("active", "#2748B5")])
        style.configure("Secondary.TButton", font=("Segoe UI", 10), padding=(12, 8))
        style.configure("Treeview", rowheight=29, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 10))

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=18)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text="Gerador MSP", style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, text="Crie ofertas de várias escolas em uma única planilha.", foreground=MUTED).pack(anchor="w", pady=(1, 12))

        model = ttk.Frame(root, style="Card.TFrame", padding=14)
        model.pack(fill="x", pady=(0, 12))
        ttk.Label(model, text="1. Planilha modelo", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(model, text="Selecionar Planilha Modelo", style="Secondary.TButton", command=self.select_model).grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.model_label = ttk.Label(model, text="Nenhum modelo selecionado", style="Muted.TLabel")
        self.model_label.grid(row=1, column=1, sticky="w", padx=(14, 0), pady=(10, 0))
        self.metadata_status = ttk.Label(model, text="Metadata: aguardando modelo", style="Muted.TLabel")
        self.metadata_status.grid(row=2, column=1, sticky="w", padx=(14, 0), pady=(5, 0))
        model.columnconfigure(1, weight=1)

        middle = ttk.Frame(root)
        middle.pack(fill="both", expand=True)
        middle.columnconfigure(0, weight=3)
        middle.columnconfigure(1, weight=2)
        middle.rowconfigure(0, weight=1)
        form_card = ttk.Frame(middle, style="Card.TFrame")
        form_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        form_card.columnconfigure(0, weight=1)
        form_card.rowconfigure(0, weight=1)
        self.form_canvas = tk.Canvas(form_card, bg=CARD, highlightthickness=0)
        form_scrollbar = ttk.Scrollbar(form_card, orient="vertical", command=self.form_canvas.yview)
        self.form_canvas.configure(yscrollcommand=form_scrollbar.set)
        self.form_canvas.grid(row=0, column=0, sticky="nsew")
        form_scrollbar.grid(row=0, column=1, sticky="ns")
        form = ttk.Frame(self.form_canvas, style="Card.TFrame", padding=14)
        form_window = self.form_canvas.create_window((0, 0), window=form, anchor="nw")
        form.bind("<Configure>", lambda _event: self.form_canvas.configure(scrollregion=self.form_canvas.bbox("all")))
        self.form_canvas.bind("<Configure>", lambda event: self.form_canvas.itemconfigure(form_window, width=event.width))
        summary = ttk.Frame(middle, style="Card.TFrame", padding=14)
        summary.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._build_form(form)
        self._build_summary(summary)

    def _route_mousewheel(self, event) -> str | None:
        target = self.winfo_containing(event.x_root, event.y_root)
        if target is None:
            return None
        top = target.winfo_toplevel()
        if isinstance(top, OfferEditor):
            return top.scroll_with_mousewheel(event)
        canvas_path = str(self.form_canvas)
        target_path = str(target)
        if target_path == canvas_path or target_path.startswith(canvas_path + "."):
            delta = int(getattr(event, "delta", 0))
            if delta:
                direction = -1 if delta > 0 else 1
                steps = max(1, abs(delta) // 120)
                self.form_canvas.yview_scroll(direction * steps, "units")
            return "break"
        return None
        return "break"

    def _entry(self, parent, row: int, label: str, variable: tk.StringVar) -> ttk.Entry:
        ttk.Label(parent, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w", pady=4)
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, columnspan=3, sticky="ew", padx=(10, 0), pady=4)
        return entry

    def _build_form(self, parent) -> None:
        ttk.Label(parent, text="2. Nova escola", style="Section.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        self.name_var = tk.StringVar()
        self.codent_var = tk.StringVar()
        self.year_var = tk.StringVar(value="2027")
        self.offer_var = tk.StringVar(value="Normal")
        self.partnership_var = tk.StringVar()
        self.metadata_var = tk.StringVar()
        self.info_var = tk.StringVar()

        self.name_entry = self._entry(parent, 1, "Nome da Escola", self.name_var)
        self._entry(parent, 2, "Codent", self.codent_var)
        ttk.Label(parent, text="Ano Letivo", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=4)
        self.year_combo = ttk.Combobox(parent, textvariable=self.year_var, state="readonly", width=14)
        self.year_combo.grid(row=3, column=1, sticky="ew", padx=(10, 8), pady=4)
        ttk.Label(parent, text="Oferta", style="Card.TLabel").grid(row=3, column=2, sticky="w", pady=4)
        self.offer_combo = ttk.Combobox(parent, textvariable=self.offer_var, state="readonly", width=17)
        self.offer_combo.grid(row=3, column=3, sticky="ew", padx=(8, 0), pady=4)
        ttk.Label(parent, text="Parceria", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=4)
        self.partnership_combo = ttk.Combobox(parent, textvariable=self.partnership_var, state="readonly")
        self.partnership_combo.grid(row=4, column=1, columnspan=3, sticky="ew", padx=(10, 0), pady=4)
        ttk.Label(parent, text="Metadata", style="Card.TLabel").grid(row=5, column=0, sticky="w", pady=4)
        self.metadata_combo = ttk.Combobox(parent, textvariable=self.metadata_var, state="readonly")
        self.metadata_combo.grid(row=5, column=1, columnspan=3, sticky="ew", padx=(10, 0), pady=4)

        ttk.Label(parent, text="Etapa e turma (Ctrl+clique para várias)", style="Card.TLabel").grid(row=6, column=0, columnspan=4, sticky="w", pady=(8, 3))
        self.grades_list = tk.Listbox(parent, selectmode="extended", exportselection=False, height=8, font=("Segoe UI", 9), relief="solid", borderwidth=1)
        self.grades_list.grid(row=7, column=0, columnspan=4, sticky="nsew", pady=(0, 5))
        ttk.Label(parent, text="Turnos por etapa", style="Card.TLabel").grid(row=8, column=0, columnspan=4, sticky="w", pady=(5, 3))
        self.shift_matrix = StageShiftMatrix(parent, self._turns_changed)
        self.shift_matrix.grid(row=9, column=0, columnspan=4, sticky="nsew", pady=(0, 5))
        self.grades_list.bind("<<ListboxSelect>>", self._selection_changed)

        offer_row = ttk.Frame(parent, style="Card.TFrame")
        offer_row.grid(row=10, column=0, columnspan=4, sticky="ew", pady=(6, 4))
        self.offer_status = ttk.Label(offer_row, text="Valores das ofertas ainda não configurados", style="Muted.TLabel")
        self.offer_status.pack(side="left", fill="x", expand=True)
        self.configure_button = ttk.Button(offer_row, text="Configurar valores por oferta", style="Secondary.TButton", command=self.configure_offers)
        self.configure_button.pack(side="right")

        self._entry(parent, 11, "Informações adicionais", self.info_var)
        ttk.Button(parent, text="+ Adicionar Escola", style="Accent.TButton", command=self.add_school).grid(row=12, column=0, columnspan=4, sticky="ew", pady=(12, 0))
        for col in range(4):
            parent.columnconfigure(col, weight=1)
        parent.rowconfigure(7, minsize=155)

    def _build_summary(self, parent) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        ttk.Label(parent, text="3. Escolas adicionadas", style="Section.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))
        columns = ("school", "codent", "offers")
        self.tree = ttk.Treeview(parent, columns=columns, show="headings", selectmode="browse", height=8)
        self.tree.heading("school", text="Escola")
        self.tree.heading("codent", text="Codent")
        self.tree.heading("offers", text="Ofertas")
        self.tree.column("school", width=190, stretch=True)
        self.tree.column("codent", width=80, anchor="center")
        self.tree.column("offers", width=65, anchor="center")
        self.tree.grid(row=1, column=0, sticky="nsew")
        ttk.Button(parent, text="Remover selecionada", style="Secondary.TButton", command=self.remove_school).grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.total_label = ttk.Label(parent, text="0 escolas | 0 ofertas", style="Muted.TLabel")
        self.total_label.grid(row=3, column=0, sticky="w", pady=(12, 8))
        self.generate_button = ttk.Button(parent, text="Gerar Planilha", style="Accent.TButton", command=self.generate)
        self.generate_button.grid(row=4, column=0, sticky="ew")
        self.open_button = ttk.Button(parent, text="Abrir pasta MSPoutput", style="Secondary.TButton", command=self.open_output, state="disabled")
        self.open_button.grid(row=5, column=0, sticky="ew", pady=(8, 0))

    def select_model(self) -> None:
        path = filedialog.askopenfilename(title="Selecionar Planilha Modelo", filetypes=[("Planilhas Excel", "*.xlsx")])
        if not path:
            return
        try:
            info = self.session.set_model(path)
        except ModelError as exc:
            messagebox.showerror("Modelo inválido", str(exc))
            return
        self.model_label.configure(text=f"Modelo selecionado: {info.path.name}", style="Card.TLabel")
        self.metadata_status.configure(text=f"{len(info.metadata_options)} Metadata disponíveis ✓", style="Success.TLabel")
        self.year_combo["values"] = [str(v) for v in info.years]
        self.offer_combo["values"] = info.offer_types
        self.partnership_combo["values"] = [str(v) for v in info.partnerships]
        self.metadata_combo["values"] = info.metadata_options
        if self.year_var.get() not in self.year_combo["values"]:
            self.year_var.set(str(info.years[-1]))
        if self.offer_var.get() not in info.offer_types:
            self.offer_var.set(info.offer_types[0])
        if info.partnerships:
            self.partnership_var.set(str(info.partnerships[0]))
        self.metadata_var.set(info.metadata_options[0])
        self.grade_options = info.grade_options
        self._loading_lists = True
        self._set_list_values(self.grades_list, [option.label for option in self.grade_options])
        self.shift_matrix.set_shifts(info.shifts)
        self.shift_matrix.set_active_stages({})
        self._loading_lists = False
        self.configured_offers = ()
        self._update_offer_status()
        self._refresh_summary()

    @staticmethod
    def _set_list_values(widget: tk.Listbox, values) -> None:
        widget.delete(0, tk.END)
        for value in values:
            widget.insert(tk.END, value)

    def _selection_changed(self, _event=None) -> None:
        if self._loading_lists:
            return
        self.shift_matrix.set_active_stages(self._selected_stage_counts())
        self.configured_offers = ()
        self._update_offer_status()

    def _selected_options(self) -> tuple[GradeOption, ...]:
        return tuple(self.grade_options[i] for i in self.grades_list.curselection())

    def _selected_stage_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for option in self._selected_options():
            counts[option.step] = counts.get(option.step, 0) + 1
        return counts

    def _turns_changed(self) -> None:
        if self._loading_lists:
            return
        self.configured_offers = ()
        self._update_offer_status()

    def configure_offers(self) -> None:
        options = self._selected_options()
        if not options:
            messagebox.showwarning("Selecione turmas", "Selecione pelo menos uma etapa e turma.")
            return
        stage_shifts = self.shift_matrix.get_stage_shifts()
        missing_stages = [
            STAGE_SHORT_LABELS.get(stage, stage)
            for stage in self._selected_stage_counts()
            if not stage_shifts.get(stage)
        ]
        if missing_stages:
            messagebox.showwarning(
                "Selecione turnos",
                "Selecione pelo menos um turno para: " + ", ".join(missing_stages) + ".",
            )
            return
        combinations = order_offer_combinations(options, stage_shifts)
        OfferEditor(self, combinations, self.configured_offers, self._save_configured_offers)

    def _save_configured_offers(self, offers: tuple[Offer, ...]) -> None:
        self.configured_offers = offers
        self._update_offer_status()

    def _update_offer_status(self) -> None:
        if self.configured_offers:
            self.offer_status.configure(text=f"{len(self.configured_offers)} ofertas configuradas ✓", style="Success.TLabel")
            self.configure_button.configure(text="Editar valores por oferta")
        else:
            count = self.shift_matrix.total_offers()
            suffix = f" ({count} combinações)" if count else ""
            self.offer_status.configure(text=f"Valores ainda não configurados{suffix}", style="Muted.TLabel")
            self.configure_button.configure(text="Configurar valores por oferta")

    def _school_from_form(self) -> School:
        try:
            codent = int(self.codent_var.get().strip())
            year = int(self.year_var.get().strip())
            partnership = int(self.partnership_var.get().strip())
        except ValueError as exc:
            raise ModelError("Codent, ano e parceria devem ser numéricos.") from exc
        return School(
            name=self.name_var.get(),
            codent=codent,
            year=year,
            offer_type=self.offer_var.get(),
            partnership_type=partnership,
            metadata=self.metadata_var.get(),
            offers=self.configured_offers,
            additional_information=self.info_var.get(),
        )

    def add_school(self) -> None:
        if self.session.model is None:
            messagebox.showwarning("Selecione o modelo", "Selecione a planilha modelo antes de adicionar escolas.")
            return
        try:
            self.session.add_school(self._school_from_form())
        except ModelError as exc:
            messagebox.showerror("Verifique os campos", str(exc))
            return
        self._refresh_summary()
        self._clear_school_fields()
        self.name_entry.focus_set()

    def _clear_school_fields(self) -> None:
        for variable in (self.name_var, self.codent_var, self.info_var):
            variable.set("")
        self._loading_lists = True
        self.grades_list.selection_clear(0, tk.END)
        self.shift_matrix.set_active_stages({})
        self._loading_lists = False
        self.configured_offers = ()
        self._update_offer_status()

    def remove_school(self) -> None:
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("Remover escola", "Selecione uma escola da lista.")
            return
        self.session.remove_school(int(selected[0]))
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for index, school in enumerate(self.session.schools):
            self.tree.insert("", "end", iid=str(index), values=(school.name, school.codent, school.offer_count))
        count = len(self.session.schools)
        self.total_label.configure(text=f"{count} {'escola' if count == 1 else 'escolas'} | {self.session.offer_count} ofertas")

    def generate(self) -> None:
        if self.session.model is None:
            messagebox.showwarning("Selecione o modelo", "Selecione uma planilha modelo válida.")
            return
        if not self.session.schools:
            messagebox.showwarning("Adicione escolas", "Adicione pelo menos uma escola antes de gerar.")
            return
        summary = (
            f"Modelo: {self.session.model.path.name}\n\n"
            "Metadata: selecionado por escola ✓\n\n"
            f"Escolas: {len(self.session.schools)}\n"
            f"Ofertas: {self.session.offer_count}\n\n"
            "Gerar a planilha agora?"
        )
        if not messagebox.askokcancel("Confirmar geração", summary, icon="question"):
            return
        try:
            self.last_output = self.session.generate()
        except (ModelError, OSError, PermissionError) as exc:
            messagebox.showerror("Não foi possível gerar", str(exc))
            return
        self.open_button.configure(state="normal")
        messagebox.showinfo(
            "Planilha gerada com sucesso!",
            f"{len(self.session.schools)} escolas\n{self.session.offer_count} ofertas\n\n"
            f"Arquivo:\n{self.last_output.name}\n\nSalvo em:\n{self.last_output.parent}",
        )

    def open_output(self) -> None:
        if self.last_output:
            try:
                open_folder(self.last_output.parent)
            except OSError as exc:
                messagebox.showerror("Abrir pasta", str(exc))
