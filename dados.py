from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import shutil
from typing import Any
from uuid import uuid4

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_STORAGE_PATH = BASE_DIR / "tarefas.json"
DEFAULT_DAILY_TASKS_PATH = BASE_DIR / "tasks_diarias.json"
DEFAULT_MISSIONS_PATH = BASE_DIR / "missoes.json"
DEFAULT_SETTINGS_PATH = BASE_DIR / "config.json"
DEFAULT_PROFILE_PATH = BASE_DIR / "perfil_usuario.json"
DEFAULT_MEMORY_PATH = BASE_DIR / "memory_store.json"

DEFAULT_USER_PROFILE: dict[str, Any] = {
    "rotina": "Acordo cedo, trabalho em horário comercial e reservo a noite para estudos e atividades pessoais.",
    "horarios_foco": "Manhã (08:30 às 11:30) para tarefas complexas e urgentes.",
    "turnos_preferidos": {
        "Trabalho": "Manhã",
        "Finanças": "Manhã",
        "Casa": "Tarde",
        "Estudos": "Noite",
        "Saúde": "Manhã",
        "Pessoal": "Noite",
    },
    "observacoes": "Evitar sobrecarregar a noite com tarefas de alta prioridade, a menos que eu peça explicitamente.",
}

PRIORITIES: tuple[str, ...] = ("Alta", "Média", "Baixa")
PRIORITY_ORDER: dict[str, int] = {
    "Alta": 0,
    "Média": 1,
    "Baixa": 2,
}

SHIFTS: tuple[str, ...] = ("Manhã", "Tarde", "Noite")
SHIFT_ORDER: dict[str, int] = {
    "Manhã": 0,
    "Tarde": 1,
    "Noite": 2,
}

DEFAULT_CATEGORY = "Geral"
COMMON_CATEGORIES: tuple[str, ...] = (
    "Geral",
    "Trabalho",
    "Pessoal",
    "Estudos",
    "Saúde",
    "Casa",
    "Finanças",
)

MISSION_PERIODS: tuple[str, ...] = ("Diária", "Semanal", "Mensal")
MISSION_PERIOD_ORDER: dict[str, int] = {
    "Diária": 0,
    "Semanal": 1,
    "Mensal": 2,
}

VALID_TASK_STATUS_FILTERS = ("todas", "pendentes", "concluidas", "arquivadas")
VALID_DAILY_STATUS_FILTERS = ("todas", "pendentes", "concluidas")
VALID_MISSION_STATUS_FILTERS = ("todas", "pendentes", "validadas")


# ----------------------------------------------------------------------
# UTILITÁRIOS DE DATA E VALIDAÇÃO
# ----------------------------------------------------------------------
def now_timestamp() -> str:
    """Retorna data e hora atual formatada para exibição."""
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def today_iso() -> str:
    """Retorna a data atual no formato YYYY-MM-DD."""
    return date.today().isoformat()


def parse_iso_date(day: str | None) -> date:
    if day is None:
        return date.today()
    return date.fromisoformat(day)


def format_date_br(day: str | None) -> str:
    if not day:
        return "Nunca"
    try:
        return date.fromisoformat(day).strftime("%d/%m/%Y")
    except ValueError:
        return day


def _extract_iso_day(raw_value: Any, fallback: str | None = None) -> str:
    text = str(raw_value or "").strip()
    if len(text) >= 10:
        candidate = text[:10]
        try:
            return date.fromisoformat(candidate).isoformat()
        except ValueError:
            pass
    return fallback if fallback is not None else today_iso()


def validate_title(title: str) -> str:
    cleaned = title.strip()
    if not cleaned:
        raise ValueError("O título não pode ficar vazio.")
    return cleaned


def validate_priority(priority: str) -> str:
    if priority not in PRIORITY_ORDER:
        valid = ", ".join(PRIORITIES)
        raise ValueError(f"Prioridade inválida: '{priority}'. Use: {valid}.")
    return priority


def validate_shift(shift: str) -> str:
    if shift not in SHIFT_ORDER:
        valid = ", ".join(SHIFTS)
        raise ValueError(f"Turno inválido: '{shift}'. Use: {valid}.")
    return shift


def validate_category(category: str | None) -> str:
    cleaned = str(category or "").strip()
    return cleaned if cleaned else DEFAULT_CATEGORY


def validate_mission_period(period: str) -> str:
    if period not in MISSION_PERIOD_ORDER:
        valid = ", ".join(MISSION_PERIODS)
        raise ValueError(f"Periodicidade inválida: '{period}'. Use: {valid}.")
    return period


def validate_entry_note(note: str) -> str:
    cleaned = note.strip()
    if not cleaned:
        raise ValueError("A entrada diária de validação não pode ficar vazia.")
    return cleaned


# ----------------------------------------------------------------------
# LEITURA E ESCRITA SEGURA DE JSON
# ----------------------------------------------------------------------
def _load_json_list(storage_path: Path) -> list[dict[str, Any]]:
    if not storage_path.exists():
        return []
    try:
        raw = storage_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError("Formato inválido: era esperada uma lista.")
        return [item for item in data if isinstance(item, dict)]
    except (OSError, ValueError, json.JSONDecodeError):
        backup_path = storage_path.with_suffix(".json.bak")
        try:
            shutil.copy2(storage_path, backup_path)
        except OSError:
            pass
        return []


