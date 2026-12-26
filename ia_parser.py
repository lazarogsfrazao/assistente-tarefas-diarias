from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, timedelta
import getpass
import os
import re
from typing import Any, Literal

from google import genai
from google.genai import types
import keyring
from pydantic import BaseModel, Field

PrioridadeLiteral = Literal["Alta", "Média", "Baixa"]
TurnoLiteral = Literal["Manhã", "Tarde", "Noite"]
TipoAcaoLiteral = Literal["criar", "concluir", "reagendar", "responder", "consultar_tool", "memorizar"]
ToolNomeLiteral = Literal["hora", "cotacao", "clima", "busca_google", "busca_youtube"]
OrigemGeracao = Literal["ia", "offline_fallback"]

DEFAULT_GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
KEYRING_SERVICE_NAME = "assistente_pessoal_gemini"
KEYRING_USERNAMES: tuple[str, ...] = ("GEMINI_API_KEY", "api_key", "default")

SYSTEM_PROMPT = (
    "Você é um assistente de organização pessoal. "
    "Analise o texto livre do usuário em português e extraia todas as tarefas práticas mencionadas. "
    "Para cada tarefa, defina:\n"
    "- titulo: frase curta, clara e acionável (comece com verbo quando possível);\n"
    "- prioridade: exatamente 'Alta', 'Média' ou 'Baixa';\n"
    "- turno: exatamente 'Manhã', 'Tarde' ou 'Noite' (infira pelo contexto quando não informado explicitamente);\n"
    "- categoria: categoria curta em português (ex.: Trabalho, Pessoal, Estudos, Saúde, Casa, Finanças ou Geral)."
)

ASSISTANT_SYSTEM_PROMPT = (
    "Você é um assistente pessoal inteligente que gerencia a lista de tarefas do usuário em português.\n"
    "Você receberá:\n"
    "1) O perfil e preferências do usuário (rotina, horários de foco e turnos preferidos por categoria);\n"
    "2) A memória curta do usuário (fatos e lembretes rápidos salvos anteriormente);\n"
    "3) A lista atual de tarefas de hoje e pendentes (cada uma com seu [id=...]);\n"
    "4) O pedido em linguagem natural do usuário.\n\n"
    "Retorne um JSON estruturado com:\n"
    "- mensagem_assistente: resposta curta, clara e útil em português confirmando as ações planejadas "
    "ou respondendo à pergunta do usuário (ex.: resumo do dia, sugestões de foco, fatos da memória);\n"
    "- acoes: lista de ações estruturadas. Cada ação deve ter `tipo` igual a:\n"
    "  * 'criar': cria nova tarefa (preencha `titulo`, `prioridade` ['Alta'|'Média'|'Baixa'], `turno` ['Manhã'|'Tarde'|'Noite'], `categoria` e opcionalmente `nova_data` YYYY-MM-DD). Use o perfil do usuário para escolher melhor prioridade e turno quando não forem ditos explicitamente.\n"
    "  * 'concluir': marca uma tarefa existente como concluída (preencha `task_id` exato do contexto e `titulo`).\n"
    "  * 'reagendar': muda turno, data (`nova_data` YYYY-MM-DD) e/ou prioridade de uma tarefa existente (preencha `task_id` exato do contexto, `titulo`, e os novos campos `turno`, `nova_data` e/ou `prioridade`).\n"
    "  * 'memorizar': guarda um fato ou lembrete curto na memória (`memory_store.json`) quando o usuário pedir para lembrar/anotar um fato pessoal (preencha `titulo` com o fato e `categoria` com 'Fato' ou 'Lembrete').\n"
    "  * 'responder': quando o usuário apenas pede um resumo, conselho ou consulta sobre as tarefas ou memória (preencha `mensagem_assistente`).\n"
    "  * 'consultar_tool': quando o usuário pede uma ferramenta externa/sistema. Preencha `tool_nome` com um destes valores exatos:\n"
    "      - 'hora' (sem `tool_param`, para saber hora/data atual);\n"
    "      - 'cotacao' (`tool_param` = 'USD', 'EUR', 'BTC' ou código da moeda);\n"
    "      - 'clima' (`tool_param` = nome da cidade; se não informada, use 'Campo Grande');\n"
    "      - 'busca_google' (`tool_param` = termo de pesquisa no Google);\n"
    "      - 'busca_youtube' (`tool_param` = termo de pesquisa no YouTube).\n"
    "Um único pedido pode gerar várias ações combinadas (ex.: consultar cotação, concluir 1 tarefa e criar 1 nova)."
)

# Palavras-chave para o fallback offline
_HIGH_PRIORITY_WORDS = (
    "urgente",
    "urgência",
    "urgencia",
    "prioridade alta",
    "muito importante",
    "importante",
    "crítico",
    "critico",
    "imediato",
    "agora",
    "prazo",
    "vence",
    "vencimento",
    "asap",
    "hoje mesmo",
)

_LOW_PRIORITY_WORDS = (
    "prioridade baixa",
    "baixa prioridade",
    "sem pressa",
    "quando der",
    "se der",
    "opcional",
    "talvez",
    "lazer",
    "se sobrar tempo",
)

