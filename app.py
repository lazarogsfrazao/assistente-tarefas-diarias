from __future__ import annotations

from datetime import datetime
from pathlib import Path
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from dados import (
    COMMON_CATEGORIES,
    DEFAULT_CATEGORY,
    MISSION_PERIODS,
    PRIORITIES,
    SHIFTS,
    DailyTaskManager,
    MemoryManager,
    Mission,
    MissionManager,
    ProfileManager,
    SettingsManager,
    TaskManager,
    build_daily_summary,
    format_date_br,
    resumir_contexto_para_ia,
    today_iso,
)
from ia_parser import (
    KEYRING_SERVICE_NAME,
    AcaoAssistenteIA,
    IAParserError,
    ResultadoAssistenteIA,
    origem_api_key,
    processar_comando_assistente,
    remover_api_key_keyring,
    salvar_api_key_keyring,
)
from tools import executar_tool
from voice_io import VoiceController, VoiceIOError, ouvir_uma_vez

WEEKDAYS_PT = (
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
)

MONTHS_PT = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)

THEMES: dict[str, dict[str, str]] = {
    # Paleta principal HUD vermelha escura (crimson_dark)
    "crimson_dark": {
        "bg": "#0D090A",
        "panel_bg": "#130C0E",
        "card": "#1B1114",
        "input_bg": "#221519",
        "border": "#331B20",
        "text": "#F5ECEE",
        "muted": "#A89197",
        "primary": "#C8373B",
        "primary_hover": "#DF484C",
        "primary_fg": "#FFFFFF",
        "danger": "#FF7A80",
        "danger_bg": "#36141A",
        "secondary_bg": "#24161A",
        "secondary_hover": "#341F25",
        "nav_bg": "#130C0E",
        "nav_hover": "#241519",
        "alta_fg": "#FF8B90",
        "alta_bg": "#2C1419",
        "media_fg": "#F2C078",
        "media_bg": "#261A15",
        "baixa_fg": "#8FD9A8",
        "baixa_bg": "#16241B",
        "done_fg": "#7C666C",
        "done_bg": "#150E10",
        "select_bg": "#4A1B21",
        "select_fg": "#F5ECEE",
        "comfort_btn_bg": "#2A161B",
        "comfort_btn_fg": "#F5ECEE",
        "banner_bg": "#2B1419",
        "banner_border": "#C8373B",
        "banner_fg": "#FAD6DA",
    },
    # Modo descanso dos olhos (escuro quente de baixa luz azul)
    "eye_comfort": {
        "bg": "#1D1B18",
        "panel_bg": "#171512",
        "card": "#27241F",
        "input_bg": "#312D27",
        "border": "#3E382F",
        "text": "#EBE3D5",
        "muted": "#ACA394",
        "primary": "#C98A4B",
        "primary_hover": "#B5783C",
        "primary_fg": "#1A1612",
        "danger": "#E88B84",
        "danger_bg": "#3B2624",
        "secondary_bg": "#332F29",
        "secondary_hover": "#403B33",
        "nav_bg": "#171512",
        "nav_hover": "#2A2620",
        "alta_fg": "#F2A59D",
        "alta_bg": "#372624",
        "media_fg": "#EAC681",
        "media_bg": "#352E21",
        "baixa_fg": "#A3D4AB",
        "baixa_bg": "#243127",
        "done_fg": "#827A6E",
        "done_bg": "#221F1B",
        "select_bg": "#4E3F2D",
        "select_fg": "#FAF3E8",
        "comfort_btn_bg": "#4A3A27",
        "comfort_btn_fg": "#F5D7A8",
        "banner_bg": "#3A2F1E",
        "banner_border": "#C98A4B",
        "banner_fg": "#F5D7A8",
    },
    "light": {
        "bg": "#F4F6FA",
        "panel_bg": "#EAF0F8",
        "card": "#FFFFFF",
        "input_bg": "#FFFFFF",
        "border": "#DCE3EE",
        "text": "#0F172A",
        "muted": "#64748B",
        "primary": "#C8373B",
        "primary_hover": "#B02C30",
        "primary_fg": "#FFFFFF",
        "danger": "#DC2626",
        "danger_bg": "#FEF2F2",
        "secondary_bg": "#E7EDF6",
        "secondary_hover": "#DAE3F0",
        "nav_bg": "#EAF0F8",
        "nav_hover": "#DCE5F2",
        "alta_fg": "#B91C1C",
        "alta_bg": "#FEF2F2",
        "media_fg": "#B45309",
        "media_bg": "#FFFBEB",
        "baixa_fg": "#15803D",
        "baixa_bg": "#F0FDF4",
        "done_fg": "#94A3B8",
        "done_bg": "#F8FAFC",
        "select_bg": "#FDE2E4",
        "select_fg": "#7F1D1D",
        "comfort_btn_bg": "#DCE6F4",
        "comfort_btn_fg": "#1E293B",
        "banner_bg": "#FEF3C7",
        "banner_border": "#F59E0B",
        "banner_fg": "#92400E",
    },
}

TASK_STATUS_OPTIONS: tuple[tuple[str, str], ...] = (
    ("todas", "Todas"),
    ("pendentes", "Pendentes"),
    ("concluidas", "Concluídas"),
    ("arquivadas", "Arquivadas"),
)

DAILY_STATUS_OPTIONS: tuple[tuple[str, str], ...] = (
    ("todas", "Todas"),
    ("pendentes", "Pendentes"),
    ("concluidas", "Feitas"),
)

MISSION_STATUS_OPTIONS: tuple[tuple[str, str], ...] = (
    ("todas", "Todas"),
    ("pendentes", "Pendente hoje"),
    ("validadas", "Validadas"),
)

TAB_TITLES: dict[str, str] = {
    "tasks": "Tarefas",
    "daily": "Tasks Diárias",
    "missions": "Missões",
    "briefing": "Briefing do Dia",
}

ACTION_TYPE_LABELS: dict[str, str] = {
    "criar": "Criar",
    "concluir": "Concluir",
    "reagendar": "Reagendar",
    "memorizar": "Memorizar",
    "responder": "Responder",
    "consultar_tool": "Ferramenta",
}


def format_today_pt() -> str:
    today = datetime.now()
    weekday = WEEKDAYS_PT[today.weekday()]
    month = MONTHS_PT[today.month - 1]
    return f"{weekday}, {today.day} de {month} de {today.year}"