def _save_json_atomic(storage_path: Path, data: Any) -> None:
    storage_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    temp_path = storage_path.with_suffix(".json.tmp")
    temp_path.write_text(payload, encoding="utf-8")
    temp_path.replace(storage_path)


# ----------------------------------------------------------------------
# MODELOS DE DADOS
# ----------------------------------------------------------------------
@dataclass
class Task:
    """Tarefa com prioridade, turno (Manhã/Tarde/Noite), categoria, data e arquivamento."""

    title: str
    priority: str = "Média"
    shift: str = "Manhã"
    category: str = DEFAULT_CATEGORY
    completed: bool = False
    task_date: str = field(default_factory=today_iso)
    completed_date: str | None = None
    archived: bool = False
    id: str = field(default_factory=lambda: uuid4().hex[:8])
    created_at: str = field(default_factory=now_timestamp)

    def __post_init__(self) -> None:
        self.title = validate_title(self.title)
        self.priority = validate_priority(self.priority)
        self.shift = validate_shift(self.shift)
        self.category = validate_category(self.category)
        self.completed = bool(self.completed)
        self.archived = bool(self.archived)
        self.task_date = _extract_iso_day(self.task_date)
        if self.completed:
            self.completed_date = _extract_iso_day(self.completed_date, fallback=self.task_date)
        else:
            self.completed_date = None

    def is_overdue_pending(self, reference_day: str | None = None) -> bool:
        ref = parse_iso_date(reference_day).isoformat()
        return (not self.completed) and (not self.archived) and (self.task_date < ref)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "priority": self.priority,
            "shift": self.shift,
            "category": self.category,
            "completed": self.completed,
            "task_date": self.task_date,
            "completed_date": self.completed_date,
            "archived": self.archived,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        priority = data.get("priority", "Média")
        if priority not in PRIORITY_ORDER:
            priority = "Média"

        shift = data.get("shift") or data.get("turno") or "Manhã"
        if shift not in SHIFT_ORDER:
            shift = "Manhã"

        category = validate_category(data.get("category") or data.get("categoria"))

        created_at = str(data.get("created_at") or now_timestamp())
        inferred_date = _extract_iso_day(data.get("task_date") or created_at)
        completed = bool(data.get("completed", False))
        completed_date = (
            _extract_iso_day(data.get("completed_date"), fallback=inferred_date)
            if completed
            else None
        )

        return cls(
            id=str(data.get("id") or uuid4().hex[:8]),
            title=str(data.get("title", "")),
            priority=priority,
            shift=shift,
            category=category,
            completed=completed,
            task_date=inferred_date,
            completed_date=completed_date,
            archived=bool(data.get("archived", False)),
            created_at=created_at,
        )


@dataclass
class DailyTask:
    """Task diária recorrente que deve ser realizada todos os dias."""

    title: str
    priority: str = "Média"
    shift: str = "Manhã"
    completed_dates: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid4().hex[:8])
    created_at: str = field(default_factory=now_timestamp)

    def __post_init__(self) -> None:
        self.title = validate_title(self.title)
        self.priority = validate_priority(self.priority)
        self.shift = validate_shift(self.shift)
        cleaned_dates: set[str] = set()
        for raw_day in self.completed_dates:
            try:
                cleaned_dates.add(date.fromisoformat(str(raw_day)).isoformat())
            except ValueError:
                continue
        self.completed_dates = sorted(cleaned_dates)

    def is_completed_on(self, day: str | None = None) -> bool:
        target = parse_iso_date(day).isoformat()
        return target in self.completed_dates

    def toggle_on(self, day: str | None = None) -> bool:
        target = parse_iso_date(day).isoformat()
        if target in self.completed_dates:
            self.completed_dates.remove(target)
            return False
        self.completed_dates.append(target)
        self.completed_dates.sort()
        return True

    def last_completed_date(self) -> str | None:
        if not self.completed_dates:
            return None
        return self.completed_dates[-1]

    def current_streak(self, reference_day: str | None = None) -> int:
        if not self.completed_dates:
            return 0

        completed_set = set(self.completed_dates)
        cursor = parse_iso_date(reference_day)

        if cursor.isoformat() not in completed_set:
            cursor = cursor - timedelta(days=1)
            if cursor.isoformat() not in completed_set:
                return 0

        streak = 0
        while cursor.isoformat() in completed_set:
            streak += 1
            cursor = cursor - timedelta(days=1)
        return streak

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "priority": self.priority,
            "shift": self.shift,
            "completed_dates": list(self.completed_dates),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DailyTask:
        priority = data.get("priority", "Média")
        if priority not in PRIORITY_ORDER:
            priority = "Média"

        shift = data.get("shift") or data.get("turno") or "Manhã"
        if shift not in SHIFT_ORDER:
            shift = "Manhã"

        raw_dates = data.get("completed_dates", [])
        if not isinstance(raw_dates, list):
            raw_dates = []

        return cls(
            id=str(data.get("id") or uuid4().hex[:8]),
            title=str(data.get("title", "")),
            priority=priority,
            shift=shift,
            completed_dates=[str(d) for d in raw_dates],
            created_at=str(data.get("created_at") or now_timestamp()),
        )