_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Finanças",
        ("boleto", "pagar", "conta", "banco", "fatura", "pix", "imposto", "salário", "salario", "dinheiro", "financeir"),
    ),
    (
        "Trabalho",
        ("relatório", "relatorio", "reunião", "reuniao", "cliente", "email", "e-mail", "projeto", "equipe", "planilha", "apresentação", "apresentacao", "chefe", "deploy", "trabalho", "escritório", "escritorio"),
    ),
    (
        "Estudos",
        ("estudar", "curso", "aula", "prova", "livro", "ler ", "faculdade", "python", "inglês", "ingles", "exercício", "exercicio", "pesquisa", "matéria", "materia"),
    ),
    (
        "Saúde",
        ("médico", "medico", "dentista", "exame", "remédio", "remedio", "academia", "treinar", "correr", "caminhada", "consulta", "terapia", "água", "agua"),
    ),
    (
        "Casa",
        ("mercado", "supermercado", "compras", "limpar", "lavar", "louça", "louca", "roupa", "cozinhar", "lixo", "consertar", "casa", "cachorro", "gato", "pet"),
    ),
    (
        "Pessoal",
        ("família", "familia", "amigo", "ligar", "aniversário", "aniversario", "viagem", "cabelo", "documento"),
    ),
)

_SUMMARY_TRIGGERS = (
    "resumo",
    "como estou",
    "como está meu dia",
    "como esta meu dia",
    "o que falta",
    "quais tarefas",
    "quantas tarefas",
    "status do dia",
    "meu dia",
    "pendentes",
)

_COMPLETE_PREFIX = re.compile(
    r"^(?:concluir|conclua|concluí|conclui|terminei(?:\s+de)?|finalizei(?:\s+de)?|já\s+fiz|ja\s+fiz|marcar\s+como\s+(?:feita|concluída|concluida)|marque\s+como\s+(?:feita|concluída|concluida))\s+",
    re.IGNORECASE,
)

_RESCHEDULE_PREFIX = re.compile(
    r"^(?:mover|mova|reagendar|reagende|passar|passe|adiar|adie|jogar|jogue|transferir|transfira)\s+",
    re.IGNORECASE,
)

_MEMORY_PREFIX = re.compile(
    r"^(?:lembre(?:-se)?\s+que|lembrar\s+que|guarde(?:\s+na\s+mem[óo]ria)?(?:\s+que)?|memorize(?:\s+que)?|anote\s+na\s+mem[óo]ria(?:\s+que)?)\s*:?\s*",
    re.IGNORECASE,
)

_HOUR_PATTERN = re.compile(r"\b(\d{1,2})\s*(?:h|:\d{2})\b", re.IGNORECASE)
_BULLET_PREFIX = re.compile(r"^\s*(?:[-*•]+|\d+[.)])\s*")
_LEADING_CONNECTOR = re.compile(r"^(?:e\s+|também\s+|tambem\s+|depois\s+|então\s+|entao\s+)", re.IGNORECASE)
_SHIFT_SPLIT_PATTERN = re.compile(
    r",\s+(?=(?:de\s+manhã|de\s+manha|pela\s+manhã|pela\s+manha|à\s+tarde|a\s+tarde|de\s+tarde|à\s+noite|a\s+noite|de\s+noite)\b)",
    re.IGNORECASE,
)


class IAParserError(Exception):
    """Erro amigável retornado ao usuário pela camada de geração de tarefas."""


class TarefaGeradaIA(BaseModel):
    titulo: str = Field(..., description="Título curto e claro da tarefa.")
    prioridade: PrioridadeLiteral = Field(..., description="Prioridade: Alta, Média ou Baixa.")
    turno: TurnoLiteral = Field(..., description="Turno: Manhã, Tarde ou Noite.")
    categoria: str = Field(..., description="Categoria curta da tarefa (ex.: Trabalho, Pessoal, Estudos, Saúde).")


class ListaTarefasIA(BaseModel):
    tarefas: list[TarefaGeradaIA] = Field(
        default_factory=list,
        description="Lista de tarefas extraídas do texto livre.",
    )


class ResultadoGeracaoIA(BaseModel):
    tarefas: list[TarefaGeradaIA]
    origem: OrigemGeracao
    motivo_fallback: str | None = None


class AcaoAssistenteIA(BaseModel):
    tipo: TipoAcaoLiteral = Field(
        ...,
        description="Tipo da ação: criar, concluir, reagendar, responder ou consultar_tool.",
    )
    task_id: str | None = Field(default=None, description="ID exato da tarefa existente (para concluir ou reagendar).")
    titulo: str | None = Field(default=None, description="Título da tarefa nova (criar) ou alvo (concluir/reagendar).")
    prioridade: PrioridadeLiteral | None = Field(default=None, description="Prioridade: Alta, Média ou Baixa.")
    turno: TurnoLiteral | None = Field(default=None, description="Turno: Manhã, Tarde ou Noite.")
    categoria: str | None = Field(default=None, description="Categoria curta da tarefa.")
    nova_data: str | None = Field(default=None, description="Nova data YYYY-MM-DD (opcional em criar/reagendar).")
    tool_nome: ToolNomeLiteral | None = Field(
        default=None,
        description="Nome da ferramenta quando tipo='consultar_tool': hora, cotacao, clima, busca_google ou busca_youtube.",
    )
    tool_param: str | None = Field(
        default=None,
        description="Parâmetro da ferramenta (ex.: USD/EUR/BTC, cidade ou termo de busca).",
    )
    mensagem_assistente: str | None = Field(
        default=None,
        description="Mensagem do assistente para exibir ao usuário (especialmente quando tipo='responder').",
    )


class RespostaAssistenteIA(BaseModel):
    mensagem_assistente: str = Field(
        ...,
        description="Resumo amigável em português confirmando as ações ou respondendo ao usuário.",
    )
    acoes: list[AcaoAssistenteIA] = Field(
        default_factory=list,
        description="Lista de ações estruturadas (criar, concluir, reagendar, responder).",
    )


class ResultadoAssistenteIA(BaseModel):
    acoes: list[AcaoAssistenteIA]
    mensagem_assistente: str
    origem: OrigemGeracao
    motivo_fallback: str | None = None