def _center_dialog(dialog: tk.Toplevel, parent: tk.Misc) -> None:
    dialog.update_idletasks()
    width = dialog.winfo_width()
    height = dialog.winfo_height()
    parent_x = parent.winfo_rootx()
    parent_y = parent.winfo_rooty()
    parent_w = parent.winfo_width()
    parent_h = parent.winfo_height()
    pos_x = parent_x + max((parent_w - width) // 2, 0)
    pos_y = parent_y + max((parent_h - height) // 2, 0)
    dialog.geometry(f"+{pos_x}+{pos_y}")


# ----------------------------------------------------------------------
# MODAIS (CRIAÇÃO/EDIÇÃO, MISSÕES, PRÉVIA IA, PERFIL, MEMÓRIA, CHAVE IA)
# ----------------------------------------------------------------------
class EditItemDialog(tk.Toplevel):
    """Modal para criar ou editar tarefa / task diária (título, prioridade, turno e categoria)."""

    def __init__(
        self,
        parent: tk.Misc,
        title_text: str,
        priority: str,
        shift: str,
        dialog_title: str,
        colors: dict[str, str],
        category: str | None = None,
        confirm_label: str = "Salvar",
    ) -> None:
        super().__init__(parent)
        self.title(dialog_title)
        self.configure(bg=colors["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self._has_category = category is not None
        self.result: tuple[str, ...] | None = None
        self._title_var = tk.StringVar(value=title_text)
        self._priority_var = tk.StringVar(value=priority)
        self._shift_var = tk.StringVar(value=shift)
        self._category_var = tk.StringVar(value=category or DEFAULT_CATEGORY)

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=20,
            pady=18,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(card, text="Título", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self._entry = ttk.Entry(card, textvariable=self._title_var, width=48, font=("Segoe UI", 10))
        self._entry.pack(fill="x", pady=(6, 14))
        if title_text:
            self._entry.select_range(0, tk.END)

        fields_row = tk.Frame(card, bg=colors["card"])
        fields_row.pack(fill="x", pady=(0, 18))

        prio_col = tk.Frame(fields_row, bg=colors["card"])
        prio_col.pack(side="left", padx=(0, 14))
        tk.Label(prio_col, text="Prioridade", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Combobox(
            prio_col,
            textvariable=self._priority_var,
            values=PRIORITIES,
            state="readonly",
            width=12,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(6, 0))

        shift_col = tk.Frame(fields_row, bg=colors["card"])
        shift_col.pack(side="left", padx=(0, 14 if self._has_category else 0))
        tk.Label(shift_col, text="Turno", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Combobox(
            shift_col,
            textvariable=self._shift_var,
            values=SHIFTS,
            state="readonly",
            width=12,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(6, 0))

        if self._has_category:
            cat_col = tk.Frame(fields_row, bg=colors["card"])
            cat_col.pack(side="left")
            tk.Label(cat_col, text="Categoria", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
            ttk.Combobox(
                cat_col,
                textvariable=self._category_var,
                values=COMMON_CATEGORIES,
                state="normal",
                width=14,
                font=("Segoe UI", 10),
            ).pack(anchor="w", pady=(6, 0))

        buttons = tk.Frame(card, bg=colors["card"])
        buttons.pack(fill="x")

        tk.Button(
            buttons,
            text="Cancelar",
            command=self._cancel,
            bg=colors["secondary_bg"],
            fg=colors["text"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["text"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        tk.Button(
            buttons,
            text=confirm_label,
            command=self._save,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda _e: self._save())
        self.bind("<Escape>", lambda _e: self._cancel())

        _center_dialog(self, parent)
        self._entry.focus_set()

    def _save(self) -> None:
        cleaned = self._title_var.get().strip()
        if not cleaned:
            messagebox.showwarning("Título obrigatório", "Informe um título antes de salvar.", parent=self)
            self._entry.focus_set()
            return
        if self._has_category:
            cat = self._category_var.get().strip() or DEFAULT_CATEGORY
            self.result = (cleaned, self._priority_var.get(), self._shift_var.get(), cat)
        else:
            self.result = (cleaned, self._priority_var.get(), self._shift_var.get())
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class EditMissionDialog(tk.Toplevel):
    """Modal para criar ou editar uma missão (Diária, Semanal ou Mensal)."""

    def __init__(self, parent: tk.Misc, colors: dict[str, str], mission: Mission | None = None) -> None:
        super().__init__(parent)
        self.title("Editar missão" if mission else "Nova missão")
        self.configure(bg=colors["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.result: tuple[str, str, str, int | None] | None = None
        self._title_var = tk.StringVar(value=mission.title if mission else "")
        self._period_var = tk.StringVar(value=mission.period if mission else "Diária")
        self._priority_var = tk.StringVar(value=mission.priority if mission else "Média")
        self._target_var = tk.StringVar(
            value="" if (mission is None or mission.target_days is None) else str(mission.target_days)
        )

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=20,
            pady=18,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(card, text="Título da missão", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self._entry = ttk.Entry(card, textvariable=self._title_var, width=46, font=("Segoe UI", 10))
        self._entry.pack(fill="x", pady=(6, 12))
        if mission:
            self._entry.select_range(0, tk.END)

        row = tk.Frame(card, bg=colors["card"])
        row.pack(fill="x", pady=(0, 12))

        left = tk.Frame(row, bg=colors["card"])
        left.pack(side="left", padx=(0, 14))
        tk.Label(left, text="Periodicidade", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Combobox(
            left,
            textvariable=self._period_var,
            values=MISSION_PERIODS,
            state="readonly",
            width=14,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(4, 0))

        mid = tk.Frame(row, bg=colors["card"])
        mid.pack(side="left", padx=(0, 14))
        tk.Label(mid, text="Prioridade", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Combobox(
            mid,
            textvariable=self._priority_var,
            values=PRIORITIES,
            state="readonly",
            width=12,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(4, 0))

        right = tk.Frame(row, bg=colors["card"])
        right.pack(side="left")
        tk.Label(right, text="Meta de dias (opcional)", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Entry(right, textvariable=self._target_var, width=10, font=("Segoe UI", 10)).pack(anchor="w", pady=(4, 0))

        tk.Label(
            card,
            text="Se deixar a meta em branco: Diária = 1 dia, Semanal = 7 dias, Mensal = todos os dias do mês.",
            bg=colors["card"],
            fg=colors["muted"],
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(0, 16))

        buttons = tk.Frame(card, bg=colors["card"])
        buttons.pack(fill="x")

        tk.Button(
            buttons,
            text="Cancelar",
            command=self._cancel,
            bg=colors["secondary_bg"],
            fg=colors["text"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["text"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        tk.Button(
            buttons,
            text="Salvar alterações" if mission else "Adicionar missão",
            command=self._save,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda _e: self._save())
        self.bind("<Escape>", lambda _e: self._cancel())

        _center_dialog(self, parent)
        self._entry.focus_set()

    def _save(self) -> None:
        cleaned = self._title_var.get().strip()
        if not cleaned:
            messagebox.showwarning("Título obrigatório", "Informe o título da missão.", parent=self)
            self._entry.focus_set()
            return

        raw_target = self._target_var.get().strip()
        target_days: int | None = None
        if raw_target:
            try:
                parsed = int(raw_target)
                if parsed < 1:
                    raise ValueError
                target_days = parsed
            except ValueError:
                messagebox.showwarning(
                    "Meta inválida",
                    "A meta de dias deve ser um número inteiro maior ou igual a 1 (ou deixe em branco).",
                    parent=self,
                )
                return

        self.result = (cleaned, self._period_var.get(), self._priority_var.get(), target_days)
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class MissionEntryDialog(tk.Toplevel):
    """Modal para registrar/editar a entrada diária obrigatória de validação de uma missão."""

    def __init__(self, parent: tk.Misc, mission: Mission, colors: dict[str, str]) -> None:
        super().__init__(parent)
        self.title("Validação diária da missão")
        self.configure(bg=colors["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.action: str | None = None
        self.note: str = ""

        today = today_iso()
        existing_note = mission.entry_for(today) or ""

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=20,
            pady=18,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text=f"Missão ({mission.period}): {mission.title}",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 11, "bold"),
            wraplength=440,
            justify="left",
        ).pack(anchor="w")

        tk.Label(
            card,
            text=f"Data da validação: {format_date_br(today)}  •  Progresso: {mission.progress_label(today)}",
            bg=colors["card"],
            fg=colors["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(3, 12))

        tk.Label(
            card,
            text="Descreva o que você realizou hoje para validar esta missão:",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        self._text = tk.Text(
            card,
            width=52,
            height=5,
            wrap="word",
            bg=colors["input_bg"],
            fg=colors["text"],
            insertbackground=colors["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=colors["border"],
            highlightcolor=colors["primary"],
            font=("Segoe UI", 10),
            padx=8,
            pady=8,
        )
        self._text.pack(fill="x", pady=(6, 14))
        if existing_note:
            self._text.insert("1.0", existing_note)

        buttons = tk.Frame(card, bg=colors["card"])
        buttons.pack(fill="x")

        if existing_note:
            tk.Button(
                buttons,
                text="Remover entrada de hoje",
                command=self._remove,
                bg=colors["danger_bg"],
                fg=colors["danger"],
                activebackground=colors["secondary_hover"],
                activeforeground=colors["danger"],
                relief="flat",
                padx=12,
                pady=6,
                cursor="hand2",
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left")

        tk.Button(
            buttons,
            text="Cancelar",
            command=self._cancel,
            bg=colors["secondary_bg"],
            fg=colors["text"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["text"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        tk.Button(
            buttons,
            text="Validar entrada de hoje",
            command=self._save,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=(0, 8))

        self.bind("<Control-Return>", lambda _e: self._save())
        self.bind("<Escape>", lambda _e: self._cancel())

        _center_dialog(self, parent)
        self._text.focus_set()

    def _save(self) -> None:
        cleaned = self._text.get("1.0", tk.END).strip()
        if not cleaned:
            messagebox.showwarning(
                "Entrada obrigatória",
                "Escreva um registro do que você fez hoje para validar a missão.",
                parent=self,
            )
            self._text.focus_set()
            return
        self.action = "save"
        self.note = cleaned
        self.destroy()

    def _remove(self) -> None:
        self.action = "remove"
        self.destroy()

    def _cancel(self) -> None:
        self.action = None
        self.destroy()


class MissionHistoryDialog(tk.Toplevel):
    """Modal para visualizar o histórico de entradas diárias de validação de uma missão."""

    def __init__(self, parent: tk.Misc, mission: Mission, colors: dict[str, str]) -> None:
        super().__init__(parent)
        self.title("Histórico de validações")
        self.configure(bg=colors["bg"])
        self.minsize(500, 360)
        self.transient(parent)
        self.grab_set()

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=18,
            pady=16,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text=f"{mission.title} ({mission.period})",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")

        tk.Label(
            card,
            text=f"Total de entradas registradas: {len(mission.entries)}  •  Período atual: {mission.progress_label()}",
            bg=colors["card"],
            fg=colors["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(2, 12))

        text_frame = tk.Frame(card, bg=colors["card"])
        text_frame.pack(fill="both", expand=True)

        text_box = tk.Text(
            text_frame,
            wrap="word",
            bg=colors["input_bg"],
            fg=colors["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=colors["border"],
            font=("Segoe UI", 10),
            padx=10,
            pady=10,
        )
        scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=text_box.yview)
        text_box.configure(yscrollcommand=scrollbar.set)
        text_box.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        if not mission.entries:
            text_box.insert("1.0", "Nenhuma entrada de validação registrada ainda para esta missão.")
        else:
            lines: list[str] = []
            for day_str in sorted(mission.entries.keys(), reverse=True):
                lines.append(f"[{format_date_br(day_str)}]\n{mission.entries[day_str]}\n")
            text_box.insert("1.0", "\n".join(lines).strip())
        text_box.configure(state="disabled")

        tk.Button(
            card,
            text="Fechar",
            command=self.destroy,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="e", pady=(12, 0))

        self.bind("<Escape>", lambda _e: self.destroy())
        _center_dialog(self, parent)


class AIPreviewDialog(tk.Toplevel):
    """Prévia para revisar apenas ações de mutação (criar/concluir/reagendar/memorizar); ignora consultar_tool."""

    def __init__(
        self,
        parent: tk.Misc,
        resultado: ResultadoAssistenteIA,
        colors: dict[str, str],
        task_manager: TaskManager | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Confirmar ações do Assistente IA")
        self.configure(bg=colors["bg"])
        self.minsize(780, 460)
        self.transient(parent)
        self.grab_set()

        self.resultado = resultado
        self._task_manager = task_manager
        self._acoes = [a for a in resultado.acoes if a.tipo in ("criar", "concluir", "reagendar", "memorizar")]
        self._included = [True] * len(self._acoes)
        self.selected_actions: list[AcaoAssistenteIA] | None = None

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=18,
            pady=16,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text="Revise as ações sugeridas pelo Assistente IA",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")

        if resultado.origem == "ia":
            badge_bg = colors["baixa_bg"]
            badge_fg = colors["baixa_fg"]
            badge_border = colors["baixa_fg"]
            status_title = "Origem: ia — Gerado online com Google Gemini (com contexto e perfil)"
            status_detail = resultado.mensagem_assistente
        else:
            badge_bg = colors["banner_bg"]
            badge_fg = colors["banner_fg"]
            badge_border = colors["banner_border"]
            status_title = "Origem: offline_fallback — Gerado localmente (modo offline)"
            motivo = resultado.motivo_fallback or "API indisponível; comando interpretado localmente."
            status_detail = f"{motivo}\n{resultado.mensagem_assistente}"

        status_banner = tk.Frame(
            card,
            bg=badge_bg,
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground=badge_border,
        )
        status_banner.pack(fill="x", pady=(10, 10))

        self.status_label = tk.Label(
            status_banner,
            text=status_title,
            bg=badge_bg,
            fg=badge_fg,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.status_label.pack(anchor="w")

        tk.Label(
            status_banner,
            text=status_detail,
            bg=badge_bg,
            fg=badge_fg,
            font=("Segoe UI", 8),
            anchor="w",
            wraplength=700,
            justify="left",
        ).pack(anchor="w", pady=(2, 0))

        tk.Label(
            card,
            text="Clique em ☑/☐ para marcar quais ações deseja aplicar via dados.py.",
            bg=colors["card"],
            fg=colors["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(0, 8))

        list_frame = tk.Frame(card, bg=colors["card"], highlightthickness=1, highlightbackground=colors["border"])
        list_frame.pack(fill="both", expand=True)

        self._tree = ttk.Treeview(
            list_frame,
            columns=("include", "acao", "titulo", "detalhes"),
            show="headings",
            selectmode="browse",
        )
        self._tree.heading("include", text="Aplicar", anchor="center")
        self._tree.heading("acao", text="Ação", anchor="center")
        self._tree.heading("titulo", text="Tarefa", anchor="w")
        self._tree.heading("detalhes", text="Detalhes", anchor="w")

        self._tree.column("include", width=62, minwidth=54, anchor="center", stretch=False)
        self._tree.column("acao", width=100, minwidth=85, anchor="center", stretch=False)
        self._tree.column("titulo", width=310, minwidth=170, anchor="w", stretch=True)
        self._tree.column("detalhes", width=260, minwidth=160, anchor="w", stretch=True)

        self._tree.tag_configure("criar", foreground=colors["baixa_fg"], background=colors["baixa_bg"])
        self._tree.tag_configure("concluir", foreground=colors["select_fg"], background=colors["select_bg"])
        self._tree.tag_configure("reagendar", foreground=colors["media_fg"], background=colors["media_bg"])
        self._tree.tag_configure("memorizar", foreground=colors["select_fg"], background=colors["select_bg"])
        self._tree.tag_configure("desmarcada", foreground=colors["done_fg"], background=colors["done_bg"])

        sb = ttk.Scrollbar(list_frame, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self._tree.bind("<Button-1>", self._on_click)
        self._tree.bind("<space>", self._on_space)

        buttons = tk.Frame(card, bg=colors["card"])
        buttons.pack(fill="x", pady=(14, 0))

        tk.Button(
            buttons,
            text="Cancelar",
            command=self._cancel,
            bg=colors["secondary_bg"],
            fg=colors["text"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["text"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        self._confirm_btn = tk.Button(
            buttons,
            text="",
            command=self._confirm,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        )
        self._confirm_btn.pack(side="right", padx=(0, 8))

        self._render_rows()
        self.bind("<Escape>", lambda _e: self._cancel())
        _center_dialog(self, parent)

    def _describe_action(self, acao: AcaoAssistenteIA) -> tuple[str, str]:
        if acao.tipo == "criar":
            parts = [
                acao.prioridade or "Média",
                acao.turno or "Manhã",
                acao.categoria or DEFAULT_CATEGORY,
            ]
            if acao.nova_data:
                parts.append(format_date_br(acao.nova_data))
            return acao.titulo or "(Sem título)", " • ".join(parts)

        if acao.tipo == "memorizar":
            tag = acao.categoria or "Fato"
            return acao.titulo or "(Sem conteúdo)", f"Salvar em memory_store.json ({tag})"

        target_title = acao.titulo or acao.task_id or "(Tarefa não especificada)"
        found = (
            self._task_manager.find_task_by_id_or_title(acao.task_id, acao.titulo)
            if self._task_manager is not None
            else None
        )
        if found is not None:
            target_title = found.title

        if acao.tipo == "concluir":
            detail = "Marcar como concluída hoje" if found is not None or self._task_manager is None else "Tarefa não encontrada na lista ativa"
            return target_title, detail

        if acao.tipo == "reagendar":
            changes: list[str] = []
            if acao.turno:
                changes.append(f"Turno → {acao.turno}")
            if acao.nova_data:
                changes.append(f"Data → {format_date_br(acao.nova_data)}")
            if acao.prioridade:
                changes.append(f"Prioridade → {acao.prioridade}")
            detail = " • ".join(changes) if changes else "Reagendar"
            if found is None and self._task_manager is not None:
                detail = f"Não encontrada ({detail})"
            return target_title, detail

        return target_title, acao.mensagem_assistente or ""

    def _render_rows(self) -> None:
        for item_id in self._tree.get_children():
            self._tree.delete(item_id)

        selected_count = 0
        for idx, acao in enumerate(self._acoes):
            checked = self._included[idx]
            if checked:
                selected_count += 1
            symbol = "☑" if checked else "☐"
            titulo, detalhes = self._describe_action(acao)
            tag = acao.tipo if checked else "desmarcada"
            self._tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(symbol, ACTION_TYPE_LABELS.get(acao.tipo, acao.tipo), titulo, detalhes),
                tags=(tag,),
            )

        self._confirm_btn.configure(
            text=f"Confirmar e aplicar ({selected_count})",
            state="normal" if selected_count > 0 else "disabled",
        )

    def _toggle_index(self, idx: int) -> None:
        self._included[idx] = not self._included[idx]
        self._render_rows()
        self._tree.selection_set(str(idx))

    def _on_click(self, event: tk.Event) -> str | None:
        row_id = self._tree.identify_row(event.y)
        if row_id and self._tree.identify_region(event.x, event.y) == "cell":
            self._toggle_index(int(row_id))
            return "break"
        return None

    def _on_space(self, _event: tk.Event) -> str:
        sel = self._tree.selection()
        if sel:
            self._toggle_index(int(sel[0]))
        return "break"

    def _confirm(self) -> None:
        chosen = [a for idx, a in enumerate(self._acoes) if self._included[idx]]
        if not chosen:
            return
        self.selected_actions = chosen
        self.destroy()

    def _cancel(self) -> None:
        self.selected_actions = None
        self.destroy()


class ProfileDialog(tk.Toplevel):
    """Modal para editar a memória de preferências do usuário (perfil_usuario.json)."""

    def __init__(self, parent: tk.Misc, profile_manager: ProfileManager, colors: dict[str, str]) -> None:
        super().__init__(parent)
        self.title("Perfil e Preferências para IA")
        self.configure(bg=colors["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self._profile_manager = profile_manager
        self.saved = False
        profile = profile_manager.get_profile()

        self._rotina_var = tk.StringVar(value=profile.get("rotina", ""))
        self._foco_var = tk.StringVar(value=profile.get("horarios_foco", ""))
        self._obs_var = tk.StringVar(value=profile.get("observacoes", ""))
        prefs = profile.get("turnos_preferidos", {})
        self._cat_vars: dict[str, tk.StringVar] = {}

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=20,
            pady=18,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text="Memória de preferências (perfil_usuario.json)",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w")

        tk.Label(
            card,
            text="A IA usa essas preferências para escolher melhor prioridades e turnos das suas tarefas.",
            bg=colors["card"],
            fg=colors["muted"],
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 12))

        tk.Label(card, text="Sua rotina geral", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Entry(card, textvariable=self._rotina_var, width=58, font=("Segoe UI", 9)).pack(fill="x", pady=(4, 10))

        tk.Label(card, text="Horários de foco", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Entry(card, textvariable=self._foco_var, width=58, font=("Segoe UI", 9)).pack(fill="x", pady=(4, 10))

        tk.Label(card, text="Turnos preferidos por categoria", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 6))
        grid = tk.Frame(card, bg=colors["card"])
        grid.pack(fill="x", pady=(0, 10))

        cats = ("Trabalho", "Finanças", "Estudos", "Saúde", "Casa", "Pessoal")
        for idx, cat in enumerate(cats):
            row_i = idx // 3
            col_i = idx % 3
            cell = tk.Frame(grid, bg=colors["card"])
            cell.grid(row=row_i, column=col_i, sticky="w", padx=(0, 14), pady=(0, 6))
            tk.Label(cell, text=cat, bg=colors["card"], fg=colors["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w")
            var = tk.StringVar(value=prefs.get(cat, "Manhã"))
            self._cat_vars[cat] = var
            ttk.Combobox(cell, textvariable=var, values=SHIFTS, state="readonly", width=10, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))

        tk.Label(card, text="Observações extras para o assistente", bg=colors["card"], fg=colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Entry(card, textvariable=self._obs_var, width=58, font=("Segoe UI", 9)).pack(fill="x", pady=(4, 14))

        buttons = tk.Frame(card, bg=colors["card"])
        buttons.pack(fill="x")

        tk.Button(
            buttons,
            text="Cancelar",
            command=self.destroy,
            bg=colors["secondary_bg"],
            fg=colors["text"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["text"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        tk.Button(
            buttons,
            text="Salvar perfil",
            command=self._save,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        _center_dialog(self, parent)

    def _save(self) -> None:
        turnos = {cat: var.get() for cat, var in self._cat_vars.items()}
        self._profile_manager.update_profile(
            rotina=self._rotina_var.get(),
            horarios_foco=self._foco_var.get(),
            turnos_preferidos=turnos,
            observacoes=self._obs_var.get(),
        )
        self.saved = True
        self.destroy()


class MemoryDialog(tk.Toplevel):
    """Modal para gerenciar fatos e lembretes curtos em memory_store.json."""

    def __init__(self, parent: tk.Misc, memory_manager: MemoryManager, colors: dict[str, str]) -> None:
        super().__init__(parent)
        self.title("Memória Curta do Assistente (memory_store.json)")
        self.configure(bg=colors["bg"])
        self.minsize(640, 420)
        self.transient(parent)
        self.grab_set()

        self._memory_manager = memory_manager
        self._content_var = tk.StringVar()
        self._tag_var = tk.StringVar(value="Fato")

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=18,
            pady=16,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text="Memória curta de fatos e lembretes",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w")

        tk.Label(
            card,
            text="Esses itens são deduplicados e consultados automaticamente antes de chamar o Gemini.",
            bg=colors["card"],
            fg=colors["muted"],
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(2, 10))

        add_row = tk.Frame(card, bg=colors["card"])
        add_row.pack(fill="x", pady=(0, 10))

        self._entry = ttk.Entry(add_row, textvariable=self._content_var, font=("Segoe UI", 9))
        self._entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._entry.bind("<Return>", lambda _e: self._add_item())

        ttk.Combobox(
            add_row,
            textvariable=self._tag_var,
            values=("Fato", "Lembrete", "Preferência"),
            state="readonly",
            width=11,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            add_row,
            text="+ Guardar",
            command=self._add_item,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        list_frame = tk.Frame(card, bg=colors["card"], highlightthickness=1, highlightbackground=colors["border"])
        list_frame.pack(fill="both", expand=True)

        self._tree = ttk.Treeview(
            list_frame,
            columns=("tag", "content", "created_at"),
            show="headings",
            selectmode="browse",
        )
        self._tree.heading("tag", text="Tipo", anchor="center")
        self._tree.heading("content", text="Fato / Lembrete", anchor="w")
        self._tree.heading("created_at", text="Salvo em", anchor="center")

        self._tree.column("tag", width=95, minwidth=80, anchor="center", stretch=False)
        self._tree.column("content", width=360, minwidth=200, anchor="w", stretch=True)
        self._tree.column("created_at", width=130, minwidth=110, anchor="center", stretch=False)

        sb = ttk.Scrollbar(list_frame, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        footer = tk.Frame(card, bg=colors["card"])
        footer.pack(fill="x", pady=(12, 0))

        tk.Button(
            footer,
            text="Excluir selecionado",
            command=self._delete_selected,
            bg=colors["danger_bg"],
            fg=colors["danger"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["danger"],
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        tk.Button(
            footer,
            text="Fechar",
            command=self.destroy,
            bg=colors["secondary_bg"],
            fg=colors["text"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["text"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        self._render()
        self.bind("<Escape>", lambda _e: self.destroy())
        _center_dialog(self, parent)
        self._entry.focus_set()

    def _render(self) -> None:
        for item_id in self._tree.get_children():
            self._tree.delete(item_id)
        for item in self._memory_manager.list_memories():
            self._tree.insert("", "end", iid=item.id, values=(item.tag, item.content, item.created_at))

    def _add_item(self) -> None:
        text = self._content_var.get().strip()
        if not text:
            return
        self._memory_manager.add_memory(text, tag=self._tag_var.get())
        self._content_var.set("")
        self._render()

    def _delete_selected(self) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        self._memory_manager.delete_memory(sel[0])
        self._render()


class APIKeyDialog(tk.Toplevel):
    """Modal seguro para salvar ou remover GEMINI_API_KEY no keyring do sistema."""

    def __init__(self, parent: tk.Misc, colors: dict[str, str]) -> None:
        super().__init__(parent)
        self.title("Configurar chave Gemini (Keyring)")
        self.configure(bg=colors["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.changed = False
        self._key_var = tk.StringVar()
        self._show_var = tk.BooleanVar(value=False)

        source = origem_api_key()
        if source == "ambiente":
            status_text = "Gemini: configurada via variável de ambiente (GEMINI_API_KEY)."
        elif source == "keyring":
            status_text = f"Gemini: salva no cofre do Windows (keyring: {KEYRING_SERVICE_NAME})."
        else:
            status_text = "Gemini: não configurada (o app continua funcionando em modo offline)."

        card = tk.Frame(
            self,
            bg=colors["card"],
            padx=20,
            pady=18,
            highlightthickness=1,
            highlightbackground=colors["border"],
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text="Chave de API do Google Gemini",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w")

        tk.Label(card, text=status_text, bg=colors["card"], fg=colors["muted"], font=("Segoe UI", 8)).pack(anchor="w", pady=(3, 10))

        tk.Label(
            card,
            text="Cole sua GEMINI_API_KEY (obtida em aistudio.google.com/apikey):",
            bg=colors["card"],
            fg=colors["text"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        self._entry = ttk.Entry(card, textvariable=self._key_var, width=48, show="•", font=("Segoe UI", 10))
        self._entry.pack(fill="x", pady=(4, 6))

        tk.Checkbutton(
            card,
            text="Mostrar chave",
            variable=self._show_var,
            command=self._toggle_visibility,
            bg=colors["card"],
            fg=colors["muted"],
            activebackground=colors["card"],
            activeforeground=colors["text"],
            selectcolor=colors["input_bg"],
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(0, 8))

        tk.Label(
            card,
            text=f"A chave é gravada apenas no keyring ({KEYRING_SERVICE_NAME}) e nunca nos arquivos JSON. Clima usa Open-Meteo sem chave.",
            bg=colors["card"],
            fg=colors["muted"],
            font=("Segoe UI", 8),
            wraplength=430,
            justify="left",
        ).pack(anchor="w", pady=(0, 14))

        buttons = tk.Frame(card, bg=colors["card"])
        buttons.pack(fill="x")

        if source == "keyring":
            tk.Button(
                buttons,
                text="Remover do keyring",
                command=self._remove,
                bg=colors["danger_bg"],
                fg=colors["danger"],
                activebackground=colors["secondary_hover"],
                activeforeground=colors["danger"],
                relief="flat",
                padx=12,
                pady=6,
                cursor="hand2",
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left")

        tk.Button(
            buttons,
            text="Cancelar",
            command=self.destroy,
            bg=colors["secondary_bg"],
            fg=colors["text"],
            activebackground=colors["secondary_hover"],
            activeforeground=colors["text"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        tk.Button(
            buttons,
            text="Salvar no keyring",
            command=self._save,
            bg=colors["primary"],
            fg=colors["primary_fg"],
            activebackground=colors["primary_hover"],
            activeforeground=colors["primary_fg"],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda _e: self._save())
        self.bind("<Escape>", lambda _e: self.destroy())

        _center_dialog(self, parent)
        self._entry.focus_set()

    def _toggle_visibility(self) -> None:
        self._entry.configure(show="" if self._show_var.get() else "•")

    def _save(self) -> None:
        gemini_key = self._key_var.get().strip()
        if not gemini_key:
            messagebox.showwarning("Chave obrigatória", "Cole sua GEMINI_API_KEY antes de salvar.", parent=self)
            self._entry.focus_set()
            return
        try:
            salvar_api_key_keyring(gemini_key)
        except Exception as exc:
            messagebox.showerror("Erro ao salvar chave", f"Não foi possível salvar no keyring:\n{exc}", parent=self)
            return
        self.changed = True
        messagebox.showinfo("Chave salva", "GEMINI_API_KEY salva com segurança no keyring!", parent=self)
        self.destroy()

    def _remove(self) -> None:
        if not messagebox.askyesno("Remover chave", "Deseja remover a GEMINI_API_KEY salva no keyring?", parent=self):
            return
        remover_api_key_keyring()
        self.changed = True
        messagebox.showinfo("Chave removida", "Chave removida do keyring.", parent=self)
        self.destroy()


# ----------------------------------------------------------------------
# APLICAÇÃO PRINCIPAL — LAYOUT HUD 3 COLUNAS (CRIMSON DARK)
# ----------------------------------------------------------------------
class TaskApp(tk.Tk):
    """Layout HUD 3 colunas: Sidebar (~210px) + Centro expansível + Assistente lateral (~305px)."""

    def __init__(
        self,
        task_manager: TaskManager,
        daily_manager: DailyTaskManager | None = None,
        mission_manager: MissionManager | None = None,
        settings_manager: SettingsManager | None = None,
        profile_manager: ProfileManager | None = None,
        memory_manager: MemoryManager | None = None,
    ) -> None:
        super().__init__()
        self.task_manager = task_manager
        self.daily_manager = daily_manager or DailyTaskManager()
        self.mission_manager = mission_manager or MissionManager()
        self.settings = settings_manager or SettingsManager()
        self.profile_manager = profile_manager or ProfileManager()
        self.memory_manager = memory_manager or MemoryManager()
        self._voice = VoiceController()

        self._active_tab = "tasks"  # "tasks" | "daily" | "missions" | "briefing"
        self._theme_name = self.settings.theme if self.settings.theme in THEMES else "crimson_dark"
        self._ai_running = False
        self._voice_listening = False
        self._assistant_last_origin: str | None = None
        self._nokey_dismissed = False

        # Controles opcionais de voz — desligados por padrão
        self._voice_input_enabled = False
        self._tts_enabled = False

        self.title("Minhas Tarefas Diárias — Crimson HUD")
        self.minsize(1120, 680)
        self._center_window(1280, 760)
        self._load_app_icon()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Filtros - Tarefas
        self._task_status_filter = "todas"
        self._task_priority_filter_var = tk.StringVar(value="Todas")
        self._task_shift_filter_var = tk.StringVar(value="Todos")
        self._task_search_var = tk.StringVar()
        self._task_search_var.trace_add("write", lambda *_args: self.refresh_all())

        # Filtros - Tasks Diárias
        self._daily_status_filter = "todas"
        self._daily_priority_filter_var = tk.StringVar(value="Todas")
        self._daily_shift_filter_var = tk.StringVar(value="Todos")
        self._daily_search_var = tk.StringVar()
        self._daily_search_var.trace_add("write", lambda *_args: self.refresh_all())

        # Filtros - Missões
        self._mission_status_filter = "todas"
        self._mission_period_filter_var = tk.StringVar(value="Todas")
        self._mission_search_var = tk.StringVar()
        self._mission_search_var.trace_add("write", lambda *_args: self.refresh_all())

        # Coleções para re-tematização instantânea
        self._bg_widgets: list[tk.Widget] = []
        self._panel_widgets: list[tk.Widget] = []
        self._panel_text_labels: list[tk.Label] = []
        self._panel_muted_labels: list[tk.Label] = []
        self._dividers: list[tk.Frame] = []
        self._card_widgets: list[tk.Widget] = []
        self._card_containers: list[tk.Frame] = []
        self._text_labels: list[tk.Label] = []
        self._muted_labels: list[tk.Label] = []
        self._card_text_labels: list[tk.Label] = []
        self._card_muted_labels: list[tk.Label] = []
        self._card_accent_labels: list[tk.Label] = []
        self._primary_buttons: list[tk.Button] = []
        self._secondary_buttons: list[tk.Button] = []
        self._danger_buttons: list[tk.Button] = []

        self._nav_buttons: dict[str, tk.Button] = {}
        self._tab_frames: dict[str, tk.Frame] = {}
        self._task_filter_buttons: dict[str, tk.Button] = {}
        self._daily_filter_buttons: dict[str, tk.Button] = {}
        self._mission_filter_buttons: dict[str, tk.Button] = {}

        self._style = ttk.Style(self)
        if "clam" in self._style.theme_names():
            self._style.theme_use("clam")

        self._build_layout()
        self._apply_theme()
        self.switch_tab("tasks")

    @property
    def colors(self) -> dict[str, str]:
        return THEMES.get(self._theme_name, THEMES["crimson_dark"])

    def _load_app_icon(self) -> None:
        icon_path = Path(__file__).resolve().parent / "app.ico"
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except tk.TclError:
                pass

    def _center_window(self, width: int, height: int) -> None:
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        pos_x = max((screen_w - width) // 2, 0)
        pos_y = max((screen_h - height) // 2, 0)
        self.geometry(f"{width}x{height}+{pos_x}+{pos_y}")

    def _make_bg_frame(self, parent: tk.Misc, **kwargs) -> tk.Frame:
        frame = tk.Frame(parent, **kwargs)
        self._bg_widgets.append(frame)
        return frame

    def _make_panel_frame(self, parent: tk.Misc, **kwargs) -> tk.Frame:
        frame = tk.Frame(parent, **kwargs)
        self._panel_widgets.append(frame)
        return frame

    def _make_card_frame(self, parent: tk.Misc, **kwargs) -> tk.Frame:
        frame = tk.Frame(parent, highlightthickness=1, **kwargs)
        self._card_containers.append(frame)
        self._card_widgets.append(frame)
        return frame

    def _make_divider(self, parent: tk.Misc, **kwargs) -> tk.Frame:
        div = tk.Frame(parent, **kwargs)
        self._dividers.append(div)
        return div

    def _make_label(
        self,
        parent: tk.Misc,
        text: str,
        font,
        role: str = "text",
        surface: str = "bg",
        **kwargs,
    ) -> tk.Label:
        label = tk.Label(parent, text=text, font=font, **kwargs)
        if surface == "panel":
            if role == "text":
                self._panel_text_labels.append(label)
            else:
                self._panel_muted_labels.append(label)
        elif surface == "card":
            if role == "accent":
                self._card_accent_labels.append(label)
            elif role == "text":
                self._card_text_labels.append(label)
            else:
                self._card_muted_labels.append(label)
        else:
            if role == "text":
                self._text_labels.append(label)
            else:
                self._muted_labels.append(label)
        return label

    def _make_button(
        self,
        parent: tk.Misc,
        text: str,
        command,
        variant: str = "secondary",
        padx: int = 12,
        pady: int = 6,
        **kwargs,
    ) -> tk.Button:
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            relief="flat",
            padx=padx,
            pady=pady,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
            **kwargs,
        )
        if variant == "primary":
            self._primary_buttons.append(btn)
        elif variant == "danger":
            self._danger_buttons.append(btn)
        else:
            self._secondary_buttons.append(btn)
        return btn

    # ------------------------------------------------------------------
    # ESTRUTURA HUD 3 COLUNAS: SIDEBAR (~210px) | CENTRO | ASSISTENTE (~305px)
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        self._shell = self._make_bg_frame(self)
        self._shell.pack(fill="both", expand=True)

        # COLUNA 1: Sidebar esquerda fixa (~210px)
        self._build_sidebar(self._shell)
        self._make_divider(self._shell, width=1).pack(side="left", fill="y")

        # COLUNA 3: Painel lateral do assistente fixo à direita (~305px)
        self._build_right_assistant_sidebar(self._shell)
        self._make_divider(self._shell, width=1).pack(side="right", fill="y")

        # COLUNA 2: Área central expansível
        self._main_area = self._make_bg_frame(self._shell, padx=16, pady=12)
        self._main_area.pack(side="left", fill="both", expand=True)

        # Cabeçalho compacto de 1 linha no topo central
        self._build_compact_header(self._main_area)

        # Banners não bloqueantes (ausência de chave + check-in diário)
        self._build_nokey_banner(self._main_area)
        self._build_checkin_banner(self._main_area)

        # 3 Cartões de resumo no topo central (sempre visíveis!)
        self._build_top_summary_cards(self._main_area)

        # Área central da Treeview / aba ativa
        self._content_host = self._make_bg_frame(self._main_area)
        self._content_host.pack(fill="both", expand=True)

        self._tab_frames["tasks"] = self._build_tasks_tab(self._content_host)
        self._tab_frames["daily"] = self._build_daily_tab(self._content_host)
        self._tab_frames["missions"] = self._build_missions_tab(self._content_host)
        self._tab_frames["briefing"] = self._build_briefing_tab(self._content_host)

    # ------------------------------------------------------------------
    # COLUNA 1: SIDEBAR ESQUERDA (~210px) + PROGRESSO DO DIA
    # ------------------------------------------------------------------
    def _build_sidebar(self, parent: tk.Frame) -> None:
        self._sidebar = self._make_panel_frame(parent, width=210, padx=14, pady=14)
        self._sidebar.pack(side="left", fill="y")
        self._sidebar.pack_propagate(False)

        # Branding HUD
        brand = self._make_panel_frame(self._sidebar)
        brand.pack(fill="x", pady=(0, 14))
        self._make_label(brand, "CRIMSON HUD", ("Segoe UI", 12, "bold"), role="text", surface="panel", anchor="w").pack(fill="x")
        self._make_label(brand, "Assistente Pessoal", ("Segoe UI", 8), role="muted", surface="panel", anchor="w").pack(fill="x", pady=(1, 0))

        # Navegação principal
        self._make_label(self._sidebar, "NAVEGAÇÃO", ("Segoe UI", 8, "bold"), role="muted", surface="panel", anchor="w").pack(fill="x", pady=(0, 5))

        nav_items = (
            ("tasks", "Tarefas"),
            ("daily", "Tasks Diárias"),
            ("missions", "Missões"),
            ("briefing", "Briefing"),
        )
        for key, label in nav_items:
            btn = tk.Button(
                self._sidebar,
                text=label,
                command=lambda k=key: self.switch_tab(k),
                relief="flat",
                anchor="w",
                padx=12,
                pady=8,
                cursor="hand2",
                font=("Segoe UI", 9, "bold"),
            )
            btn.pack(fill="x", pady=(0, 4))
            self._nav_buttons[key] = btn

        # Card de Progresso do Dia na sidebar
        progress_card = self._make_card_frame(self._sidebar, padx=11, pady=10)
        progress_card.pack(fill="x", pady=(14, 0))

        prog_top = tk.Frame(progress_card)
        prog_top.pack(fill="x")
        self._card_widgets.append(prog_top)

        self._make_label(prog_top, "PROGRESSO DO DIA", ("Segoe UI", 8, "bold"), role="muted", surface="card").pack(side="left")
        self._sidebar_pct_label = self._make_label(prog_top, "0%", ("Segoe UI", 11, "bold"), role="accent", surface="card")
        self._sidebar_pct_label.pack(side="right")

        self._progress = ttk.Progressbar(
            progress_card,
            style="Tasks.Horizontal.TProgressbar",
            mode="determinate",
            maximum=100,
        )
        self._progress.pack(fill="x", pady=(7, 5))

        self._sidebar_progress_detail = self._make_label(
            progress_card,
            "0 de 0 concluídas hoje",
            ("Segoe UI", 8),
            role="muted",
            surface="card",
            anchor="w",
        )
        self._sidebar_progress_detail.pack(fill="x")

        # Rodapé da sidebar: Controles e preferências
        bottom = self._make_panel_frame(self._sidebar)
        bottom.pack(side="bottom", fill="x")

        self._make_divider(bottom, height=1).pack(fill="x", pady=(0, 9))
        self._make_label(bottom, "PREFERÊNCIAS", ("Segoe UI", 8, "bold"), role="muted", surface="panel", anchor="w").pack(fill="x", pady=(0, 5))

        self._comfort_btn = tk.Button(
            bottom,
            text="",
            command=self.toggle_eye_comfort,
            relief="flat",
            anchor="w",
            padx=10,
            pady=5,
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
        )
        self._comfort_btn.pack(fill="x", pady=(0, 4))

        self._browser_perm_btn = self._make_button(
            bottom,
            "Navegador: ON",
            self.toggle_browser_permission,
            variant="secondary",
            padx=10,
            pady=5,
            anchor="w",
        )
        self._browser_perm_btn.pack(fill="x", pady=(0, 4))

        self._profile_btn = self._make_button(
            bottom,
            "Perfil IA",
            self.open_profile_dialog,
            variant="secondary",
            padx=10,
            pady=5,
            anchor="w",
        )
        self._profile_btn.pack(fill="x", pady=(0, 4))

        self._memory_btn = self._make_button(
            bottom,
            "Memória Curta",
            self.open_memory_dialog,
            variant="secondary",
            padx=10,
            pady=5,
            anchor="w",
        )
        self._memory_btn.pack(fill="x", pady=(0, 4))

        self._ai_key_btn = self._make_button(
            bottom,
            "Chave IA",
            self.open_api_key_dialog,
            variant="secondary",
            padx=10,
            pady=5,
            anchor="w",
        )
        self._ai_key_btn.pack(fill="x")

    # ------------------------------------------------------------------
    # COLUNA 2: CABEÇALHO + 3 CARTÕES DE RESUMO NO TOPO CENTRAL
    # ------------------------------------------------------------------
    def _build_compact_header(self, parent: tk.Frame) -> None:
        header = self._make_bg_frame(parent)
        header.pack(fill="x", pady=(0, 10))

        self._header_title_label = self._make_label(header, "Tarefas", ("Segoe UI", 14, "bold"), role="text")
        self._header_title_label.pack(side="left")

        self._header_date_label = self._make_label(header, f"  •  {format_today_pt()}", ("Segoe UI", 10), role="muted")
        self._header_date_label.pack(side="left", pady=(2, 0))

        self._header_summary_label = self._make_label(header, "0 de 0 concluídas hoje", ("Segoe UI", 9, "bold"), role="muted")
        self._header_summary_label.pack(side="right", pady=(2, 0))

    def _build_top_summary_cards(self, parent: tk.Frame) -> None:
        """3 cartões de resumo no topo da coluna central (Tarefas, Tasks Diárias e Missões)."""
        row = self._make_bg_frame(parent)
        row.pack(fill="x", pady=(0, 10))

        self._summary_card_tasks = self._make_summary_card(row, "TAREFAS DE HOJE", "tasks")
        self._summary_card_tasks.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self._summary_card_daily = self._make_summary_card(row, "TASKS DIÁRIAS", "daily")
        self._summary_card_daily.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self._summary_card_missions = self._make_summary_card(row, "MISSÕES", "missions")
        self._summary_card_missions.pack(side="left", fill="x", expand=True)

    def _make_summary_card(self, parent: tk.Frame, title: str, target_tab: str) -> tk.Frame:
        card = self._make_card_frame(parent, padx=12, pady=9, cursor="hand2")
        lbl_title = self._make_label(card, title, ("Segoe UI", 8, "bold"), role="muted", surface="card", anchor="w")
        lbl_title.pack(fill="x")

        lbl_value = self._make_label(card, "0 / 0", ("Segoe UI", 14, "bold"), role="text", surface="card", anchor="w")
        lbl_value.pack(fill="x", pady=(2, 0))

        lbl_sub = self._make_label(card, "", ("Segoe UI", 8), role="muted", surface="card", anchor="w")
        lbl_sub.pack(fill="x")

        for widget in (card, lbl_title, lbl_value, lbl_sub):
            widget.bind("<Button-1>", lambda _e, t=target_tab: self.switch_tab(t))

        card.value_label = lbl_value  # type: ignore[attr-defined]
        card.sub_label = lbl_sub  # type: ignore[attr-defined]
        return card

    def _build_nokey_banner(self, parent: tk.Frame) -> None:
        self._nokey_banner = tk.Frame(parent, padx=12, pady=7, highlightthickness=1)

        self._nokey_label = tk.Label(
            self._nokey_banner,
            text="Sem GEMINI_API_KEY: modo offline ativo. Configure quando quiser.",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            justify="left",
        )
        self._nokey_label.pack(side="left", fill="x", expand=True)

        actions = tk.Frame(self._nokey_banner)
        actions.pack(side="right")
        self._nokey_actions = actions

        self._make_button(actions, "Configurar Chave IA", self.open_api_key_dialog, variant="primary", padx=10, pady=3).pack(
            side="left", padx=(8, 5)
        )
        self._make_button(actions, "✕", self._dismiss_nokey_banner, variant="secondary", padx=7, pady=3).pack(side="left")

    def _dismiss_nokey_banner(self) -> None:
        self._nokey_dismissed = True
        if self._nokey_banner.winfo_ismapped():
            self._nokey_banner.pack_forget()

    def _build_checkin_banner(self, parent: tk.Frame) -> None:
        self._checkin_banner = tk.Frame(parent, padx=12, pady=7, highlightthickness=1)

        self._checkin_label = tk.Label(
            self._checkin_banner,
            text="",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            justify="left",
        )
        self._checkin_label.pack(side="left", fill="x", expand=True)

        actions = tk.Frame(self._checkin_banner)
        actions.pack(side="right")
        self._checkin_actions = actions

        self._make_button(actions, "Puxar para hoje", self.pull_overdue_tasks_to_today, variant="primary", padx=10, pady=3).pack(
            side="left", padx=(8, 5)
        )
        self._make_button(actions, "Arquivar", self.archive_overdue_tasks, variant="secondary", padx=10, pady=3).pack(side="left")

    # ------------------------------------------------------------------
    # COLUNA 3: PAINEL LATERAL DO ASSISTENTE (~305px) — HISTÓRICO + COMANDO
    # ------------------------------------------------------------------
    def _build_right_assistant_sidebar(self, parent: tk.Frame) -> None:
        self._assistant_sidebar = self._make_panel_frame(parent, width=308, padx=14, pady=14)
        self._assistant_sidebar.pack(side="right", fill="y")
        self._assistant_sidebar.pack_propagate(False)

        # Topo do painel do assistente
        top = self._make_panel_frame(self._assistant_sidebar)
        top.pack(fill="x", pady=(0, 8))

        self._make_label(top, "ASSISTENTE IA", ("Segoe UI", 11, "bold"), role="text", surface="panel").pack(side="left")
        self._ai_status_label = self._make_label(top, "", ("Segoe UI", 8, "bold"), role="muted", surface="panel")
        self._ai_status_label.pack(side="right")

        # Controles opcionais de voz (desligados por padrão)
        voice_row = self._make_panel_frame(self._assistant_sidebar)
        voice_row.pack(fill="x", pady=(0, 8))

        self._voice_in_toggle_btn = self._make_button(
            voice_row,
            "Mic: OFF",
            self.toggle_voice_input,
            variant="secondary",
            padx=8,
            pady=3,
        )
        self._voice_in_toggle_btn.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self._tts_toggle_btn = self._make_button(
            voice_row,
            "Ler voz: OFF",
            self.toggle_tts_output,
            variant="secondary",
            padx=8,
            pady=3,
        )
        self._tts_toggle_btn.pack(side="left", fill="x", expand=True)

        # Card de status atual do assistente (_assistant_panel)
        self._assistant_panel = tk.Frame(self._assistant_sidebar, padx=10, pady=8, highlightthickness=1)
        self._assistant_panel.pack(fill="x", pady=(0, 10))

        self._assistant_badge_label = tk.Label(
            self._assistant_panel,
            text="Assistente:",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        )
        self._assistant_badge_label.pack(fill="x")

        self._assistant_response_label = tk.Label(
            self._assistant_panel,
            text="Pronto! Peça hora, clima, cotação, resumo do dia ou gerencie suas tarefas.",
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=256,
        )
        self._assistant_response_label.pack(fill="x", pady=(3, 0))

        # Rodapé da coluna direita: campo de comando (Ctrl+Enter)
        cmd_box = self._make_panel_frame(self._assistant_sidebar)
        cmd_box.pack(side="bottom", fill="x", pady=(8, 0))

        self._make_label(cmd_box, "COMANDO (Ctrl+Enter)", ("Segoe UI", 8, "bold"), role="muted", surface="panel", anchor="w").pack(
            fill="x", pady=(0, 4)
        )

        self._ai_text = tk.Text(
            cmd_box,
            height=4,
            wrap="word",
            relief="flat",
            highlightthickness=1,
            font=("Segoe UI", 9),
            padx=8,
            pady=6,
        )
        self._ai_text.pack(fill="x", pady=(0, 8))
        self._ai_text.bind("<Control-Return>", lambda _e: self.start_ai_generation())

        btn_row = self._make_panel_frame(cmd_box)
        btn_row.pack(fill="x")

        self._ai_generate_btn = self._make_button(
            btn_row,
            "Executar com IA",
            self.start_ai_generation,
            variant="primary",
            padx=12,
            pady=7,
        )
        self._ai_generate_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self._speak_once_btn = self._make_button(
            btn_row,
            "Falar (1x)",
            self.start_voice_capture_once,
            variant="secondary",
            padx=9,
            pady=7,
            state="disabled",
        )
        self._speak_once_btn.pack(side="right")

        # Centro da coluna direita: Histórico da conversa com o assistente
        hist_header = self._make_panel_frame(self._assistant_sidebar)
        hist_header.pack(fill="x", pady=(0, 4))

        self._make_label(hist_header, "HISTÓRICO", ("Segoe UI", 8, "bold"), role="muted", surface="panel").pack(side="left")
        self._make_button(hist_header, "Limpar", self.clear_assistant_history, variant="secondary", padx=8, pady=1).pack(side="right")

        hist_card = self._make_card_frame(self._assistant_sidebar, padx=6, pady=6)
        hist_card.pack(fill="both", expand=True)

        self._assistant_history_text = tk.Text(
            hist_card,
            wrap="word",
            relief="flat",
            font=("Segoe UI", 9),
            padx=4,
            pady=4,
            state="disabled",
        )
        hsb = ttk.Scrollbar(hist_card, orient="vertical", command=self._assistant_history_text.yview)
        self._assistant_history_text.configure(yscrollcommand=hsb.set)
        self._assistant_history_text.pack(side="left", fill="both", expand=True)
        hsb.pack(side="right", fill="y")

    def _append_history(self, speaker: str, text: str, tag: str = "body") -> None:
        stamp = datetime.now().strftime("%H:%M")
        self._assistant_history_text.configure(state="normal")
        if self._assistant_history_text.index("end-1c") != "1.0":
            self._assistant_history_text.insert(tk.END, "\n")
        self._assistant_history_text.insert(tk.END, f"[{stamp}] {speaker}\n", tag)
        self._assistant_history_text.insert(tk.END, f"{text.strip()}\n", "body")
        self._assistant_history_text.see(tk.END)
        self._assistant_history_text.configure(state="disabled")

    def clear_assistant_history(self) -> None:
        self._assistant_history_text.configure(state="normal")
        self._assistant_history_text.delete("1.0", tk.END)
        self._assistant_history_text.configure(state="disabled")

    # ------------------------------------------------------------------
    # ABAS DA COLUNA CENTRAL (TAREFAS, TASKS DIÁRIAS, MISSÕES, BRIEFING)
    # ------------------------------------------------------------------
    def _build_tasks_tab(self, parent: tk.Frame) -> tk.Frame:
        tab = self._make_bg_frame(parent)

        toolbar = self._make_bg_frame(tab)
        toolbar.pack(fill="x", pady=(0, 8))

        self._make_button(toolbar, "+ Nova tarefa", self.open_new_task_dialog, variant="primary", padx=11, pady=5).pack(
            side="left", padx=(0, 8)
        )

        status_group = self._make_bg_frame(toolbar)
        status_group.pack(side="left")
        for key, label in TASK_STATUS_OPTIONS:
            btn = tk.Button(
                status_group,
                text=label,
                command=lambda k=key: self.set_task_status_filter(k),
                relief="flat",
                padx=8,
                pady=5,
                cursor="hand2",
                font=("Segoe UI", 8, "bold"),
            )
            btn.pack(side="left", padx=(0, 4))
            self._task_filter_buttons[key] = btn

        right = self._make_bg_frame(toolbar)
        right.pack(side="right")
        shift_cb = ttk.Combobox(right, textvariable=self._task_shift_filter_var, values=("Todos", *SHIFTS), state="readonly", width=7, font=("Segoe UI", 8))
        shift_cb.pack(side="left", padx=(0, 5))
        shift_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())

        prio = ttk.Combobox(right, textvariable=self._task_priority_filter_var, values=("Todas", *PRIORITIES), state="readonly", width=7, font=("Segoe UI", 8))
        prio.pack(side="left", padx=(0, 5))
        prio.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())

        ttk.Entry(right, textvariable=self._task_search_var, width=13, font=("Segoe UI", 8)).pack(side="left")

        list_card = self._make_card_frame(tab)
        list_card.pack(fill="both", expand=True)

        self._task_tree = ttk.Treeview(
            list_card,
            columns=("status", "title", "category", "shift", "priority", "task_date"),
            show="headings",
            selectmode="browse",
        )
        self._task_tree.heading("status", text="Feita", anchor="center")
        self._task_tree.heading("title", text="Tarefa", anchor="w")
        self._task_tree.heading("category", text="Categoria", anchor="center")
        self._task_tree.heading("shift", text="Turno", anchor="center")
        self._task_tree.heading("priority", text="Prioridade", anchor="center")
        self._task_tree.heading("task_date", text="Data", anchor="center")

        self._task_tree.column("status", width=48, minwidth=44, anchor="center", stretch=False)
        self._task_tree.column("title", width=260, minwidth=150, anchor="w", stretch=True)
        self._task_tree.column("category", width=92, minwidth=74, anchor="center", stretch=False)
        self._task_tree.column("shift", width=72, minwidth=64, anchor="center", stretch=False)
        self._task_tree.column("priority", width=78, minwidth=68, anchor="center", stretch=False)
        self._task_tree.column("task_date", width=88, minwidth=80, anchor="center", stretch=False)

        sb = ttk.Scrollbar(list_card, orient="vertical", command=self._task_tree.yview)
        self._task_tree.configure(yscrollcommand=sb.set)
        self._task_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self._task_empty = self._make_label(list_card, "", ("Segoe UI", 10), role="muted", surface="card", justify="center")

        self._task_tree.bind("<Button-1>", self._on_task_click)
        self._task_tree.bind("<Double-1>", self._on_task_double_click)
        self._task_tree.bind("<space>", self._on_task_space)
        self._task_tree.bind("<Delete>", lambda _e: self.delete_selected_task())

        footer = self._make_bg_frame(tab)
        footer.pack(fill="x", pady=(8, 0))
        self._task_toggle_btn = self._make_button(footer, "Concluir / Reabrir", self.toggle_selected_task, variant="secondary", pady=5)
        self._task_toggle_btn.pack(side="left", padx=(0, 6))
        self._make_button(footer, "Editar", self.edit_selected_task, variant="secondary", pady=5).pack(side="left", padx=(0, 6))
        self._make_button(footer, "Excluir", self.delete_selected_task, variant="danger", pady=5).pack(side="left")
        self._make_button(footer, "Limpar concluídas", self.clear_completed_tasks, variant="secondary", pady=5).pack(side="right")

        return tab

    def _build_daily_tab(self, parent: tk.Frame) -> tk.Frame:
        tab = self._make_bg_frame(parent)

        toolbar = self._make_bg_frame(tab)
        toolbar.pack(fill="x", pady=(0, 8))

        self._make_button(toolbar, "+ Nova task diária", self.open_new_daily_dialog, variant="primary", padx=11, pady=5).pack(
            side="left", padx=(0, 8)
        )

        status_group = self._make_bg_frame(toolbar)
        status_group.pack(side="left")
        for key, label in DAILY_STATUS_OPTIONS:
            btn = tk.Button(
                status_group,
                text=label,
                command=lambda k=key: self.set_daily_status_filter(k),
                relief="flat",
                padx=8,
                pady=5,
                cursor="hand2",
                font=("Segoe UI", 8, "bold"),
            )
            btn.pack(side="left", padx=(0, 4))
            self._daily_filter_buttons[key] = btn

        right = self._make_bg_frame(toolbar)
        right.pack(side="right")
        shift_cb = ttk.Combobox(right, textvariable=self._daily_shift_filter_var, values=("Todos", *SHIFTS), state="readonly", width=7, font=("Segoe UI", 8))
        shift_cb.pack(side="left", padx=(0, 5))
        shift_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())

        prio = ttk.Combobox(right, textvariable=self._daily_priority_filter_var, values=("Todas", *PRIORITIES), state="readonly", width=7, font=("Segoe UI", 8))
        prio.pack(side="left", padx=(0, 5))
        prio.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())

        ttk.Entry(right, textvariable=self._daily_search_var, width=13, font=("Segoe UI", 8)).pack(side="left")

        list_card = self._make_card_frame(tab)
        list_card.pack(fill="both", expand=True)

        self._daily_tree = ttk.Treeview(
            list_card,
            columns=("status", "title", "shift", "priority", "streak", "last_done"),
            show="headings",
            selectmode="browse",
        )
        self._daily_tree.heading("status", text="Hoje", anchor="center")
        self._daily_tree.heading("title", text="Task Diária", anchor="w")
        self._daily_tree.heading("shift", text="Turno", anchor="center")
        self._daily_tree.heading("priority", text="Prioridade", anchor="center")
        self._daily_tree.heading("streak", text="Sequência", anchor="center")
        self._daily_tree.heading("last_done", text="Última vez", anchor="center")

        self._daily_tree.column("status", width=48, minwidth=44, anchor="center", stretch=False)
        self._daily_tree.column("title", width=260, minwidth=150, anchor="w", stretch=True)
        self._daily_tree.column("shift", width=72, minwidth=64, anchor="center", stretch=False)
        self._daily_tree.column("priority", width=78, minwidth=68, anchor="center", stretch=False)
        self._daily_tree.column("streak", width=88, minwidth=74, anchor="center", stretch=False)
        self._daily_tree.column("last_done", width=88, minwidth=80, anchor="center", stretch=False)

        sb = ttk.Scrollbar(list_card, orient="vertical", command=self._daily_tree.yview)
        self._daily_tree.configure(yscrollcommand=sb.set)
        self._daily_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self._daily_empty = self._make_label(list_card, "", ("Segoe UI", 10), role="muted", surface="card", justify="center")

        self._daily_tree.bind("<Button-1>", self._on_daily_click)
        self._daily_tree.bind("<Double-1>", self._on_daily_double_click)
        self._daily_tree.bind("<space>", self._on_daily_space)
        self._daily_tree.bind("<Delete>", lambda _e: self.delete_selected_daily())

        footer = self._make_bg_frame(tab)
        footer.pack(fill="x", pady=(8, 0))
        self._make_button(footer, "Marcar / Desmarcar hoje", self.toggle_selected_daily, variant="secondary", pady=5).pack(side="left", padx=(0, 6))
        self._make_button(footer, "Editar", self.edit_selected_daily, variant="secondary", pady=5).pack(side="left", padx=(0, 6))
        self._make_button(footer, "Excluir", self.delete_selected_daily, variant="danger", pady=5).pack(side="left")

        return tab

    def _build_missions_tab(self, parent: tk.Frame) -> tk.Frame:
        tab = self._make_bg_frame(parent)

        toolbar = self._make_bg_frame(tab)
        toolbar.pack(fill="x", pady=(0, 8))

        self._make_button(toolbar, "+ Nova missão", self.open_new_mission_dialog, variant="primary", padx=11, pady=5).pack(
            side="left", padx=(0, 8)
        )

        status_group = self._make_bg_frame(toolbar)
        status_group.pack(side="left")
        for key, label in MISSION_STATUS_OPTIONS:
            btn = tk.Button(
                status_group,
                text=label,
                command=lambda k=key: self.set_mission_status_filter(k),
                relief="flat",
                padx=8,
                pady=5,
                cursor="hand2",
                font=("Segoe UI", 8, "bold"),
            )
            btn.pack(side="left", padx=(0, 4))
            self._mission_filter_buttons[key] = btn

        right = self._make_bg_frame(toolbar)
        right.pack(side="right")
        per = ttk.Combobox(right, textvariable=self._mission_period_filter_var, values=("Todas", *MISSION_PERIODS), state="readonly", width=8, font=("Segoe UI", 8))
        per.pack(side="left", padx=(0, 5))
        per.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())
        ttk.Entry(right, textvariable=self._mission_search_var, width=14, font=("Segoe UI", 8)).pack(side="left")

        list_card = self._make_card_frame(tab)
        list_card.pack(fill="both", expand=True)

        self._mission_tree = ttk.Treeview(
            list_card,
            columns=("status", "title", "period", "progress", "today_note"),
            show="headings",
            selectmode="browse",
        )
        self._mission_tree.heading("status", text="Hoje", anchor="center")
        self._mission_tree.heading("title", text="Missão", anchor="w")
        self._mission_tree.heading("period", text="Tipo", anchor="center")
        self._mission_tree.heading("progress", text="Progresso", anchor="center")
        self._mission_tree.heading("today_note", text="Entrada de hoje", anchor="w")

        self._mission_tree.column("status", width=48, minwidth=44, anchor="center", stretch=False)
        self._mission_tree.column("title", width=190, minwidth=130, anchor="w", stretch=True)
        self._mission_tree.column("period", width=76, minwidth=68, anchor="center", stretch=False)
        self._mission_tree.column("progress", width=136, minwidth=105, anchor="center", stretch=False)
        self._mission_tree.column("today_note", width=180, minwidth=120, anchor="w", stretch=True)

        sb = ttk.Scrollbar(list_card, orient="vertical", command=self._mission_tree.yview)
        self._mission_tree.configure(yscrollcommand=sb.set)
        self._mission_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self._mission_empty = self._make_label(list_card, "", ("Segoe UI", 10), role="muted", surface="card", justify="center")

        self._mission_tree.bind("<Button-1>", self._on_mission_click)
        self._mission_tree.bind("<Double-1>", self._on_mission_double_click)
        self._mission_tree.bind("<Return>", lambda _e: self.validate_selected_mission())
        self._mission_tree.bind("<Delete>", lambda _e: self.delete_selected_mission())

        footer = self._make_bg_frame(tab)
        footer.pack(fill="x", pady=(8, 0))
        self._make_button(footer, "Validar hoje", self.validate_selected_mission, variant="primary", pady=5).pack(side="left", padx=(0, 6))
        self._make_button(footer, "Ver histórico", self.show_selected_mission_history, variant="secondary", pady=5).pack(side="left", padx=(0, 6))
        self._make_button(footer, "Editar", self.edit_selected_mission, variant="secondary", pady=5).pack(side="left", padx=(0, 6))
        self._make_button(footer, "Excluir", self.delete_selected_mission, variant="danger", pady=5).pack(side="left")

        return tab

    def _build_briefing_tab(self, parent: tk.Frame) -> tk.Frame:
        tab = self._make_bg_frame(parent)

        toolbar = self._make_bg_frame(tab)
        toolbar.pack(fill="x", pady=(0, 8))

        self._make_button(toolbar, "Gerar Briefing com IA", self.trigger_ai_briefing, variant="primary", padx=12, pady=5).pack(
            side="left", padx=(0, 8)
        )
        self._make_button(toolbar, "Atualizar", self.refresh_all, variant="secondary", padx=12, pady=5).pack(side="left")

        detail_card = self._make_card_frame(tab, padx=12, pady=10)
        detail_card.pack(fill="both", expand=True)

        self._briefing_text = tk.Text(
            detail_card,
            wrap="word",
            relief="flat",
            font=("Segoe UI", 10),
            padx=6,
            pady=6,
            state="disabled",
        )
        sb = ttk.Scrollbar(detail_card, orient="vertical", command=self._briefing_text.yview)
        self._briefing_text.configure(yscrollcommand=sb.set)
        self._briefing_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        return tab

    def trigger_ai_briefing(self) -> None:
        self._ai_text.delete("1.0", tk.END)
        self._ai_text.insert(
            "1.0",
            "Faça um briefing objetivo do meu dia com base nas minhas tarefas e perfil, sugerindo a melhor ordem de foco.",
        )
        self.start_ai_generation()

    # ------------------------------------------------------------------
    # TEMA (CRIMSON DARK PADRÃO + MODO DESCANSO DOS OLHOS)
    # ------------------------------------------------------------------
    def toggle_eye_comfort(self) -> None:
        if self._theme_name == "crimson_dark":
            self._theme_name = "eye_comfort"
        else:
            self._theme_name = "crimson_dark"
        self.settings.theme = self._theme_name
        self._apply_theme()

    def _apply_theme(self) -> None:
        c = self.colors
        self.configure(bg=c["bg"])

        for w in self._bg_widgets:
            w.configure(bg=c["bg"])
        for w in self._panel_widgets:
            w.configure(bg=c["panel_bg"])
        for lbl in self._panel_text_labels:
            lbl.configure(bg=c["panel_bg"], fg=c["text"])
        for lbl in self._panel_muted_labels:
            lbl.configure(bg=c["panel_bg"], fg=c["muted"])
        for div in self._dividers:
            div.configure(bg=c["border"])

        for w in self._card_widgets:
            w.configure(bg=c["card"])
        for card in self._card_containers:
            card.configure(highlightbackground=c["border"])
        for lbl in self._text_labels:
            lbl.configure(bg=c["bg"], fg=c["text"])
        for lbl in self._muted_labels:
            lbl.configure(bg=c["bg"], fg=c["muted"])
        for lbl in self._card_text_labels:
            lbl.configure(bg=c["card"], fg=c["text"])
        for lbl in self._card_muted_labels:
            lbl.configure(bg=c["card"], fg=c["muted"])
        for lbl in self._card_accent_labels:
            lbl.configure(bg=c["card"], fg=c["primary"])

        for btn in self._primary_buttons:
            btn.configure(
                bg=c["primary"],
                fg=c["primary_fg"],
                activebackground=c["primary_hover"],
                activeforeground=c["primary_fg"],
            )
        for btn in self._secondary_buttons:
            btn.configure(
                bg=c["secondary_bg"],
                fg=c["text"],
                activebackground=c["secondary_hover"],
                activeforeground=c["text"],
            )
        for btn in self._danger_buttons:
            btn.configure(
                bg=c["danger_bg"],
                fg=c["danger"],
                activebackground=c["secondary_hover"],
                activeforeground=c["danger"],
            )

        comfort_text = "Descanso dos Olhos: ON" if self._theme_name == "eye_comfort" else "Tema: Crimson HUD"
        self._comfort_btn.configure(
            text=comfort_text,
            bg=c["comfort_btn_bg"],
            fg=c["comfort_btn_fg"],
            activebackground=c["secondary_hover"],
            activeforeground=c["comfort_btn_fg"],
        )

        # Banners
        self._nokey_banner.configure(bg=c["banner_bg"], highlightbackground=c["banner_border"])
        self._nokey_label.configure(bg=c["banner_bg"], fg=c["banner_fg"])
        self._nokey_actions.configure(bg=c["banner_bg"])

        self._checkin_banner.configure(bg=c["banner_bg"], highlightbackground=c["banner_border"])
        self._checkin_label.configure(bg=c["banner_bg"], fg=c["banner_fg"])
        self._checkin_actions.configure(bg=c["banner_bg"])

        # Text widgets
        self._ai_text.configure(
            bg=c["input_bg"],
            fg=c["text"],
            insertbackground=c["text"],
            highlightbackground=c["border"],
            highlightcolor=c["primary"],
            selectbackground=c["select_bg"],
            selectforeground=c["select_fg"],
        )
        self._assistant_history_text.configure(
            bg=c["card"],
            fg=c["text"],
            selectbackground=c["select_bg"],
            selectforeground=c["select_fg"],
        )
        self._assistant_history_text.tag_configure("user", foreground=c["primary"], font=("Segoe UI", 8, "bold"))
        self._assistant_history_text.tag_configure("ia", foreground=c["baixa_fg"], font=("Segoe UI", 8, "bold"))
        self._assistant_history_text.tag_configure("offline", foreground=c["media_fg"], font=("Segoe UI", 8, "bold"))
        self._assistant_history_text.tag_configure("body", foreground=c["text"], font=("Segoe UI", 9))

        self._briefing_text.configure(
            bg=c["card"],
            fg=c["text"],
            selectbackground=c["select_bg"],
            selectforeground=c["select_fg"],
        )

        self._style_assistant_panel()

        # Estilos ttk
        self._style.configure(
            "TEntry",
            fieldbackground=c["input_bg"],
            foreground=c["text"],
            insertcolor=c["text"],
            bordercolor=c["border"],
            lightcolor=c["border"],
            darkcolor=c["border"],
            padding=(6, 4),
        )
        self._style.configure(
            "TCombobox",
            fieldbackground=c["input_bg"],
            background=c["secondary_bg"],
            foreground=c["text"],
            arrowcolor=c["text"],
            bordercolor=c["border"],
            lightcolor=c["border"],
            darkcolor=c["border"],
            padding=(5, 3),
        )
        self._style.map(
            "TCombobox",
            fieldbackground=[("readonly", c["input_bg"])],
            foreground=[("readonly", c["text"])],
            selectbackground=[("readonly", c["input_bg"])],
            selectforeground=[("readonly", c["text"])],
        )
        self.option_add("*TCombobox*Listbox.background", c["input_bg"])
        self.option_add("*TCombobox*Listbox.foreground", c["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", c["select_bg"])
        self.option_add("*TCombobox*Listbox.selectForeground", c["select_fg"])

        self._style.configure(
            "Vertical.TScrollbar",
            background=c["secondary_bg"],
            troughcolor=c["card"],
            bordercolor=c["card"],
            arrowcolor=c["muted"],
        )
        self._style.configure(
            "Treeview",
            background=c["card"],
            fieldbackground=c["card"],
            foreground=c["text"],
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        self._style.configure(
            "Treeview.Heading",
            background=c["secondary_bg"],
            foreground=c["muted"],
            relief="flat",
            padding=(8, 7),
            font=("Segoe UI", 9, "bold"),
        )
        self._style.map(
            "Treeview",
            background=[("selected", c["select_bg"])],
            foreground=[("selected", c["select_fg"])],
        )
        self._style.map(
            "Treeview.Heading",
            background=[("active", c["secondary_hover"])],
        )
        self._style.configure(
            "Tasks.Horizontal.TProgressbar",
            troughcolor=c["secondary_bg"],
            background=c["primary"],
            bordercolor=c["border"],
            lightcolor=c["primary"],
            darkcolor=c["primary"],
            thickness=8,
        )

        for tree in (self._task_tree, self._daily_tree, self._mission_tree):
            tree.tag_configure("Alta", foreground=c["alta_fg"], background=c["alta_bg"])
            tree.tag_configure("Média", foreground=c["media_fg"], background=c["media_bg"])
            tree.tag_configure("Baixa", foreground=c["baixa_fg"], background=c["baixa_bg"])
            tree.tag_configure("concluida", foreground=c["done_fg"], background=c["done_bg"])

        self._style_toggle_buttons(self._nav_buttons, self._active_tab, inactive_key="nav_bg", hover_key="nav_hover")
        self._style_toggle_buttons(self._task_filter_buttons, self._task_status_filter)
        self._style_toggle_buttons(self._daily_filter_buttons, self._daily_status_filter)
        self._style_toggle_buttons(self._mission_filter_buttons, self._mission_status_filter)

    def _style_toggle_buttons(
        self,
        buttons: dict[str, tk.Button],
        active_key: str,
        inactive_key: str = "secondary_bg",
        hover_key: str = "secondary_hover",
    ) -> None:
        c = self.colors
        for key, btn in buttons.items():
            if key == active_key:
                btn.configure(
                    bg=c["primary"],
                    fg=c["primary_fg"],
                    activebackground=c["primary_hover"],
                    activeforeground=c["primary_fg"],
                )
            else:
                btn.configure(
                    bg=c[inactive_key],
                    fg=c["text"],
                    activebackground=c[hover_key],
                    activeforeground=c["text"],
                )

    def switch_tab(self, tab_key: str) -> None:
        self._active_tab = tab_key
        for key, frame in self._tab_frames.items():
            if key == tab_key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        self._header_title_label.configure(text=TAB_TITLES.get(tab_key, "Tarefas"))
        self._style_toggle_buttons(self._nav_buttons, self._active_tab, inactive_key="nav_bg", hover_key="nav_hover")
        self.refresh_all()

    # ------------------------------------------------------------------
    # BANNERS, PREFERÊNCIAS, VOZ E ATUALIZAÇÃO GERAL
    # ------------------------------------------------------------------
    def _refresh_nokey_banner(self) -> None:
        has_key = origem_api_key() != "nenhuma"
        if has_key or self._nokey_dismissed:
            if self._nokey_banner.winfo_ismapped():
                self._nokey_banner.pack_forget()
        else:
            if not self._nokey_banner.winfo_ismapped():
                self._nokey_banner.pack(fill="x", pady=(0, 8), before=self._summary_card_tasks.master)

    def _refresh_checkin_banner(self) -> None:
        overdue = self.task_manager.overdue_pending_tasks()
        count = len(overdue)
        if count > 0:
            plural = "tarefa pendente" if count == 1 else "tarefas pendentes"
            self._checkin_label.configure(
                text=f"Check-in diário: você tem {count} {plural} de dias anteriores."
            )
            if not self._checkin_banner.winfo_ismapped():
                self._checkin_banner.pack(fill="x", pady=(0, 8), before=self._summary_card_tasks.master)
        else:
            if self._checkin_banner.winfo_ismapped():
                self._checkin_banner.pack_forget()

    def pull_overdue_tasks_to_today(self) -> None:
        if self.task_manager.pull_overdue_to_today() > 0:
            self.switch_tab("tasks")
            self.refresh_all()

    def archive_overdue_tasks(self) -> None:
        if self.task_manager.archive_overdue_tasks() > 0:
            self.refresh_all()

    def _refresh_ai_key_badge(self) -> None:
        source = origem_api_key()
        self._ai_key_btn.configure(text="Chave IA: OK" if source in ("ambiente", "keyring") else "Configurar Chave IA")

    def toggle_browser_permission(self) -> None:
        self.settings.allow_browser_open = not self.settings.allow_browser_open
        self._refresh_browser_perm_badge()

    def _refresh_browser_perm_badge(self) -> None:
        state_lbl = "ON" if self.settings.allow_browser_open else "OFF"
        self._browser_perm_btn.configure(text=f"Navegador: {state_lbl}")

    def _refresh_memory_badge(self) -> None:
        qtd = len(self.memory_manager.list_memories())
        self._memory_btn.configure(text=f"Memória Curta ({qtd})")

    def open_api_key_dialog(self) -> None:
        dialog = APIKeyDialog(self, self.colors)
        self.wait_window(dialog)
        if dialog.changed:
            self._nokey_dismissed = False
            self._refresh_ai_key_badge()
            self._refresh_nokey_banner()

    def open_memory_dialog(self) -> None:
        dialog = MemoryDialog(self, self.memory_manager, self.colors)
        self.wait_window(dialog)
        self._refresh_memory_badge()

    def open_profile_dialog(self) -> None:
        dialog = ProfileDialog(self, self.profile_manager, self.colors)
        self.wait_window(dialog)
        if dialog.saved:
            self._set_assistant_response(
                "Perfil atualizado em perfil_usuario.json! As próximas sugestões da IA seguirão suas preferências.",
                origin=None,
                speak=False,
            )

    def toggle_voice_input(self) -> None:
        self._voice_input_enabled = not self._voice_input_enabled
        if self._voice_input_enabled:
            self._voice_in_toggle_btn.configure(text="Mic: ON")
            self._speak_once_btn.configure(state="normal")
        else:
            self._voice_in_toggle_btn.configure(text="Mic: OFF")
            self._speak_once_btn.configure(state="disabled")

    def toggle_tts_output(self) -> None:
        self._tts_enabled = not self._tts_enabled
        if self._tts_enabled:
            self._tts_toggle_btn.configure(text="Ler voz: ON")
        else:
            self._tts_toggle_btn.configure(text="Ler voz: OFF")
            self._voice.stop_speaking()

    def start_voice_capture_once(self) -> None:
        """Captura pontual de voz (1 clique = 1 tentativa, sem loop infinito)."""
        if not self._voice_input_enabled or self._voice_listening:
            return

        self._voice_listening = True
        self._speak_once_btn.configure(state="disabled", text="Ouvindo...")
        self._ai_status_label.configure(text="Escutando...")

        def _worker() -> None:
            texto: str | None = None
            erro: str | None = None
            try:
                texto = ouvir_uma_vez(timeout=6, phrase_time_limit=10)
            except VoiceIOError as exc:
                erro = str(exc)
            except Exception as exc:
                erro = f"Erro na captura de voz: {exc}"
            try:
                self.after(0, lambda t=texto, e=erro: self._on_voice_captured(t, e))
            except tk.TclError:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_voice_captured(self, texto: str | None, erro: str | None) -> None:
        self._voice_listening = False
        self._speak_once_btn.configure(
            text="Falar (1x)",
            state="normal" if self._voice_input_enabled else "disabled",
        )
        self._ai_status_label.configure(text="")

        if erro:
            self._set_assistant_response(erro.replace("\n", " "), origin=None, speak=False)
            return

        if texto:
            current = self._ai_text.get("1.0", tk.END).strip()
            combined = f"{current} {texto}".strip() if current else texto
            self._ai_text.delete("1.0", tk.END)
            self._ai_text.insert("1.0", combined)
            self._ai_text.focus_set()

    def _on_close(self) -> None:
        self._voice.stop_speaking()
        self.destroy()

    def _style_assistant_panel(self) -> None:
        c = self.colors
        if self._assistant_last_origin == "ia":
            bg = c["baixa_bg"]
            fg = c["baixa_fg"]
            border = c["baixa_fg"]
        elif self._assistant_last_origin == "offline_fallback":
            bg = c["banner_bg"]
            fg = c["banner_fg"]
            border = c["banner_border"]
        else:
            bg = c["card"]
            fg = c["text"]
            border = c["border"]

        self._assistant_panel.configure(bg=bg, highlightbackground=border)
        self._assistant_badge_label.configure(bg=bg, fg=fg)
        self._assistant_response_label.configure(bg=bg, fg=fg)

    def _set_assistant_response(
        self,
        message: str,
        origin: str | None = None,
        speak: bool = True,
        log_to_history: bool = False,
    ) -> None:
        self._assistant_last_origin = origin
        if origin == "ia":
            badge = "Assistente [ia]:"
            hist_tag = "ia"
        elif origin == "offline_fallback":
            badge = "Assistente [offline_fallback]:"
            hist_tag = "offline"
        else:
            badge = "Assistente:"
            hist_tag = "ia"

        self._assistant_badge_label.configure(text=badge)
        self._assistant_response_label.configure(text=message)
        self._style_assistant_panel()

        if log_to_history:
            self._append_history(badge.rstrip(":"), message, tag=hist_tag)

        if speak and self._tts_enabled:
            self._voice.speak_async(message)

    def refresh_all(self, select_id: str | None = None) -> None:
        self._refresh_ai_key_badge()
        self._refresh_browser_perm_badge()
        self._refresh_memory_badge()
        self._refresh_nokey_banner()
        self._refresh_checkin_banner()
        self._refresh_task_tree(select_id if self._active_tab == "tasks" else None)
        self._refresh_daily_tree(select_id if self._active_tab == "daily" else None)
        self._refresh_mission_tree(select_id if self._active_tab == "missions" else None)
        self._refresh_briefing_view()
        self._refresh_summary_and_progress()

    def _refresh_summary_and_progress(self) -> None:
        today = today_iso()
        t_stats = self.task_manager.stats(today)
        d_stats = self.daily_manager.stats(today)
        m_stats = self.mission_manager.stats(today)
        summary = build_daily_summary(self.task_manager, self.daily_manager, self.mission_manager, day=today)

        # Badges da sidebar
        self._nav_buttons["tasks"].configure(text=f"Tarefas  ({t_stats['pendentes']})")
        self._nav_buttons["daily"].configure(text=f"Tasks Diárias  ({d_stats['concluidas']}/{d_stats['total']})")
        self._nav_buttons["missions"].configure(text=f"Missões  ({m_stats['validadas_hoje']}/{m_stats['total']})")
        self._nav_buttons["briefing"].configure(text="Briefing")

        # 3 Cartões de resumo no topo central
        self._summary_card_tasks.value_label.configure(text=f"{t_stats['hoje_concluidas']} / {t_stats['hoje_total']}")  # type: ignore[attr-defined]
        self._summary_card_tasks.sub_label.configure(text=f"{t_stats['pendentes']} pendente(s) no total")  # type: ignore[attr-defined]

        self._summary_card_daily.value_label.configure(text=f"{d_stats['concluidas']} / {d_stats['total']}")  # type: ignore[attr-defined]
        self._summary_card_daily.sub_label.configure(text=f"{d_stats['pendentes']} pendente(s) hoje")  # type: ignore[attr-defined]

        self._summary_card_missions.value_label.configure(text=f"{m_stats['validadas_hoje']} / {m_stats['total']}")  # type: ignore[attr-defined]
        self._summary_card_missions.sub_label.configure(text=f"{m_stats['pendentes_hoje']} aguardando entrada")  # type: ignore[attr-defined]

        # Progresso do dia na sidebar + cabeçalho
        done = summary["concluidas_hoje"]
        total = summary["total_hoje"]
        pct = int(round((done / total) * 100)) if total > 0 else 0

        self._sidebar_pct_label.configure(text=f"{pct}%")
        self._sidebar_progress_detail.configure(text=f"{done} de {total} concluídas hoje")
        self._progress["value"] = pct
        self._header_summary_label.configure(text=f"{done} de {total} concluídas hoje ({pct}%)")

    def _refresh_briefing_view(self) -> None:
        today = today_iso()
        lines: list[str] = [f"BRIEFING — {format_today_pt()}", ""]

        pending_tasks = self.task_manager.list_tasks(status="pendentes")
        lines.append("▸ TAREFAS PENDENTES POR TURNO")
        if not pending_tasks:
            lines.append("  Nenhuma tarefa pendente no momento.")
        else:
            for shift in SHIFTS:
                group = [t for t in pending_tasks if t.shift == shift]
                if not group:
                    continue
                lines.append(f"  [{shift}]")
                for t in group:
                    lines.append(f"    • [{t.priority}] {t.title} ({t.category} — {format_date_br(t.task_date)})")

        lines.append("")
        lines.append("▸ TASKS DIÁRIAS PENDENTES HOJE")
        pending_daily = self.daily_manager.list_daily_tasks(status="pendentes", day=today)
        if not pending_daily:
            lines.append("  Todas as tasks diárias de hoje foram concluídas!")
        else:
            for d in pending_daily:
                streak = d.current_streak(today)
                lines.append(f"  • [{d.shift} | {d.priority}] {d.title} (sequência: {streak} dia(s))")

        lines.append("")
        lines.append("▸ MISSÕES AGUARDANDO ENTRADA HOJE")
        pending_missions = self.mission_manager.list_missions(status="pendentes", day=today)
        if not pending_missions:
            lines.append("  Todas as missões já foram validadas hoje!")
        else:
            for m in pending_missions:
                lines.append(f"  • [{m.period} | {m.priority}] {m.title} — {m.progress_label(today)}")

        self._briefing_text.configure(state="normal")
        self._briefing_text.delete("1.0", tk.END)
        self._briefing_text.insert("1.0", "\n".join(lines))
        self._briefing_text.configure(state="disabled")

    def _refresh_task_tree(self, select_id: str | None = None) -> None:
        for item_id in self._task_tree.get_children():
            self._task_tree.delete(item_id)

        prio_val = self._task_priority_filter_var.get()
        prio_param = "todas" if prio_val == "Todas" else prio_val
        shift_val = self._task_shift_filter_var.get()
        shift_param = "todos" if shift_val == "Todos" else shift_val

        tasks = self.task_manager.list_tasks(
            status=self._task_status_filter,
            priority=prio_param,
            shift=shift_param,
            search=self._task_search_var.get(),
        )

        self._task_toggle_btn.configure(
            text="Restaurar para hoje" if self._task_status_filter == "arquivadas" else "Concluir / Reabrir"
        )

        for task in tasks:
            symbol = "☑" if task.completed else "☐"
            tag = "concluida" if (task.completed or task.archived) else task.priority
            self._task_tree.insert(
                "",
                "end",
                iid=task.id,
                values=(symbol, task.title, task.category, task.shift, task.priority, format_date_br(task.task_date)),
                tags=(tag,),
            )

        if select_id and self._task_tree.exists(select_id):
            self._task_tree.selection_set(select_id)
            self._task_tree.focus(select_id)

        if not tasks:
            stats = self.task_manager.stats()
            if self._task_status_filter == "arquivadas":
                msg = "Nenhuma tarefa arquivada."
            elif stats["total"] == 0:
                msg = "Sua lista de tarefas está vazia.\nClique em '+ Nova tarefa' ou use o Assistente IA à direita."
            else:
                msg = "Nenhuma tarefa corresponde aos filtros selecionados."
            self._task_empty.configure(text=msg)
            self._task_empty.place(relx=0.5, rely=0.55, anchor="center")
        else:
            self._task_empty.place_forget()

    def _refresh_daily_tree(self, select_id: str | None = None) -> None:
        today = today_iso()
        for item_id in self._daily_tree.get_children():
            self._daily_tree.delete(item_id)

        prio_val = self._daily_priority_filter_var.get()
        prio_param = "todas" if prio_val == "Todas" else prio_val
        shift_val = self._daily_shift_filter_var.get()
        shift_param = "todos" if shift_val == "Todos" else shift_val

        items = self.daily_manager.list_daily_tasks(
            status=self._daily_status_filter,
            priority=prio_param,
            shift=shift_param,
            search=self._daily_search_var.get(),
            day=today,
        )

        for item in items:
            done_today = item.is_completed_on(today)
            symbol = "☑" if done_today else "☐"
            streak = item.current_streak(today)
            streak_label = f"{streak} dia(s)" if streak > 0 else "0 dias"
            last_label = format_date_br(item.last_completed_date())
            tag = "concluida" if done_today else item.priority
            self._daily_tree.insert(
                "",
                "end",
                iid=item.id,
                values=(symbol, item.title, item.shift, item.priority, streak_label, last_label),
                tags=(tag,),
            )

        if select_id and self._daily_tree.exists(select_id):
            self._daily_tree.selection_set(select_id)
            self._daily_tree.focus(select_id)

        if not items:
            total = self.daily_manager.stats(today)["total"]
            msg = (
                "Nenhuma task diária cadastrada ainda.\nClique em '+ Nova task diária' para começar."
                if total == 0
                else "Nenhuma task diária corresponde aos filtros atuais."
            )
            self._daily_empty.configure(text=msg)
            self._daily_empty.place(relx=0.5, rely=0.55, anchor="center")
        else:
            self._daily_empty.place_forget()

    def _refresh_mission_tree(self, select_id: str | None = None) -> None:
        today = today_iso()
        for item_id in self._mission_tree.get_children():
            self._mission_tree.delete(item_id)

        per_val = self._mission_period_filter_var.get()
        per_param = "todas" if per_val == "Todas" else per_val
        missions = self.mission_manager.list_missions(
            period=per_param,
            status=self._mission_status_filter,
            search=self._mission_search_var.get(),
            day=today,
        )

        for mission in missions:
            validated_today = mission.has_entry_on(today)
            symbol = "☑" if validated_today else "☐"
            note = mission.entry_for(today)
            if note:
                preview = note.replace("\n", " ")
                if len(preview) > 42:
                    preview = preview[:39] + "..."
            else:
                preview = "Aguardando entrada diária"
            tag = "concluida" if validated_today else mission.priority
            self._mission_tree.insert(
                "",
                "end",
                iid=mission.id,
                values=(symbol, mission.title, mission.period, mission.progress_label(today), preview),
                tags=(tag,),
            )

        if select_id and self._mission_tree.exists(select_id):
            self._mission_tree.selection_set(select_id)
            self._mission_tree.focus(select_id)

        if not missions:
            total = self.mission_manager.stats(today)["total"]
            msg = (
                "Nenhuma missão cadastrada ainda.\nClique em '+ Nova missão' para começar."
                if total == 0
                else "Nenhuma missão corresponde aos filtros atuais."
            )
            self._mission_empty.configure(text=msg)
            self._mission_empty.place(relx=0.5, rely=0.55, anchor="center")
        else:
            self._mission_empty.place_forget()

    # ------------------------------------------------------------------
    # ASSISTENTE IA + EXECUÇÃO DE TOOLS NO WORKER (THREADING)
    # ------------------------------------------------------------------
    def start_ai_generation(self) -> str | None:
        if self._ai_running:
            return "break"

        texto = self._ai_text.get("1.0", tk.END).strip()
        if not texto:
            messagebox.showinfo(
                "Assistente IA",
                "Digite um comando ou suas tarefas no campo do assistente antes de enviar.",
                parent=self,
            )
            self._ai_text.focus_set()
            return "break"

        self._append_history("Você", texto, tag="user")

        today = today_iso()
        contexto = resumir_contexto_para_ia(
            self.task_manager,
            self.daily_manager,
            self.mission_manager,
            day=today,
        )
        perfil_texto = self.profile_manager.resumo_para_prompt()
        perfil_dict = self.profile_manager.get_profile()
        memoria_texto = self.memory_manager.resumo_para_prompt(query=texto)
        tarefas_snapshot = [t.to_dict() for t in self.task_manager.tasks_for_ai_context(today)]
        allow_browser = self.settings.allow_browser_open

        self._ai_running = True
        self._ai_generate_btn.configure(state="disabled", text="Pensando...")
        self._ai_status_label.configure(text="Processando...")

        worker = threading.Thread(
            target=self._run_ai_worker,
            args=(texto, contexto, perfil_texto, memoria_texto, tarefas_snapshot, perfil_dict, today, allow_browser),
            daemon=True,
        )
        worker.start()
        return "break"

    def _run_ai_worker(
        self,
        texto: str,
        contexto: str,
        perfil_texto: str,
        memoria_texto: str,
        tarefas_snapshot: list[dict],
        perfil_dict: dict,
        today: str,
        allow_browser: bool = True,
    ) -> None:
        resultado: ResultadoAssistenteIA | None = None
        tool_outputs: list[str] = []
        erro_msg: str | None = None

        try:
            resultado = processar_comando_assistente(
                texto_livre=texto,
                contexto_tarefas=contexto,
                perfil_usuario=perfil_texto,
                memoria_curta=memoria_texto,
                tarefas_existentes=tarefas_snapshot,
                perfil_dict=perfil_dict,
                hoje_iso=today,
            )
            for acao in resultado.acoes:
                if acao.tipo == "consultar_tool" and acao.tool_nome:
                    tool_outputs.append(
                        executar_tool(acao.tool_nome, acao.tool_param, allow_browser=allow_browser)
                    )
        except IAParserError as exc:
            erro_msg = str(exc)
        except Exception as exc:
            erro_msg = f"Ocorreu um erro inesperado ao consultar o assistente:\n{exc}"

        try:
            self.after(0, lambda r=resultado, outs=tool_outputs, e=erro_msg: self._on_ai_complete(r, outs, e))
        except tk.TclError:
            pass

    def _apply_assistant_actions(self, acoes: list[AcaoAssistenteIA]) -> tuple[dict[str, int], str | None, int]:
        counts = {"criar": 0, "concluir": 0, "reagendar": 0, "memorizar": 0}
        not_found = 0
        last_id: str | None = None
        today = today_iso()

        for acao in acoes:
            if acao.tipo == "criar":
                titulo = (acao.titulo or "").strip()
                if not titulo:
                    continue
                created = self.task_manager.add_task(
                    title=titulo,
                    priority=acao.prioridade or "Média",
                    shift=acao.turno or "Manhã",
                    category=acao.categoria or DEFAULT_CATEGORY,
                    task_date=acao.nova_data or today,
                )
                last_id = created.id
                counts["criar"] += 1
            elif acao.tipo == "concluir":
                target = self.task_manager.find_task_by_id_or_title(acao.task_id, acao.titulo)
                if target is None:
                    not_found += 1
                    continue
                self.task_manager.complete_task(target.id, day=today)
                last_id = target.id
                counts["concluir"] += 1
            elif acao.tipo == "reagendar":
                target = self.task_manager.find_task_by_id_or_title(acao.task_id, acao.titulo)
                if target is None:
                    not_found += 1
                    continue
                self.task_manager.reschedule_task(
                    target.id,
                    shift=acao.turno,
                    task_date=acao.nova_data,
                    priority=acao.prioridade,
                )
                last_id = target.id
                counts["reagendar"] += 1
            elif acao.tipo == "memorizar":
                fato = (acao.titulo or "").strip()
                if not fato:
                    continue
                self.memory_manager.add_memory(fato, tag=acao.categoria or "Fato")
                counts["memorizar"] += 1

        return counts, last_id, not_found

    def _on_ai_complete(
        self,
        resultado: ResultadoAssistenteIA | None,
        tool_outputs: list[str],
        erro_msg: str | None,
    ) -> None:
        self._ai_running = False
        self._ai_generate_btn.configure(state="normal", text="Executar com IA")
        self._ai_status_label.configure(text="")

        if erro_msg:
            self._set_assistant_response(erro_msg.replace("\n", " "), origin=None, log_to_history=True)
            messagebox.showwarning("Assistente IA", erro_msg, parent=self)
            return

        if resultado is None:
            return

        mutating_actions = [a for a in resultado.acoes if a.tipo in ("criar", "concluir", "reagendar", "memorizar")]
        tools_text = " | ".join(out for out in tool_outputs if out.strip())

        if not mutating_actions:
            self._ai_text.delete("1.0", tk.END)
            if tools_text:
                has_responder = any(a.tipo == "responder" for a in resultado.acoes)
                final_msg = f"{tools_text}\n{resultado.mensagem_assistente}" if has_responder else tools_text
            else:
                final_msg = resultado.mensagem_assistente
            self._set_assistant_response(final_msg, origin=resultado.origem, log_to_history=True)
            return

        if tools_text:
            self._set_assistant_response(tools_text, origin=resultado.origem, speak=False, log_to_history=True)

        dialog = AIPreviewDialog(self, resultado, self.colors, task_manager=self.task_manager)
        self.wait_window(dialog)

        if dialog.selected_actions:
            counts, last_id, not_found = self._apply_assistant_actions(dialog.selected_actions)
            self._ai_text.delete("1.0", tk.END)
            if self._task_status_filter in ("concluidas", "arquivadas") and counts["criar"] > 0:
                self.set_task_status_filter("todas")
            self.refresh_all(select_id=last_id)

            resumo_partes: list[str] = []
            if counts["criar"]:
                resumo_partes.append(f"criei {counts['criar']}")
            if counts["concluir"]:
                resumo_partes.append(f"concluí {counts['concluir']}")
            if counts["reagendar"]:
                resumo_partes.append(f"reagendei {counts['reagendar']}")
            if counts["memorizar"]:
                resumo_partes.append(f"memorizei {counts['memorizar']}")

            confirmacao = (
                "Ações aplicadas: " + ", ".join(resumo_partes) + "."
                if resumo_partes
                else "Nenhuma tarefa correspondente foi alterada."
            )
            if not_found:
                confirmacao += f" ({not_found} não encontrada(s).)"

            prefix = f"{tools_text} • " if tools_text else ""
            texto_painel = f"{prefix}{resultado.mensagem_assistente} ({confirmacao})"
            self._set_assistant_response(texto_painel, origin=resultado.origem, log_to_history=True)
        elif not tools_text:
            self._set_assistant_response("Ações canceladas antes de salvar.", origin=None, speak=False, log_to_history=True)

    # ------------------------------------------------------------------
    # AÇÕES: TAREFAS / TASKS DIÁRIAS / MISSÕES
    # ------------------------------------------------------------------
    def set_task_status_filter(self, status: str) -> None:
        self._task_status_filter = status
        self._style_toggle_buttons(self._task_filter_buttons, self._task_status_filter)
        self.refresh_all()

    def open_new_task_dialog(self) -> None:
        dialog = EditItemDialog(
            self,
            title_text="",
            priority="Média",
            shift="Manhã",
            dialog_title="Nova tarefa",
            colors=self.colors,
            category=DEFAULT_CATEGORY,
            confirm_label="Adicionar tarefa",
        )
        self.wait_window(dialog)
        if dialog.result is not None:
            title, priority, shift, category = dialog.result
            created = self.task_manager.add_task(title=title, priority=priority, shift=shift, category=category)
            if self._task_status_filter in ("concluidas", "arquivadas"):
                self.set_task_status_filter("todas")
            self.refresh_all(select_id=created.id)

    def _selected_task_id(self) -> str | None:
        sel = self._task_tree.selection()
        return sel[0] if sel else None

    def toggle_selected_task(self) -> None:
        task_id = self._selected_task_id()
        if not task_id:
            return
        task = self.task_manager.get_task(task_id)
        if task is None:
            return
        if task.archived:
            self.task_manager.unarchive_task(task_id)
            self.set_task_status_filter("todas")
            self.refresh_all(select_id=task_id)
            return
        self.task_manager.toggle_task(task_id)
        self.refresh_all(select_id=task_id)

    def edit_selected_task(self) -> None:
        task_id = self._selected_task_id()
        if not task_id:
            return
        task = self.task_manager.get_task(task_id)
        if task is None:
            return
        dialog = EditItemDialog(
            self,
            task.title,
            task.priority,
            task.shift,
            "Editar tarefa",
            self.colors,
            category=task.category,
            confirm_label="Salvar alterações",
        )
        self.wait_window(dialog)
        if dialog.result is not None:
            new_title, new_priority, new_shift, new_category = dialog.result
            self.task_manager.update_task(
                task_id,
                title=new_title,
                priority=new_priority,
                shift=new_shift,
                category=new_category,
            )
            self.refresh_all(select_id=task_id)

    def delete_selected_task(self) -> None:
        task_id = self._selected_task_id()
        if not task_id:
            return
        task = self.task_manager.get_task(task_id)
        if task is None:
            return
        if messagebox.askyesno("Excluir tarefa", f'Deseja realmente excluir a tarefa:\n"{task.title}"?', parent=self):
            self.task_manager.delete_task(task_id)
            self.refresh_all()

    def clear_completed_tasks(self) -> None:
        stats = self.task_manager.stats()
        if stats["concluidas"] == 0:
            messagebox.showinfo("Limpar concluídas", "Não há tarefas concluídas para remover.", parent=self)
            return
        if messagebox.askyesno("Limpar concluídas", f"Remover todas as {stats['concluidas']} tarefa(s) concluída(s)?", parent=self):
            self.task_manager.clear_completed()
            self.refresh_all()

    def _on_task_click(self, event: tk.Event) -> str | None:
        if self._task_tree.identify_region(event.x, event.y) == "cell" and self._task_tree.identify_column(event.x) == "#1":
            row_id = self._task_tree.identify_row(event.y)
            if row_id:
                task = self.task_manager.get_task(row_id)
                if task and task.archived:
                    self.task_manager.unarchive_task(row_id)
                else:
                    self.task_manager.toggle_task(row_id)
                self.refresh_all(select_id=row_id)
                return "break"
        return None

    def _on_task_double_click(self, event: tk.Event) -> None:
        row_id = self._task_tree.identify_row(event.y)
        if row_id and self._task_tree.identify_column(event.x) != "#1":
            self._task_tree.selection_set(row_id)
            self.edit_selected_task()

    def _on_task_space(self, _event: tk.Event) -> str:
        self.toggle_selected_task()
        return "break"

    def set_daily_status_filter(self, status: str) -> None:
        self._daily_status_filter = status
        self._style_toggle_buttons(self._daily_filter_buttons, self._daily_status_filter)
        self.refresh_all()

    def open_new_daily_dialog(self) -> None:
        dialog = EditItemDialog(
            self,
            title_text="",
            priority="Média",
            shift="Manhã",
            dialog_title="Nova task diária",
            colors=self.colors,
            confirm_label="Adicionar task diária",
        )
        self.wait_window(dialog)
        if dialog.result is not None:
            title, priority, shift = dialog.result
            created = self.daily_manager.add_daily_task(title=title, priority=priority, shift=shift)
            if self._daily_status_filter == "concluidas":
                self.set_daily_status_filter("todas")
            self.refresh_all(select_id=created.id)

    def _selected_daily_id(self) -> str | None:
        sel = self._daily_tree.selection()
        return sel[0] if sel else None

    def toggle_selected_daily(self) -> None:
        task_id = self._selected_daily_id()
        if not task_id:
            return
        self.daily_manager.toggle_today(task_id)
        self.refresh_all(select_id=task_id)

    def edit_selected_daily(self) -> None:
        task_id = self._selected_daily_id()
        if not task_id:
            return
        item = self.daily_manager.get_daily_task(task_id)
        if item is None:
            return
        dialog = EditItemDialog(
            self,
            item.title,
            item.priority,
            item.shift,
            "Editar task diária",
            self.colors,
            confirm_label="Salvar alterações",
        )
        self.wait_window(dialog)
        if dialog.result is not None:
            new_title, new_priority, new_shift = dialog.result
            self.daily_manager.update_daily_task(task_id, title=new_title, priority=new_priority, shift=new_shift)
            self.refresh_all(select_id=task_id)

    def delete_selected_daily(self) -> None:
        task_id = self._selected_daily_id()
        if not task_id:
            return
        item = self.daily_manager.get_daily_task(task_id)
        if item is None:
            return
        if messagebox.askyesno("Excluir task diária", f'Deseja excluir a task diária:\n"{item.title}"?', parent=self):
            self.daily_manager.delete_daily_task(task_id)
            self.refresh_all()

    def _on_daily_click(self, event: tk.Event) -> str | None:
        if self._daily_tree.identify_region(event.x, event.y) == "cell" and self._daily_tree.identify_column(event.x) == "#1":
            row_id = self._daily_tree.identify_row(event.y)
            if row_id:
                self.daily_manager.toggle_today(row_id)
                self.refresh_all(select_id=row_id)
                return "break"
        return None

    def _on_daily_double_click(self, event: tk.Event) -> None:
        row_id = self._daily_tree.identify_row(event.y)
        if row_id and self._daily_tree.identify_column(event.x) != "#1":
            self._daily_tree.selection_set(row_id)
            self.edit_selected_daily()

    def _on_daily_space(self, _event: tk.Event) -> str:
        self.toggle_selected_daily()
        return "break"

    def set_mission_status_filter(self, status: str) -> None:
        self._mission_status_filter = status
        self._style_toggle_buttons(self._mission_filter_buttons, self._mission_status_filter)
        self.refresh_all()

    def open_new_mission_dialog(self) -> None:
        dialog = EditMissionDialog(self, self.colors, mission=None)
        self.wait_window(dialog)
        if dialog.result is not None:
            title, period, priority, target_days = dialog.result
            created = self.mission_manager.add_mission(
                title=title,
                period=period,
                priority=priority,
                target_days=target_days,
            )
            if self._mission_status_filter == "validadas":
                self.set_mission_status_filter("todas")
            self.refresh_all(select_id=created.id)

    def _selected_mission_id(self) -> str | None:
        sel = self._mission_tree.selection()
        return sel[0] if sel else None

    def validate_selected_mission(self) -> None:
        mission_id = self._selected_mission_id()
        if not mission_id:
            messagebox.showinfo("Validar missão", "Selecione uma missão na lista para registrar a entrada de hoje.", parent=self)
            return
        mission = self.mission_manager.get_mission(mission_id)
        if mission is None:
            return

        dialog = MissionEntryDialog(self, mission, self.colors)
        self.wait_window(dialog)
        if dialog.action == "save":
            self.mission_manager.validate_today(mission_id, dialog.note)
            self.refresh_all(select_id=mission_id)
        elif dialog.action == "remove":
            self.mission_manager.undo_today(mission_id)
            self.refresh_all(select_id=mission_id)

    def show_selected_mission_history(self) -> None:
        mission_id = self._selected_mission_id()
        if not mission_id:
            return
        mission = self.mission_manager.get_mission(mission_id)
        if mission is None:
            return
        dialog = MissionHistoryDialog(self, mission, self.colors)
        self.wait_window(dialog)

    def edit_selected_mission(self) -> None:
        mission_id = self._selected_mission_id()
        if not mission_id:
            return
        mission = self.mission_manager.get_mission(mission_id)
        if mission is None:
            return
        dialog = EditMissionDialog(self, self.colors, mission=mission)
        self.wait_window(dialog)
        if dialog.result is not None:
            new_title, new_period, new_priority, target_days = dialog.result
            self.mission_manager.update_mission(
                mission_id,
                title=new_title,
                period=new_period,
                priority=new_priority,
                target_days=target_days,
                update_target=True,
            )
            self.refresh_all(select_id=mission_id)

    def delete_selected_mission(self) -> None:
        mission_id = self._selected_mission_id()
        if not mission_id:
            return
        mission = self.mission_manager.get_mission(mission_id)
        if mission is None:
            return
        if messagebox.askyesno("Excluir missão", f'Deseja excluir a missão e todo seu histórico:\n"{mission.title}"?', parent=self):
            self.mission_manager.delete_mission(mission_id)
            self.refresh_all()

    def _on_mission_click(self, event: tk.Event) -> str | None:
        if self._mission_tree.identify_region(event.x, event.y) == "cell" and self._mission_tree.identify_column(event.x) == "#1":
            row_id = self._mission_tree.identify_row(event.y)
            if row_id:
                self._mission_tree.selection_set(row_id)
                self.validate_selected_mission()
                return "break"
        return None

    def _on_mission_double_click(self, event: tk.Event) -> None:
        row_id = self._mission_tree.identify_row(event.y)
        if row_id and self._mission_tree.identify_column(event.x) != "#1":
            self._mission_tree.selection_set(row_id)
            self.validate_selected_mission()


def run_app() -> None:
    app = TaskApp(
        task_manager=TaskManager(),
        daily_manager=DailyTaskManager(),
        mission_manager=MissionManager(),
        settings_manager=SettingsManager(),
        profile_manager=ProfileManager(),
        memory_manager=MemoryManager(),
    )
    app.mainloop()


if __name__ == "__main__":
    run_app()