@dataclass
class Mission:
    """Missão (Diária, Semanal ou Mensal) validada por entrada diária obrigatória."""

    title: str
    period: str = "Diária"
    priority: str = "Média"
    target_days: int | None = None
    entries: dict[str, str] = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid4().hex[:8])
    created_at: str = field(default_factory=now_timestamp)

    def __post_init__(self) -> None:
        self.title = validate_title(self.title)
        self.period = validate_mission_period(self.period)
        self.priority = validate_priority(self.priority)

        if self.target_days is not None:
            if not isinstance(self.target_days, int) or self.target_days < 1:
                raise ValueError("A meta de dias deve ser um número inteiro maior ou igual a 1.")

        cleaned_entries: dict[str, str] = {}
        for raw_day, raw_note in self.entries.items():
            try:
                iso_day = date.fromisoformat(str(raw_day)).isoformat()
            except ValueError:
                continue
            note = str(raw_note).strip()
            if note:
                cleaned_entries[iso_day] = note
        self.entries = dict(sorted(cleaned_entries.items()))

    def has_entry_on(self, day: str | None = None) -> bool:
        target = parse_iso_date(day).isoformat()
        return target in self.entries

    def entry_for(self, day: str | None = None) -> str | None:
        target = parse_iso_date(day).isoformat()
        return self.entries.get(target)

    def register_entry(self, note: str, day: str | None = None) -> str:
        cleaned = validate_entry_note(note)
        target = parse_iso_date(day).isoformat()
        self.entries[target] = cleaned
        self.entries = dict(sorted(self.entries.items()))
        return cleaned

    def remove_entry(self, day: str | None = None) -> bool:
        target = parse_iso_date(day).isoformat()
        if target in self.entries:
            del self.entries[target]
            return True
        return False

    def effective_target(self, reference_day: str | None = None) -> int:
        if self.target_days is not None:
            return self.target_days
        ref = parse_iso_date(reference_day)
        if self.period == "Diária":
            return 1
        if self.period == "Semanal":
            return 7
        return calendar.monthrange(ref.year, ref.month)[1]

    def entries_in_current_period(self, reference_day: str | None = None) -> dict[str, str]:
        ref = parse_iso_date(reference_day)
        ref_iso = ref.isoformat()
        ref_week = ref.isocalendar()[:2]

        result: dict[str, str] = {}
        for day_str, note in self.entries.items():
            try:
                entry_date = date.fromisoformat(day_str)
            except ValueError:
                continue

            if self.period == "Diária" and day_str == ref_iso:
                result[day_str] = note
            elif self.period == "Semanal" and entry_date.isocalendar()[:2] == ref_week:
                result[day_str] = note
            elif self.period == "Mensal" and (entry_date.year, entry_date.month) == (ref.year, ref.month):
                result[day_str] = note
        return result

    def period_progress(self, reference_day: str | None = None) -> tuple[int, int]:
        done = len(self.entries_in_current_period(reference_day))
        target = self.effective_target(reference_day)
        return done, target

    def is_period_completed(self, reference_day: str | None = None) -> bool:
        done, target = self.period_progress(reference_day)
        return done >= target

    def progress_label(self, reference_day: str | None = None) -> str:
        done, target = self.period_progress(reference_day)
        if self.period == "Diária":
            return "Validada hoje" if done >= 1 else "0/1 hoje"
        if self.period == "Semanal":
            return f"{done}/{target} dia(s) na semana"
        return f"{done}/{target} dia(s) no mês"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "period": self.period,
            "priority": self.priority,
            "target_days": self.target_days,
            "entries": dict(self.entries),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Mission:
        period = data.get("period", "Diária")
        if period not in MISSION_PERIOD_ORDER:
            period = "Diária"

        priority = data.get("priority", "Média")
        if priority not in PRIORITY_ORDER:
            priority = "Média"

        raw_target = data.get("target_days")
        target_days: int | None = None
        if isinstance(raw_target, int) and raw_target >= 1:
            target_days = raw_target

        raw_entries = data.get("entries", {})
        if not isinstance(raw_entries, dict):
            raw_entries = {}

        return cls(
            id=str(data.get("id") or uuid4().hex[:8]),
            title=str(data.get("title", "")),
            period=period,
            priority=priority,
            target_days=target_days,
            entries={str(k): str(v) for k, v in raw_entries.items()},
            created_at=str(data.get("created_at") or now_timestamp()),
        )