class ContextoAssistente(BaseModel):
    """Entrada padronizada para qualquer provedor de IA (Gemini, offline ou local futuro)."""

    texto_livre: str
    contexto_tarefas: str = ""
    perfil_usuario: str = ""
    memoria_curta: str = ""
    tarefas_existentes: list[dict[str, Any]] = Field(default_factory=list)
    perfil_dict: dict[str, Any] | None = None
    hoje_iso: str | None = None


class ProviderFallbackError(Exception):
    """Sinaliza ao orquestrador que o provedor principal está indisponível e deve acionar fallback."""


class AssistenteProvider(ABC):
    """Contrato simples para provedores de IA (Gemini padrão, offline ou futuro provedor local)."""

    nome: str = "provider"

    @abstractmethod
    def disponivel(self) -> bool:
        """Retorna True se o provedor tem os requisitos mínimos para tentar executar."""

    @abstractmethod
    def processar(self, ctx: ContextoAssistente) -> ResultadoAssistenteIA:
        """Processa o comando contextual e devolve ResultadoAssistenteIA estruturado."""


# ----------------------------------------------------------------------
# CHAVE DE API (AMBIENTE -> KEYRING)
# ----------------------------------------------------------------------
def obter_api_key(service_name: str = KEYRING_SERVICE_NAME) -> str | None:
    """Busca GEMINI_API_KEY primeiro no ambiente e depois no keyring."""
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key

    candidates: list[str] = list(KEYRING_USERNAMES)
    try:
        current_user = getpass.getuser()
        if current_user and current_user not in candidates:
            candidates.append(current_user)
    except Exception:
        pass

    for username in candidates:
        try:
            secret = keyring.get_password(service_name, username)
        except Exception:
            break
        if secret and secret.strip():
            return secret.strip()

    return None


def origem_api_key(service_name: str = KEYRING_SERVICE_NAME) -> Literal["ambiente", "keyring", "nenhuma"]:
    """Informa de onde a GEMINI_API_KEY está sendo lida sem expor seu valor."""
    if os.environ.get("GEMINI_API_KEY", "").strip():
        return "ambiente"

    candidates: list[str] = list(KEYRING_USERNAMES)
    try:
        current_user = getpass.getuser()
        if current_user and current_user not in candidates:
            candidates.append(current_user)
    except Exception:
        pass

    for username in candidates:
        try:
            secret = keyring.get_password(service_name, username)
        except Exception:
            break
        if secret and secret.strip():
            return "keyring"

    return "nenhuma"


def salvar_api_key_keyring(api_key: str, service_name: str = KEYRING_SERVICE_NAME) -> None:
    """Salva GEMINI_API_KEY no cofre seguro do sistema via keyring."""
    cleaned = api_key.strip()
    if not cleaned:
        raise ValueError("A chave GEMINI_API_KEY não pode ficar vazia.")
    keyring.set_password(service_name, "GEMINI_API_KEY", cleaned)


def remover_api_key_keyring(service_name: str = KEYRING_SERVICE_NAME) -> bool:
    """Remove GEMINI_API_KEY salva no keyring (se existir)."""
    removed = False
    candidates: list[str] = list(KEYRING_USERNAMES)
    try:
        current_user = getpass.getuser()
        if current_user and current_user not in candidates:
            candidates.append(current_user)
    except Exception:
        pass

    for username in candidates:
        try:
            if keyring.get_password(service_name, username):
                keyring.delete_password(service_name, username)
                removed = True
        except Exception:
            continue
    return removed


# ----------------------------------------------------------------------
# DETECÇÃO DE ERROS E FALLBACK OFFLINE
# ----------------------------------------------------------------------
def _eh_erro_rede_timeout_ou_cota(exc: Exception) -> tuple[bool, str]:
    msg = str(exc)
    lower = msg.lower()

    if isinstance(exc, TimeoutError) or any(t in lower for t in ("timeout", "timed out", "deadline exceeded")):
        return True, "Tempo limite excedido ao consultar o Gemini (timeout)."

    if isinstance(exc, (ConnectionError, OSError)) or any(
        t in lower
        for t in (
            "connection",
            "connect",
            "getaddrinfo",
            "nodename",
            "network",
            "unreachable",
            "dns",
            "ssl",
            "remoteprotocolerror",
            "httpx",
            "service unavailable",
            "503",
        )
    ):
        return True, "Falha de rede ao conectar à API do Gemini."

    if any(t in lower for t in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return True, "Cota ou limite de requisições da API do Gemini atingido."

    return False, msg


def _inferir_prioridade_offline(trecho: str) -> PrioridadeLiteral:
    lower = trecho.lower()
    if "!" in trecho or any(word in lower for word in _HIGH_PRIORITY_WORDS):
        return "Alta"
    if any(word in lower for word in _LOW_PRIORITY_WORDS):
        return "Baixa"
    return "Média"


def _inferir_turno_explicito_offline(trecho: str) -> TurnoLiteral | None:
    lower = trecho.lower()

    if any(token in lower for token in ("noite", "jantar", "antes de dormir", "dormir", "madrugada")):
        return "Noite"
    if any(token in lower for token in ("tarde", "depois do almoço", "depois do almoco", "almoço", "almoco")):
        return "Tarde"
    if any(token in lower for token in ("manhã", "manha", "cedo", "café", "cafe", "acordar")):
        return "Manhã"

    match = _HOUR_PATTERN.search(lower)
    if match:
        hour = int(match.group(1))
        if 18 <= hour <= 23:
            return "Noite"
        if 12 <= hour <= 17:
            return "Tarde"
        if 5 <= hour <= 11:
            return "Manhã"

    return None


def _inferir_turno_offline(trecho: str, categoria: str | None = None, perfil: dict[str, Any] | None = None) -> TurnoLiteral:
    explicit = _inferir_turno_explicito_offline(trecho)
    if explicit is not None:
        return explicit

    if perfil and categoria:
        prefs = perfil.get("turnos_preferidos", {})
        if isinstance(prefs, dict):
            pref = prefs.get(categoria)
            if pref in ("Manhã", "Tarde", "Noite"):
                return pref

    return "Manhã"


def _inferir_categoria_offline(trecho: str) -> str:
    lower = f" {trecho.lower()} "
    for categoria, palavras in _CATEGORY_KEYWORDS:
        if any(palavra in lower for palavra in palavras):
            return categoria
    return "Geral"


def _limpar_titulo_offline(trecho: str) -> str:
    cleaned = _BULLET_PREFIX.sub("", trecho).strip()
    cleaned = _LEADING_CONNECTOR.sub("", cleaned).strip(" .;-")
    if not cleaned:
        return ""
    return cleaned[0].upper() + cleaned[1:]


def _quebrar_trechos_offline(texto_livre: str) -> list[str]:
    segmentos: list[str] = []
    for raw_line in texto_livre.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        for semi_part in line.split(";"):
            semi_part = semi_part.strip()
            if not semi_part:
                continue
            for shift_part in _SHIFT_SPLIT_PATTERN.split(semi_part):
                for and_part in re.split(
                    r",\s+e\s+|\s+e\s+(?=(?:à|a|de|pela)\s+(?:manhã|manha|tarde|noite)\b|(?:concluir|conclua|terminei|mover|mova|reagendar|reagende|adiar|criar|adicionar)\b)",
                    shift_part,
                    flags=re.IGNORECASE,
                ):
                    part = and_part.strip()
                    if part:
                        segmentos.append(part)
    return segmentos


def fallback_offline_tarefas(
    texto_livre: str,
    perfil: dict[str, Any] | None = None,
) -> list[TarefaGeradaIA]:
    """Extrai tarefas localmente por heurística quando não há chave ou a API está indisponível."""
    texto = texto_livre.strip()
    if not texto:
        raise IAParserError("Digite uma descrição das tarefas no campo de texto antes de gerar.")

    trechos = _quebrar_trechos_offline(texto)
    tarefas: list[TarefaGeradaIA] = []

    for trecho in trechos:
        titulo = _limpar_titulo_offline(trecho)
        if not titulo:
            continue
        categoria = _inferir_categoria_offline(trecho)
        tarefas.append(
            TarefaGeradaIA(
                titulo=titulo,
                prioridade=_inferir_prioridade_offline(trecho),
                turno=_inferir_turno_offline(trecho, categoria=categoria, perfil=perfil),
                categoria=categoria,
            )
        )

    if not tarefas:
        raise IAParserError("Não foi possível extrair tarefas do texto informado.")

    return tarefas


def _localizar_tarefa_snapshot(
    query_text: str,
    tarefas_existentes: list[dict[str, Any]],
    only_pending: bool = True,
) -> dict[str, Any] | None:
    query = query_text.strip().lower()
    if not query or not tarefas_existentes:
        return None

    candidates = [
        t for t in tarefas_existentes
        if not t.get("archived") and (not only_pending or not t.get("completed"))
    ]

    for item in candidates:
        title = str(item.get("title", "")).lower()
        if title == query or query in title or title in query:
            return item

    query_words = {w for w in re.findall(r"[a-zà-ú0-9]{3,}", query)}
    best_item: dict[str, Any] | None = None
    best_score = 0
    for item in candidates:
        title_words = {w for w in re.findall(r"[a-zà-ú0-9]{3,}", str(item.get("title", "")).lower())}
        score = len(query_words & title_words)
        if score > best_score:
            best_score = score
            best_item = item
    return best_item if best_score > 0 else None


def _detectar_tools_offline(trecho: str) -> list[AcaoAssistenteIA]:
    """Detecta pedidos de hora, cotação (USD/EUR/BTC), clima, busca_google e busca_youtube."""
    lower = trecho.strip().lower()
    if not lower:
        return []

    found: list[AcaoAssistenteIA] = []

    # 1. Busca no YouTube (verificar antes do Google)
    yt_match = re.search(
        r"(?:buscar|busque|pesquisar|pesquise|procurar|procure|abrir|ver|vídeo|video|videos|vídeos)?\s*"
        r"(?:no\s+youtube|youtube)\s*(?:sobre|por|:|-)?\s*(.+)?$",
        trecho,
        re.IGNORECASE,
    )
    yt_prefix = re.search(
        r"(?:buscar|busque|pesquisar|pesquise|procurar|procure)\s+(.+?)\s+no\s+youtube\b",
        trecho,
        re.IGNORECASE,
    )
    if "youtube" in lower:
        termo = ""
        if yt_prefix:
            termo = yt_prefix.group(1)
        elif yt_match and yt_match.group(1):
            termo = yt_match.group(1)
        else:
            termo = re.sub(r"\b(?:no\s+)?youtube\b", "", trecho, flags=re.IGNORECASE)
        termo = re.sub(
            r"^(?:buscar|busque|pesquisar|pesquise|procurar|procure|abrir|abra|ver|sobre|por|vídeo|video|vídeos|videos)\s+",
            "",
            termo.strip(" :?!."),
            flags=re.IGNORECASE,
        ).strip(" :?!.")
        if termo:
            found.append(AcaoAssistenteIA(tipo="consultar_tool", tool_nome="busca_youtube", tool_param=termo))
            return found

    # 2. Busca no Google
    google_prefix = re.search(
        r"(?:buscar|busque|pesquisar|pesquise|procurar|procure)\s+(.+?)\s+no\s+google\b",
        trecho,
        re.IGNORECASE,
    )
    google_generic = re.search(
        r"^(?:pesquisar|pesquise|buscar\s+no\s+google|busque\s+no\s+google|busca\s+google|procurar\s+no\s+google|google)\s*(?:sobre|por|:|-)?\s*(.+)$",
        trecho,
        re.IGNORECASE,
    )
    if google_prefix or google_generic:
        termo = (google_prefix.group(1) if google_prefix else google_generic.group(1)).strip(" :?!.")
        termo = re.sub(r"\bno\s+google\b", "", termo, flags=re.IGNORECASE).strip(" :?!.")
        if termo:
            found.append(AcaoAssistenteIA(tipo="consultar_tool", tool_nome="busca_google", tool_param=termo))
            return found

    # 3. Hora atual
    if re.search(
        r"\b(?:que\s+horas|qual\s+(?:é\s+|e\s+)?a\s+hora|hora\s+atual|horário\s+agora|horario\s+agora|horas\s+são|horas\s+sao)\b|^hora\??$",
        lower,
    ):
        found.append(AcaoAssistenteIA(tipo="consultar_tool", tool_nome="hora"))

    # 4. Cotação (USD / EUR / BTC)
    cotacao_context = any(
        w in lower
        for w in (
            "cotação",
            "cotacao",
            "quanto está",
            "quanto esta",
            "quanto custa",
            "valor do",
            "valor da",
            "preço do",
            "preco do",
            "câmbio",
            "cambio",
            "usd",
            "eur",
            "btc",
            "dólar",
            "dolar",
            "euro",
            "bitcoin",
        )
    )
    if cotacao_context and not any(w in lower for w in ("pagar ", "comprar ", "transferir ")):
        moedas: list[str] = []
        if re.search(r"\b(?:dólar|dolar|usd)\b", lower):
            moedas.append("USD")
        if re.search(r"\b(?:euro|eur)\b", lower):
            moedas.append("EUR")
        if re.search(r"\b(?:bitcoin|btc)\b", lower):
            moedas.append("BTC")
        if not moedas and any(w in lower for w in ("cotação", "cotacao", "câmbio", "cambio")):
            moedas.append("USD")
        for moeda in moedas:
            found.append(AcaoAssistenteIA(tipo="consultar_tool", tool_nome="cotacao", tool_param=moeda))

    # 5. Clima (padrão Campo Grande quando cidade não especificada)
    if any(w in lower for w in ("clima", "previsão do tempo", "previsao do tempo", "temperatura", "tempo em ", "tempo na ", "tempo no ")):
        city_match = re.search(
            r"(?:clima|tempo|temperatura)\s+(?:em|na|no|de|para)\s+([A-Za-zÀ-ÿ\s\-]+)",
            trecho,
            re.IGNORECASE,
        )
        cidade = "Campo Grande"
        if city_match:
            extracted = re.split(r"\b(?:hoje|agora|amanhã|amanha)\b|[?!.,;]", city_match.group(1), flags=re.IGNORECASE)[0].strip()
            if extracted:
                cidade = extracted
        found.append(AcaoAssistenteIA(tipo="consultar_tool", tool_nome="clima", tool_param=cidade))

    return found


def fallback_offline_assistente(
    texto_livre: str,
    tarefas_existentes: list[dict[str, Any]] | None = None,
    perfil: dict[str, Any] | None = None,
    hoje_iso: str | None = None,
) -> RespostaAssistenteIA:
    """Interpreta tools (hora, cotação, clima, buscas) e ações de tarefas no modo offline."""
    texto = texto_livre.strip()
    if not texto:
        raise IAParserError("Digite um comando ou suas tarefas no campo de texto.")

    ref_date = date.fromisoformat(hoje_iso) if hoje_iso else date.today()
    ref_iso = ref_date.isoformat()
    snapshot = list(tarefas_existentes or [])

    # Detecta tools antes de interpretar resumo ou criação de tarefas
    trechos = _quebrar_trechos_offline(texto)
    acoes: list[AcaoAssistenteIA] = []
    counts = {"criar": 0, "concluir": 0, "reagendar": 0, "consultar_tool": 0}
    trechos_restantes: list[str] = []

    for trecho in trechos:
        limpo = _BULLET_PREFIX.sub("", trecho).strip()
        limpo = _LEADING_CONNECTOR.sub("", limpo).strip()
        if not limpo:
            continue
        tools_detectadas = _detectar_tools_offline(limpo)
        if tools_detectadas:
            acoes.extend(tools_detectadas)
            counts["consultar_tool"] += len(tools_detectadas)
        else:
            trechos_restantes.append(limpo)

    # Se só houve tools, retorna direto sem criar tarefas
    if not trechos_restantes and acoes:
        return RespostaAssistenteIA(
            mensagem_assistente=f"Executando {counts['consultar_tool']} consulta(s) no modo offline.",
            acoes=acoes,
        )

    texto_restante = "\n".join(trechos_restantes)
    lower_rest = texto_restante.lower()
    if trechos_restantes and any(trigger in lower_rest for trigger in _SUMMARY_TRIGGERS) and not (
        _COMPLETE_PREFIX.search(texto_restante) or _RESCHEDULE_PREFIX.search(texto_restante)
    ):
        ativos = [t for t in snapshot if not t.get("archived")]
        pendentes = [t for t in ativos if not t.get("completed")]
        concluidas_hoje = [t for t in ativos if t.get("completed") and t.get("completed_date") == ref_iso]
        altas = [t for t in pendentes if t.get("priority") == "Alta"]
        msg = (
            f"Resumo offline do dia: {len(concluidas_hoje)} tarefa(s) concluída(s) hoje e "
            f"{len(pendentes)} pendente(s)"
        )
        if altas:
            msg += f" ({len(altas)} de prioridade Alta — comece por '{altas[0].get('title')}')."
        else:
            msg += "."
        acoes.append(AcaoAssistenteIA(tipo="responder", mensagem_assistente=msg))
        return RespostaAssistenteIA(mensagem_assistente=msg, acoes=acoes)

    for limpo in trechos_restantes:
        # 0. Memorizar fato/lembrete curto
        if _MEMORY_PREFIX.match(limpo):
            fato = _MEMORY_PREFIX.sub("", limpo).strip(" .;-")
            if fato:
                fato = fato[0].upper() + fato[1:]
                acoes.append(AcaoAssistenteIA(tipo="memorizar", titulo=fato, categoria="Lembrete"))
                counts["criar"] += 1
                continue

        # 1. Concluir
        if _COMPLETE_PREFIX.match(limpo):
            alvo_texto = _COMPLETE_PREFIX.sub("", limpo).strip(" .;-")
            alvo = _localizar_tarefa_snapshot(alvo_texto, snapshot, only_pending=True)
            if alvo is not None:
                acoes.append(
                    AcaoAssistenteIA(
                        tipo="concluir",
                        task_id=str(alvo["id"]),
                        titulo=str(alvo["title"]),
                    )
                )
                counts["concluir"] += 1
                continue
            acoes.append(
                AcaoAssistenteIA(
                    tipo="concluir",
                    titulo=alvo_texto or limpo,
                )
            )
            counts["concluir"] += 1
            continue

        # 2. Reagendar
        if _RESCHEDULE_PREFIX.match(limpo):
            resto = _RESCHEDULE_PREFIX.sub("", limpo).strip(" .;-")
            novo_turno: TurnoLiteral | None = None
            nova_data: str | None = None

            m_para = re.search(r"\bpara\s+(?:a\s+|o\s+)?(.+)$", resto, re.IGNORECASE)
            destino_str = m_para.group(1) if m_para else resto
            alvo_str = resto[: m_para.start()].strip() if m_para else resto

            novo_turno = _inferir_turno_explicito_offline(destino_str)
            if "amanhã" in destino_str.lower() or "amanha" in destino_str.lower():
                nova_data = (ref_date + timedelta(days=1)).isoformat()
            elif "hoje" in destino_str.lower():
                nova_data = ref_iso

            turno_origem = _inferir_turno_explicito_offline(alvo_str)
            if turno_origem and any(w in alvo_str.lower() for w in ("tarefas", "todas", "pendentes")):
                correspondentes = [
                    t for t in snapshot
                    if not t.get("archived") and not t.get("completed") and t.get("shift") == turno_origem
                ]
                for item in correspondentes:
                    acoes.append(
                        AcaoAssistenteIA(
                            tipo="reagendar",
                            task_id=str(item["id"]),
                            titulo=str(item["title"]),
                            turno=novo_turno,
                            nova_data=nova_data,
                        )
                    )
                    counts["reagendar"] += 1
                if correspondentes:
                    continue

            alvo = _localizar_tarefa_snapshot(alvo_str, snapshot, only_pending=True)
            if alvo is not None:
                acoes.append(
                    AcaoAssistenteIA(
                        tipo="reagendar",
                        task_id=str(alvo["id"]),
                        titulo=str(alvo["title"]),
                        turno=novo_turno,
                        nova_data=nova_data,
                    )
                )
                counts["reagendar"] += 1
                continue

        # 3. Criar (padrão)
        titulo = _limpar_titulo_offline(limpo)
        if not titulo:
            continue
        categoria = _inferir_categoria_offline(limpo)
        turno = _inferir_turno_offline(limpo, categoria=categoria, perfil=perfil)
        nova_data_criar = (
            (ref_date + timedelta(days=1)).isoformat()
            if ("amanhã" in limpo.lower() or "amanha" in limpo.lower())
            else None
        )
        acoes.append(
            AcaoAssistenteIA(
                tipo="criar",
                titulo=titulo,
                prioridade=_inferir_prioridade_offline(limpo),
                turno=turno,
                categoria=categoria,
                nova_data=nova_data_criar,
            )
        )
        counts["criar"] += 1

    if not acoes:
        raise IAParserError("Não foi possível interpretar ações nesse texto.")

    partes: list[str] = []
    if counts["consultar_tool"]:
        partes.append(f"consultar {counts['consultar_tool']} ferramenta(s)")
    if counts["criar"]:
        partes.append(f"criar {counts['criar']} tarefa(s)")
    if counts["concluir"]:
        partes.append(f"concluir {counts['concluir']} tarefa(s)")
    if counts["reagendar"]:
        partes.append(f"reagendar {counts['reagendar']} tarefa(s)")
    resumo = "Modo offline: pronto para " + ", ".join(partes) + "."

    return RespostaAssistenteIA(mensagem_assistente=resumo, acoes=acoes)


def fallback_offline_acoes(
    texto_livre: str,
    tarefas_existentes: list[dict[str, Any]] | None = None,
    perfil: dict[str, Any] | None = None,
    hoje_iso: str | None = None,
) -> RespostaAssistenteIA:
    """Alias compatível que delega para fallback_offline_assistente."""
    return fallback_offline_assistente(
        texto_livre,
        tarefas_existentes=tarefas_existentes,
        perfil=perfil,
        hoje_iso=hoje_iso,
    )


def _traduzir_erro_fatal_api(exc: Exception) -> IAParserError:
    msg = str(exc)
    lower = msg.lower()
    if any(token in lower for token in ("api_key_invalid", "api key not valid", "401", "403", "unauthenticated", "permission_denied")):
        return IAParserError(
            "Sua chave GEMINI_API_KEY foi recusada pela API.\n"
            "Verifique se a chave está correta e ativa."
        )
    return IAParserError(f"Erro ao consultar o assistente IA: {msg}")


# ----------------------------------------------------------------------
# PROVEDORES PLUGÁVEIS (GEMINI PADRÃO + OFFLINE FALLBACK)
# ----------------------------------------------------------------------
class OfflineFallbackProvider(AssistenteProvider):
    """Provedor local determinístico (sem internet e sem chave de API)."""

    nome = "offline_fallback"

    def disponivel(self) -> bool:
        return True

    def processar(self, ctx: ContextoAssistente, motivo: str | None = None) -> ResultadoAssistenteIA:
        fb = fallback_offline_assistente(
            ctx.texto_livre,
            tarefas_existentes=ctx.tarefas_existentes,
            perfil=ctx.perfil_dict,
            hoje_iso=ctx.hoje_iso,
        )
        return ResultadoAssistenteIA(
            acoes=fb.acoes,
            mensagem_assistente=fb.mensagem_assistente,
            origem="offline_fallback",
            motivo_fallback=motivo,
        )


class GeminiProvider(AssistenteProvider):
    """Provedor padrão usando Google Gemini (google-genai + pydantic + response_schema)."""

    nome = "ia"

    def __init__(self, model: str = DEFAULT_GEMINI_MODEL, api_key: str | None = None) -> None:
        self.model = model
        self._explicit_api_key = api_key

    def _resolver_chave(self) -> str:
        if self._explicit_api_key is not None:
            return self._explicit_api_key.strip()
        return (obter_api_key() or "").strip()

    def disponivel(self) -> bool:
        return bool(self._resolver_chave())

    def _montar_prompt(self, ctx: ContextoAssistente) -> str:
        return (
            f"{ASSISTANT_SYSTEM_PROMPT}\n\n"
            f"=== PERFIL E PREFERÊNCIAS DO USUÁRIO ===\n"
            f"{ctx.perfil_usuario.strip() or 'Sem perfil personalizado.'}\n\n"
            f"=== MEMÓRIA CURTA (FATOS E LEMBRETES) ===\n"
            f"{ctx.memoria_curta.strip() or 'Nenhum fato ou lembrete salvo.'}\n\n"
            f"=== CONTEXTO ATUAL DAS TAREFAS ===\n"
            f"{ctx.contexto_tarefas.strip() or 'Nenhuma tarefa cadastrada no momento.'}\n\n"
            f"=== COMANDO DO USUÁRIO ===\n"
            f"{ctx.texto_livre.strip()}"
        )

    def processar(self, ctx: ContextoAssistente) -> ResultadoAssistenteIA:
        chave = self._resolver_chave()
        if not chave:
            raise ProviderFallbackError(
                "Chave GEMINI_API_KEY não encontrada no ambiente nem no keyring (assistente_pessoal_gemini)."
            )

        prompt_completo = self._montar_prompt(ctx)
        try:
            client = genai.Client(api_key=chave)
            response = client.models.generate_content(
                model=self.model,
                contents=prompt_completo,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=RespostaAssistenteIA,
                    temperature=0.2,
                ),
            )
        except Exception as exc:
            deve_fazer_fallback, motivo = _eh_erro_rede_timeout_ou_cota(exc)
            if deve_fazer_fallback:
                raise ProviderFallbackError(motivo) from exc
            raise _traduzir_erro_fatal_api(exc) from exc

        parsed: RespostaAssistenteIA | None = None
        raw_parsed = getattr(response, "parsed", None)
        if isinstance(raw_parsed, RespostaAssistenteIA):
            parsed = raw_parsed
        else:
            raw_text = (getattr(response, "text", None) or "").strip()
            if raw_text:
                try:
                    parsed = RespostaAssistenteIA.model_validate_json(raw_text)
                except Exception:
                    parsed = None

        if parsed is None:
            raise ProviderFallbackError(
                "Resposta da IA fora do esquema esperado; aplicado processamento offline."
            )

        acoes_validas: list[AcaoAssistenteIA] = []
        for acao in parsed.acoes:
            if acao.tipo == "criar":
                titulo = (acao.titulo or "").strip()
                if not titulo:
                    continue
                acoes_validas.append(
                    AcaoAssistenteIA(
                        tipo="criar",
                        titulo=titulo,
                        prioridade=acao.prioridade or "Média",
                        turno=acao.turno or "Manhã",
                        categoria=(acao.categoria or "Geral").strip() or "Geral",
                        nova_data=acao.nova_data,
                    )
                )
            elif acao.tipo in ("concluir", "reagendar"):
                if not (acao.task_id or (acao.titulo and acao.titulo.strip())):
                    continue
                acoes_validas.append(acao)
            elif acao.tipo == "responder":
                acoes_validas.append(
                    AcaoAssistenteIA(
                        tipo="responder",
                        mensagem_assistente=(acao.mensagem_assistente or parsed.mensagem_assistente).strip(),
                    )
                )
            elif acao.tipo == "memorizar":
                fato = (acao.titulo or acao.mensagem_assistente or "").strip()
                if fato:
                    acoes_validas.append(
                        AcaoAssistenteIA(
                            tipo="memorizar",
                            titulo=fato,
                            categoria=(acao.categoria or "Fato").strip() or "Fato",
                        )
                    )
            elif acao.tipo == "consultar_tool":
                if acao.tool_nome:
                    acoes_validas.append(
                        AcaoAssistenteIA(
                            tipo="consultar_tool",
                            tool_nome=acao.tool_nome,
                            tool_param=(acao.tool_param or "").strip() or None,
                        )
                    )

        mensagem_final = parsed.mensagem_assistente.strip()
        if not mensagem_final:
            for a in acoes_validas:
                if a.mensagem_assistente:
                    mensagem_final = a.mensagem_assistente.strip()
                    break
        if not mensagem_final:
            mensagem_final = "Pronto! Revise as ações sugeridas abaixo."

        if not acoes_validas:
            acoes_validas = [AcaoAssistenteIA(tipo="responder", mensagem_assistente=mensagem_final)]

        return ResultadoAssistenteIA(
            acoes=acoes_validas,
            mensagem_assistente=mensagem_final,
            origem="ia",
            motivo_fallback=None,
        )