# ----------------------------------------------------------------------
# GERENCIADORES DE PERSISTÊNCIA
# ----------------------------------------------------------------------
class SettingsManager:
    """Salva preferências da aplicação (tema, modo descanso dos olhos e permissão de navegador)."""

    def __init__(self, storage_path: Path | str = DEFAULT_SETTINGS_PATH) -> None:
        self.storage_path = Path(storage_path)
        self._data: dict[str, Any] = {
            "theme": "crimson_dark",
            "eye_comfort_mode": False,
            "allow_browser_open": True,
        }
        self.load()

    def load(self) -> None:
        if not self.storage_path.exists():
            return
        try:
            raw = self.storage_path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                theme = str(parsed.get("theme") or "crimson_dark")
                if theme not in ("crimson_dark", "eye_comfort", "light"):
                    theme = "crimson_dark"
                self._data["theme"] = theme
                self._data["eye_comfort_mode"] = bool(parsed.get("eye_comfort_mode", False))
                self._data["allow_browser_open"] = bool(parsed.get("allow_browser_open", True))
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    def save(self) -> None:
        _save_json_atomic(self.storage_path, self._data)

    @property
    def theme(self) -> str:
        return str(self._data.get("theme", "crimson_dark"))

    @theme.setter
    def theme(self, value: str) -> None:
        if value not in ("crimson_dark", "eye_comfort", "light"):
            value = "crimson_dark"
        self._data["theme"] = value
        self._data["eye_comfort_mode"] = value == "eye_comfort"
        self.save()

    @property
    def eye_comfort_mode(self) -> bool:
        return bool(self._data.get("eye_comfort_mode", False))

    @eye_comfort_mode.setter
    def eye_comfort_mode(self, enabled: bool) -> None:
        self._data["eye_comfort_mode"] = bool(enabled)
        self._data["theme"] = "eye_comfort" if enabled else "crimson_dark"
        self.save()

    @property
    def allow_browser_open(self) -> bool:
        return bool(self._data.get("allow_browser_open", True))

    @allow_browser_open.setter
    def allow_browser_open(self, enabled: bool) -> None:
        self._data["allow_browser_open"] = bool(enabled)
        self.save()


class ProfileManager:
    """Gerencia a memória de preferências do usuário em perfil_usuario.json."""

    def __init__(self, storage_path: Path | str = DEFAULT_PROFILE_PATH) -> None:
        self.storage_path = Path(storage_path)
        self._profile: dict[str, Any] = self._default_copy()
        self.load()

    @staticmethod
    def _default_copy() -> dict[str, Any]:
        return {
            "rotina": DEFAULT_USER_PROFILE["rotina"],
            "horarios_foco": DEFAULT_USER_PROFILE["horarios_foco"],
            "turnos_preferidos": dict(DEFAULT_USER_PROFILE["turnos_preferidos"]),
            "observacoes": DEFAULT_USER_PROFILE["observacoes"],
        }

    def load(self) -> None:
        if not self.storage_path.exists():
            self._profile = self._default_copy()
            self.save()
            return
        try:
            raw = self.storage_path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("Formato inválido em perfil_usuario.json")
            base = self._default_copy()
            if isinstance(parsed.get("rotina"), str):
                base["rotina"] = parsed["rotina"].strip()
            if isinstance(parsed.get("horarios_foco"), str):
                base["horarios_foco"] = parsed["horarios_foco"].strip()
            if isinstance(parsed.get("observacoes"), str):
                base["observacoes"] = parsed["observacoes"].strip()
            if isinstance(parsed.get("turnos_preferidos"), dict):
                base["turnos_preferidos"] = {
                    str(k): str(v) for k, v in parsed["turnos_preferidos"].items() if str(k).strip()
                }
            self._profile = base
        except (OSError, ValueError, json.JSONDecodeError):
            self._profile = self._default_copy()

    def save(self) -> None:
        _save_json_atomic(self.storage_path, self._profile)

    def get_profile(self) -> dict[str, Any]:
        return {
            "rotina": self._profile.get("rotina", ""),
            "horarios_foco": self._profile.get("horarios_foco", ""),
            "turnos_preferidos": dict(self._profile.get("turnos_preferidos", {})),
            "observacoes": self._profile.get("observacoes", ""),
        }

    def update_profile(
        self,
        rotina: str | None = None,
        horarios_foco: str | None = None,
        turnos_preferidos: dict[str, str] | None = None,
        observacoes: str | None = None,
    ) -> dict[str, Any]:
        if rotina is not None:
            self._profile["rotina"] = rotina.strip()
        if horarios_foco is not None:
            self._profile["horarios_foco"] = horarios_foco.strip()
        if turnos_preferidos is not None:
            self._profile["turnos_preferidos"] = {
                str(k).strip(): str(v).strip()
                for k, v in turnos_preferidos.items()
                if str(k).strip() and str(v).strip()
            }
        if observacoes is not None:
            self._profile["observacoes"] = observacoes.strip()
        self.save()
        return self.get_profile()

    def resumo_para_prompt(self) -> str:
        p = self.get_profile()
        turnos_fmt = ", ".join(f"{k}: {v}" for k, v in p["turnos_preferidos"].items()) or "Sem preferência definida"
        return (
            f"- Rotina: {p['rotina'] or 'Não informada'}\n"
            f"- Horários de foco: {p['horarios_foco'] or 'Não informados'}\n"
            f"- Turnos preferidos por categoria: {turnos_fmt}\n"
            f"- Observações: {p['observacoes'] or 'Nenhuma'}"
        )


@dataclass
class MemoryItem:
    """Fato ou lembrete curto armazenado em memory_store.json."""

    content: str
    tag: str = "Fato"
    id: str = field(default_factory=lambda: uuid4().hex[:8])
    created_at: str = field(default_factory=now_timestamp)

    def __post_init__(self) -> None:
        self.content = validate_title(self.content)
        self.tag = str(self.tag or "Fato").strip() or "Fato"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "tag": self.tag,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MemoryItem:
        return cls(
            id=str(data.get("id") or uuid4().hex[:8]),
            content=str(data.get("content") or data.get("texto") or ""),
            tag=str(data.get("tag") or "Fato"),
            created_at=str(data.get("created_at") or now_timestamp()),
        )