class OrquestradorIA:
    """Orquestra provedor principal (Gemini ou futuro provedor local) com fallback offline."""

    def __init__(
        self,
        primary_provider: AssistenteProvider | None = None,
        fallback_provider: OfflineFallbackProvider | None = None,
    ) -> None:
        self.primary = primary_provider or GeminiProvider()
        self.fallback = fallback_provider or OfflineFallbackProvider()

    def executar(self, ctx: ContextoAssistente) -> ResultadoAssistenteIA:
        texto = ctx.texto_livre.strip()
        if not texto:
            raise IAParserError("Digite um comando ou suas tarefas no campo de texto antes de enviar.")

        if not self.primary.disponivel():
            motivo = (
                "Chave GEMINI_API_KEY não encontrada no ambiente nem no keyring (assistente_pessoal_gemini)."
                if isinstance(self.primary, GeminiProvider)
                else f"Provedor '{self.primary.nome}' indisponível no momento."
            )
            return self.fallback.processar(ctx, motivo=motivo)

        try:
            return self.primary.processar(ctx)
        except ProviderFallbackError as exc:
            return self.fallback.processar(ctx, motivo=str(exc))


# ----------------------------------------------------------------------
# ASSISTENTE CONTEXTUAL MULTI-AÇÃO (PRINCIPAL)
# ----------------------------------------------------------------------
def processar_comando_assistente(
    texto_livre: str,
    contexto_tarefas: str = "",
    perfil_usuario: str = "",
    memoria_curta: str = "",
    tarefas_existentes: list[dict[str, Any]] | None = None,
    perfil_dict: dict[str, Any] | None = None,
    hoje_iso: str | None = None,
    model: str = DEFAULT_GEMINI_MODEL,
    api_key: str | None = None,
    provider: AssistenteProvider | None = None,
) -> ResultadoAssistenteIA:
    """Executa o orquestrador de provedores (Gemini padrão -> offline_fallback)."""
    ctx = ContextoAssistente(
        texto_livre=texto_livre,
        contexto_tarefas=contexto_tarefas,
        perfil_usuario=perfil_usuario,
        memoria_curta=memoria_curta,
        tarefas_existentes=list(tarefas_existentes or []),
        perfil_dict=perfil_dict,
        hoje_iso=hoje_iso,
    )
    primary = provider or GeminiProvider(model=model, api_key=api_key)
    orquestrador = OrquestradorIA(primary_provider=primary)
    return orquestrador.executar(ctx)