class MemoryManager:
    """Gerencia memória curta de fatos e lembretes em memory_store.json."""

    def __init__(self, storage_path: Path | str = DEFAULT_MEMORY_PATH) -> None:
        self.storage_path = Path(storage_path)
        self._items: list[MemoryItem] = []
        self.load()

    def load(self) -> None:
        if not self.storage_path.exists():
            self._items = []
            self.save()
            return
        raw_items = _load_json_list(self.storage_path)
        loaded: list[MemoryItem] = []
        for item in raw_items:
            text = str(item.get("content") or item.get("texto") or "").strip()
            if text:
                loaded.append(MemoryItem.from_dict(item))
        self._items = loaded

    def save(self) -> None:
        _save_json_atomic(self.storage_path, [item.to_dict() for item in self._items])

    @staticmethod
    def _normalize_key(text: str) -> str:
        collapsed = " ".join(text.strip().lower().split())
        return collapsed.rstrip(".!?;:")

    def add_memory(self, content: str, tag: str = "Fato") -> MemoryItem:
        cleaned = validate_title(content)
        norm_new = self._normalize_key(cleaned)
        for existing in self._items:
            if self._normalize_key(existing.content) == norm_new:
                existing.content = cleaned
                existing.tag = str(tag or existing.tag).strip() or "Fato"
                existing.created_at = now_timestamp()
                self.save()
                return existing

        item = MemoryItem(content=cleaned, tag=tag)
        self._items.append(item)
        self.save()
        return item

    def delete_memory(self, memory_id: str) -> bool:
        for idx, item in enumerate(self._items):
            if item.id == memory_id:
                del self._items[idx]
                self.save()
                return True
        return False

    def list_memories(self, limit: int | None = None) -> list[MemoryItem]:
        ordered = list(reversed(self._items))
        return ordered[:limit] if limit is not None else ordered

    def search_relevant(self, query: str = "", max_items: int = 12) -> list[MemoryItem]:
        recent = list(reversed(self._items))
        if not recent:
            return []
        words = {w for w in query.lower().split() if len(w) >= 3}
        if not words:
            return recent[:max_items]

        matched: list[MemoryItem] = []
        others: list[MemoryItem] = []
        for item in recent:
            lower = item.content.lower()
            if any(w in lower for w in words):
                matched.append(item)
            else:
                others.append(item)
        return (matched + others)[:max_items]

    def resumo_para_prompt(self, query: str = "", max_items: int = 12) -> str:
        items = self.search_relevant(query=query, max_items=max_items)
        if not items:
            return "Nenhum fato ou lembrete curto salvo."
        return "\n".join(f"- [{item.tag} | {item.created_at}] {item.content}" for item in items)


class TaskManager:
    """Gerencia tarefas (CRUD, prioridade, turno, check-in diário e tarefas.json)."""

    def __init__(self, storage_path: Path | str = DEFAULT_STORAGE_PATH) -> None:
        self.storage_path = Path(storage_path)
        self._tasks: list[Task] = []
        self.load()

    def load(self) -> None:
        items = _load_json_list(self.storage_path)
        loaded: list[Task] = []
        for item in items:
            if str(item.get("title", "")).strip():
                loaded.append(Task.from_dict(item))
        self._tasks = loaded

    def save(self) -> None:
        _save_json_atomic(self.storage_path, [task.to_dict() for task in self._tasks])

    def add_task(
        self,
        title: str,
        priority: str = "Média",
        shift: str = "Manhã",
        category: str = DEFAULT_CATEGORY,
        task_date: str | None = None,
    ) -> Task:
        task = Task(
            title=title,
            priority=priority,
            shift=shift,
            category=category,
            task_date=task_date or today_iso(),
        )
        self._tasks.append(task)
        self.save()
        return task

    def get_task(self, task_id: str) -> Task | None:
        for task in self._tasks:
            if task.id == task_id:
                return task
        return None

    def update_task(
        self,
        task_id: str,
        title: str | None = None,
        priority: str | None = None,
        shift: str | None = None,
        category: str | None = None,
    ) -> Task:
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(f"Tarefa não encontrada: {task_id}")

        new_title = validate_title(title) if title is not None else task.title
        new_priority = validate_priority(priority) if priority is not None else task.priority
        new_shift = validate_shift(shift) if shift is not None else task.shift
        new_category = validate_category(category) if category is not None else task.category

        task.title = new_title
        task.priority = new_priority
        task.shift = new_shift
        task.category = new_category
        self.save()
        return task

    def toggle_task(self, task_id: str, day: str | None = None) -> Task:
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(f"Tarefa não encontrada: {task_id}")

        target_day = parse_iso_date(day).isoformat()
        task.completed = not task.completed
        task.completed_date = target_day if task.completed else None
        self.save()
        return task

    def complete_task(self, task_id: str, day: str | None = None) -> Task:
        """Marca uma tarefa como concluída (idempotente)."""
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(f"Tarefa não encontrada: {task_id}")

        target_day = parse_iso_date(day).isoformat()
        if not task.completed or task.completed_date != target_day:
            task.completed = True
            task.completed_date = target_day
            self.save()
        return task

    def reschedule_task(
        self,
        task_id: str,
        shift: str | None = None,
        task_date: str | None = None,
        priority: str | None = None,
    ) -> Task:
        """Reagenda turno, data e/ou prioridade de uma tarefa existente."""
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(f"Tarefa não encontrada: {task_id}")

        if shift is not None:
            task.shift = validate_shift(shift)
        if task_date is not None:
            task.task_date = parse_iso_date(task_date).isoformat()
        if priority is not None:
            task.priority = validate_priority(priority)
        task.archived = False
        self.save()
        return task

    def find_task_by_id_or_title(
        self,
        task_id: str | None = None,
        title: str | None = None,
        only_pending: bool = False,
    ) -> Task | None:
        """Localiza tarefa ativa por ID exato ou por correspondência de título."""
        if task_id:
            found = self.get_task(task_id.strip())
            if found is not None and not found.archived:
                return found

        if not title:
            return None

        query = title.strip().lower()
        if not query:
            return None

        candidates = [
            t for t in self._tasks
            if not t.archived and (not only_pending or not t.completed)
        ]

        # 1. Correspondência exata de título
        for task in candidates:
            if task.title.lower() == query:
                return task

        # 2. Substring em qualquer direção
        for task in candidates:
            t_lower = task.title.lower()
            if query in t_lower or t_lower in query:
                return task

        # 3. Sobreposição de palavras relevantes
        query_words = {w for w in query.split() if len(w) >= 3}
        if query_words:
            best_task: Task | None = None
            best_score = 0
            for task in candidates:
                task_words = {w for w in task.title.lower().split() if len(w) >= 3}
                score = len(query_words & task_words)
                if score > best_score:
                    best_score = score
                    best_task = task
            if best_task is not None and best_score > 0:
                return best_task

        return None

    def tasks_for_ai_context(self, day: str | None = None) -> list[Task]:
        """Retorna tarefas de hoje e todas as pendentes (não arquivadas) para contexto da IA."""
        ref = parse_iso_date(day).isoformat()
        selected = [
            t for t in self._tasks
            if not t.archived and ((not t.completed) or t.task_date == ref or t.completed_date == ref)
        ]
        selected.sort(
            key=lambda t: (
                t.completed,
                t.task_date,
                PRIORITY_ORDER.get(t.priority, 1),
                SHIFT_ORDER.get(t.shift, 0),
            )
        )
        return selected

    def delete_task(self, task_id: str) -> bool:
        for index, task in enumerate(self._tasks):
            if task.id == task_id:
                del self._tasks[index]
                self.save()
                return True
        return False

    def clear_completed(self) -> int:
        before = len(self._tasks)
        self._tasks = [task for task in self._tasks if not (task.completed and not task.archived)]
        removed = before - len(self._tasks)
        if removed > 0:
            self.save()
        return removed

    # --- Check-in diário automático ---
    def overdue_pending_tasks(self, day: str | None = None) -> list[Task]:
        """Retorna tarefas pendentes (não arquivadas) de dias anteriores."""
        return [task for task in self._tasks if task.is_overdue_pending(day)]

    def pull_overdue_to_today(self, day: str | None = None) -> int:
        """Atualiza a data das tarefas pendentes de dias anteriores para hoje."""
        target = parse_iso_date(day).isoformat()
        count = 0
        for task in self._tasks:
            if task.is_overdue_pending(target):
                task.task_date = target
                count += 1
        if count > 0:
            self.save()
        return count

    def archive_overdue_tasks(self, day: str | None = None) -> int:
        """Arquiva todas as tarefas pendentes de dias anteriores."""
        target = parse_iso_date(day).isoformat()
        count = 0
        for task in self._tasks:
            if task.is_overdue_pending(target):
                task.archived = True
                count += 1
        if count > 0:
            self.save()
        return count

    def unarchive_task(self, task_id: str, day: str | None = None) -> Task:
        """Restaura uma tarefa arquivada para o dia atual."""
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(f"Tarefa não encontrada: {task_id}")
        task.archived = False
        task.task_date = parse_iso_date(day).isoformat()
        self.save()
        return task

    def list_tasks(
        self,
        status: str = "todas",
        priority: str = "todas",
        shift: str = "todos",
        search: str = "",
    ) -> list[Task]:
        status_key = status.lower()
        if status_key not in VALID_TASK_STATUS_FILTERS:
            raise ValueError(f"Filtro de status inválido: {status}")

        query = search.strip().lower()
        filtered: list[Task] = []

        for task in self._tasks:
            if status_key == "arquivadas":
                if not task.archived:
                    continue
            else:
                if task.archived:
                    continue
                if status_key == "pendentes" and task.completed:
                    continue
                if status_key == "concluidas" and not task.completed:
                    continue

            if priority != "todas" and task.priority != priority:
                continue
            if shift != "todos" and task.shift != shift:
                continue
            if query and query not in task.title.lower() and query not in task.category.lower():
                continue
            filtered.append(task)

        ordered = list(reversed(filtered))
        ordered.sort(
            key=lambda task: (
                task.completed,
                PRIORITY_ORDER.get(task.priority, 1),
                SHIFT_ORDER.get(task.shift, 0),
            )
        )
        return ordered

    def stats(self, day: str | None = None) -> dict[str, int]:
        ref = parse_iso_date(day).isoformat()
        active = [t for t in self._tasks if not t.archived]
        total = len(active)
        completed = sum(1 for t in active if t.completed)
        pending = total - completed
        archived = len(self._tasks) - total
        overdue = sum(1 for t in active if t.is_overdue_pending(ref))

        today_items = [t for t in active if t.task_date == ref or t.completed_date == ref]
        today_done = sum(1 for t in today_items if t.completed and t.completed_date == ref)

        return {
            "total": total,
            "pendentes": pending,
            "concluidas": completed,
            "arquivadas": archived,
            "atrasadas": overdue,
            "hoje_total": len(today_items),
            "hoje_concluidas": today_done,
        }