# ----------------------------------------------------------------------
# COMPATIBILIDADE: GERADOR DIRETO DE TAREFAS
# ----------------------------------------------------------------------
def gerar_tarefas_com_ia(
    texto_livre: str,
    model: str = DEFAULT_GEMINI_MODEL,
    api_key: str | None = None,
) -> ResultadoGeracaoIA:
    """Gera lista de tarefas com Gemini (ambiente -> keyring) ou executa fallback offline."""
    texto = texto_livre.strip()
    if not texto:
        raise IAParserError("Digite uma descrição das tarefas no campo de texto antes de gerar.")

    chave = (api_key or "").strip() if api_key is not None else (obter_api_key() or "")

    if not chave:
        return ResultadoGeracaoIA(
            tarefas=fallback_offline_tarefas(texto),
            origem="offline_fallback",
            motivo_fallback="Chave GEMINI_API_KEY não encontrada no ambiente nem no keyring (assistente_pessoal_gemini).",
        )

    try:
        client = genai.Client(api_key=chave)
        response = client.models.generate_content(
            model=model,
            contents=f"{SYSTEM_PROMPT}\n\nTexto do usuário:\n{texto}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ListaTarefasIA,
                temperature=0.2,
            ),
        )
    except Exception as exc:
        deve_fazer_fallback, motivo = _eh_erro_rede_timeout_ou_cota(exc)
        if deve_fazer_fallback:
            return ResultadoGeracaoIA(
                tarefas=fallback_offline_tarefas(texto),
                origem="offline_fallback",
                motivo_fallback=motivo,
            )
        raise _traduzir_erro_fatal_api(exc) from exc

    parsed: ListaTarefasIA | None = None
    raw_parsed = getattr(response, "parsed", None)
    if isinstance(raw_parsed, ListaTarefasIA):
        parsed = raw_parsed
    else:
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            return ResultadoGeracaoIA(
                tarefas=fallback_offline_tarefas(texto),
                origem="offline_fallback",
                motivo_fallback="A IA retornou resposta vazia; aplicado processamento offline.",
            )
        try:
            parsed = ListaTarefasIA.model_validate_json(raw_text)
        except Exception:
            return ResultadoGeracaoIA(
                tarefas=fallback_offline_tarefas(texto),
                origem="offline_fallback",
                motivo_fallback="Resposta da IA fora do esquema esperado; aplicado processamento offline.",
            )

    tarefas_validas: list[TarefaGeradaIA] = []
    for item in parsed.tarefas:
        titulo = item.titulo.strip()
        categoria = item.categoria.strip() or "Geral"
        if not titulo:
            continue
        tarefas_validas.append(
            TarefaGeradaIA(
                titulo=titulo,
                prioridade=item.prioridade,
                turno=item.turno,
                categoria=categoria,
            )
        )

    if not tarefas_validas:
        raise IAParserError(
            "Nenhuma tarefa clara foi identificada nesse texto. "
            "Tente descrever suas atividades com um pouco mais de detalhe."
        )

    return ResultadoGeracaoIA(
        tarefas=tarefas_validas,
        origem="ia",
        motivo_fallback=None,
    )