class DailyTaskManager:
    """Gerencia tasks diárias recorrentes (resetam todo dia e acompanham sequência)."""

    def __init__(self, storage_path: Path | str = DEFAULT_DAILY_TASKS_PATH) -> None:
        self.storage_path = Path(storage_path)
        self._tasks: list[DailyTask] = []
        self.load()

    def load(self) -> None:
        items = _load_json_list(self.storage_path)
        loaded: list[DailyTask] = []
        for item in items:
            if str(item.get("title", "")).strip():
                loaded.append(DailyTask.from_dict(item))
        self._tasks = loaded

    def save(self) -> None:
        _save_json_atomic(self.storage_path, [task.to_dict() for task in self._tasks])

    def add_daily_task(self, title: str, priority: str = "Média", shift: str = "Manhã") -> DailyTask:
        task = DailyTask(title=title, priority=priority, shift=shift)
        self._tasks.append(task)
        self.save()
        return task

    def get_daily_task(self, task_id: str) -> DailyTask | None:
        for task in self._tasks:
            if task.id == task_id:
                return task
        return None

    def update_daily_task(
        self,
        task_id: str,
        title: str | None = None,
        priority: str | None = None,
        shift: str | None = None,
    ) -> DailyTask:
        task = self.get_daily_task(task_id)
        if task is None:
            raise KeyError(f"Task diária não encontrada: {task_id}")

        new_title = validate_title(title) if title is not None else task.title
        new_priority = validate_priority(priority) if priority is not None else task.priority
        new_shift = validate_shift(shift) if shift is not None else task.shift

        task.title = new_title
        task.priority = new_priority
        task.shift = new_shift
        self.save()
        return task

    def toggle_today(self, task_id: str, day: str | None = None) -> DailyTask:
        task = self.get_daily_task(task_id)
        if task is None:
            raise KeyError(f"Task diária não encontrada: {task_id}")

        task.toggle_on(day)
        self.save()
        return task

    def delete_daily_task(self, task_id: str) -> bool:
        for index, task in enumerate(self._tasks):
            if task.id == task_id:
                del self._tasks[index]
                self.save()
                return True
        return False

    def list_daily_tasks(
        self,
        status: str = "todas",
        priority: str = "todas",
        shift: str = "todos",
        search: str = "",
        day: str | None = None,
    ) -> list[DailyTask]:
        status_key = status.lower()
        if status_key not in VALID_DAILY_STATUS_FILTERS:
            raise ValueError(f"Filtro de status inválido: {status}")

        query = search.strip().lower()
        filtered: list[DailyTask] = []

        for task in self._tasks:
            done_today = task.is_completed_on(day)
            if status_key == "pendentes" and done_today:
                continue
            if status_key == "concluidas" and not done_today:
                continue
            if priority != "todas" and task.priority != priority:
                continue
            if shift != "todos" and task.shift != shift:
                continue
            if query and query not in task.title.lower() and query not in task.category.lower():
                continue
            filtered.append(task)

        ordered = list(reversed(filtered))
        ordered.sort(
            key=lambda task: (
                task.is_completed_on(day),
                PRIORITY_ORDER.get(task.priority, 1),
                SHIFT_ORDER.get(task.shift, 0),
            )
        )
        return ordered

    def stats(self, day: str | None = None) -> dict[str, int]:
        total = len(self._tasks)
        completed = sum(1 for task in self._tasks if task.is_completed_on(day))
        return {
            "total": total,
            "pendentes": total - completed,
            "concluidas": completed,
        }


class MissionManager:
    """Gerencia missões (Diárias, Semanais e Mensais) com validação por entrada diária."""

    def __init__(self, storage_path: Path | str = DEFAULT_MISSIONS_PATH) -> None:
        self.storage_path = Path(storage_path)
        self._missions: list[Mission] = []
        self.load()

    def load(self) -> None:
        items = _load_json_list(self.storage_path)
        loaded: list[Mission] = []
        for item in items:
            if str(item.get("title", "")).strip():
                loaded.append(Mission.from_dict(item))
        self._missions = loaded

    def save(self) -> None:
        _save_json_atomic(self.storage_path, [mission.to_dict() for mission in self._missions])

    def add_mission(
        self,
        title: str,
        period: str = "Diária",
        priority: str = "Média",
        target_days: int | None = None,
    ) -> Mission:
        mission = Mission(
            title=title,
            period=period,
            priority=priority,
            target_days=target_days,
        )
        self._missions.append(mission)
        self.save()
        return mission

    def get_mission(self, mission_id: str) -> Mission | None:
        for mission in self._missions:
            if mission.id == mission_id:
                return mission
        return None

    def update_mission(
        self,
        mission_id: str,
        title: str | None = None,
        period: str | None = None,
        priority: str | None = None,
        target_days: int | None = None,
        update_target: bool = False,
    ) -> Mission:
        mission = self.get_mission(mission_id)
        if mission is None:
            raise KeyError(f"Missão não encontrada: {mission_id}")

        new_title = validate_title(title) if title is not None else mission.title
        new_period = validate_mission_period(period) if period is not None else mission.period
        new_priority = validate_priority(priority) if priority is not None else mission.priority

        if update_target:
            if target_days is not None and (not isinstance(target_days, int) or target_days < 1):
                raise ValueError("A meta de dias deve ser um número inteiro maior ou igual a 1.")
            mission.target_days = target_days

        mission.title = new_title
        mission.period = new_period
        mission.priority = new_priority
        self.save()
        return mission

    def validate_today(
        self,
        mission_id: str,
        note: str,
        day: str | None = None,
    ) -> Mission:
        mission = self.get_mission(mission_id)
        if mission is None:
            raise KeyError(f"Missão não encontrada: {mission_id}")

        mission.register_entry(note=note, day=day)
        self.save()
        return mission

    def undo_today(self, mission_id: str, day: str | None = None) -> Mission:
        mission = self.get_mission(mission_id)
        if mission is None:
            raise KeyError(f"Missão não encontrada: {mission_id}")

        if mission.remove_entry(day=day):
            self.save()
        return mission

    def delete_mission(self, mission_id: str) -> bool:
        for index, mission in enumerate(self._missions):
            if mission.id == mission_id:
                del self._missions[index]
                self.save()
                return True
        return False

    def list_missions(
        self,
        period: str = "todas",
        status: str = "todas",
        search: str = "",
        day: str | None = None,
    ) -> list[Mission]:
        status_key = status.lower()
        if status_key not in VALID_MISSION_STATUS_FILTERS:
            raise ValueError(f"Filtro de status inválido: {status}")

        query = search.strip().lower()
        filtered: list[Mission] = []

        for mission in self._missions:
            validated_today = mission.has_entry_on(day)
            if status_key == "pendentes" and validated_today:
                continue
            if status_key == "validadas" and not validated_today:
                continue
            if period != "todas" and mission.period != period:
                continue
            if query and query not in mission.title.lower():
                continue
            filtered.append(mission)

        ordered = list(reversed(filtered))
        ordered.sort(
            key=lambda m: (
                m.has_entry_on(day),
                MISSION_PERIOD_ORDER.get(m.period, 0),
                PRIORITY_ORDER.get(m.priority, 1),
            )
        )
        return ordered

    def stats(self, day: str | None = None) -> dict[str, int]:
        total = len(self._missions)
        validated_today = sum(1 for m in self._missions if m.has_entry_on(day))
        completed_period = sum(1 for m in self._missions if m.is_period_completed(day))
        return {
            "total": total,
            "pendentes_hoje": total - validated_today,
            "validadas_hoje": validated_today,
            "concluidas_periodo": completed_period,
        }


def build_daily_summary(
    task_manager: TaskManager,
    daily_manager: DailyTaskManager,
    mission_manager: MissionManager,
    day: str | None = None,
) -> dict[str, int]:
    """Calcula o resumo consolidado do dia ('X de Y tarefas concluídas hoje')."""
    ref = parse_iso_date(day).isoformat()
    t_stats = task_manager.stats(ref)
    d_stats = daily_manager.stats(ref)
    m_stats = mission_manager.stats(ref)

    done_today = t_stats["hoje_concluidas"] + d_stats["concluidas"] + m_stats["validadas_hoje"]
    total_today = t_stats["hoje_total"] + d_stats["total"] + m_stats["total"]

    return {
        "concluidas_hoje": done_today,
        "total_hoje": total_today,
        "atrasadas": t_stats["atrasadas"],
    }


def resumir_contexto_para_ia(
    task_manager: TaskManager,
    daily_manager: DailyTaskManager | None = None,
    mission_manager: MissionManager | None = None,
    day: str | None = None,
) -> str:
    """Monta um resumo compacto das tarefas de hoje e pendentes para enviar no prompt da IA."""
    ref = parse_iso_date(day).isoformat()
    tasks = task_manager.tasks_for_ai_context(ref)

    lines: list[str] = [f"Data de hoje: {ref} ({format_date_br(ref)})"]
    if not tasks:
        lines.append("Tarefas cadastradas (hoje/pendentes): nenhuma no momento.")
    else:
        lines.append("Tarefas (hoje e pendentes):")
        for t in tasks[:40]:
            status = "CONCLUÍDA" if t.completed else "PENDENTE"
            lines.append(
                f"- [id={t.id}] ({status}) {t.title} | Prioridade: {t.priority} | "
                f"Turno: {t.shift} | Categoria: {t.category} | Data: {t.task_date}"
            )

    if daily_manager is not None:
        d_stats = daily_manager.stats(ref)
        if d_stats["total"] > 0:
            lines.append(
                f"Tasks diárias hoje: {d_stats['concluidas']}/{d_stats['total']} feitas."
            )

    if mission_manager is not None:
        m_stats = mission_manager.stats(ref)
        if m_stats["total"] > 0:
            lines.append(
                f"Missões validadas hoje: {m_stats['validadas_hoje']}/{m_stats['total']}."
            )

    return "\n".join(lines)
