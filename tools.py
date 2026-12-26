from __future__ import annotations

from datetime import datetime
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, quote_plus
from urllib.request import Request, urlopen
import webbrowser

TIMEOUT_SEGUNDOS = 5
DEFAULT_WEATHER_CITY = "Campo Grande"
DEFAULT_CITY_COORDS: tuple[float, float, str] = (-20.4697, -54.6201, "Campo Grande (MS)")

WEEKDAYS_PT = (
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
)

CURRENCY_ALIASES: dict[str, str] = {
    "dolar": "USD",
    "dólar": "USD",
    "usd": "USD",
    "us$": "USD",
    "euro": "EUR",
    "eur": "EUR",
    "€": "EUR",
    "bitcoin": "BTC",
    "btc": "BTC",
    "libra": "GBP",
    "gbp": "GBP",
}

CURRENCY_LABELS: dict[str, str] = {
    "USD": "Dólar (USD/BRL)",
    "EUR": "Euro (EUR/BRL)",
    "BTC": "Bitcoin (BTC/BRL)",
    "GBP": "Libra (GBP/BRL)",
}

# Códigos WMO do Open-Meteo traduzidos para pt-BR
WMO_DESCRIPTIONS_PT: dict[int, str] = {
    0: "céu limpo",
    1: "predominantemente limpo",
    2: "parcialmente nublado",
    3: "nublado",
    45: "nevoeiro",
    48: "nevoeiro com geada",
    51: "garoa leve",
    53: "garoa moderada",
    55: "garoa intensa",
    61: "chuva fraca",
    63: "chuva moderada",
    65: "chuva forte",
    71: "neve fraca",
    73: "neve moderada",
    75: "neve forte",
    80: "pancadas de chuva leves",
    81: "pancadas de chuva moderadas",
    82: "pancadas de chuva fortes",
    95: "tempestade",
    96: "tempestade com granizo leve",
    99: "tempestade com granizo forte",
}


def _http_get_json(url: str, timeout: int = TIMEOUT_SEGUNDOS) -> dict:
    req = Request(url, headers={"User-Agent": "AssistentePessoal/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


def _format_brl(value: float) -> str:
    formatted = f"{value:,.2f}"
    return "R$ " + formatted.replace(",", "X").replace(".", ",").replace("X", ".")


def consultar_hora() -> str:
    """Retorna a hora e data locais atuais formatadas em português."""
    agora = datetime.now()
    dia_semana = WEEKDAYS_PT[agora.weekday()]
    return f"Agora são {agora.strftime('%H:%M')} ({dia_semana}, {agora.strftime('%d/%m/%Y')})."


def _normalizar_moeda(moeda: str) -> str:
    cleaned = str(moeda or "USD").strip().lower()
    if cleaned in CURRENCY_ALIASES:
        return CURRENCY_ALIASES[cleaned]
    for alias, code in CURRENCY_ALIASES.items():
        if alias in cleaned:
            return code
    letters = "".join(ch for ch in cleaned.upper() if ch.isalpha())
    return letters[:3] if len(letters) >= 3 else "USD"


def consultar_cotacao(moeda: str = "USD") -> str:
    """Consulta a cotação atual da moeda frente ao Real (BRL) com timeout de 5s."""
    code = _normalizar_moeda(moeda)
    pair_key = f"{code}BRL"
    url = f"https://economia.awesomeapi.com.br/json/last/{quote(code)}-BRL"

    try:
        data = _http_get_json(url, timeout=TIMEOUT_SEGUNDOS)
    except HTTPError as exc:
        if exc.code == 404:
            return f"Moeda '{code}' não encontrada para cotação."
        return f"Não foi possível consultar a cotação de {code} (HTTP {exc.code})."
    except (URLError, TimeoutError, OSError):
        return f"Não foi possível consultar a cotação de {code} agora (sem internet ou timeout de 5s)."
    except (ValueError, json.JSONDecodeError):
        return f"Resposta inválida ao consultar a cotação de {code}."

    quote_info = data.get(pair_key)
    if not isinstance(quote_info, dict) or "bid" not in quote_info:
        return f"Cotação indisponível para {code}/BRL no momento."

    try:
        bid = float(quote_info["bid"])
        pct = float(quote_info.get("pctChange", 0.0))
    except (TypeError, ValueError):
        return f"Não foi possível ler os valores da cotação de {code}."

    label = CURRENCY_LABELS.get(code, f"{code}/BRL")
    sinal = "+" if pct > 0 else ""
    pct_br = f"{sinal}{pct:.2f}%".replace(".", ",")
    return f"{label}: {_format_brl(bid)} (variação: {pct_br})."


def _resolver_coordenadas_cidade(cidade: str) -> tuple[float, float, str] | None:
    city_clean = str(cidade or "").strip() or DEFAULT_WEATHER_CITY
    if city_clean.lower() in ("campo grande", "campo grande ms", "campo grande - ms", "campo grande, ms"):
        return DEFAULT_CITY_COORDS

    geo_url = (
        "https://geocoding-api.open-meteo.com/v1/search"
        f"?name={quote(city_clean)}&count=1&language=pt&format=json"
    )
    geo_data = _http_get_json(geo_url, timeout=TIMEOUT_SEGUNDOS)
    results = geo_data.get("results")
    if not isinstance(results, list) or not results:
        return None

    first = results[0]
    lat = float(first["latitude"])
    lon = float(first["longitude"])
    name = str(first.get("name") or city_clean)
    admin1 = str(first.get("admin1") or "").strip()
    label = f"{name} ({admin1})" if admin1 else name
    return lat, lon, label


def consultar_clima(cidade: str = DEFAULT_WEATHER_CITY) -> str:
    """Consulta o clima atual via Open-Meteo (sem chave de API, padrão Campo Grande, timeout 5s)."""
    city_clean = str(cidade or "").strip() or DEFAULT_WEATHER_CITY

    try:
        coords = _resolver_coordenadas_cidade(city_clean)
        if coords is None:
            return f"Cidade '{city_clean}' não encontrada no Open-Meteo."
        lat, lon, label = coords

        weather_url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m"
            "&timezone=auto"
        )
        data = _http_get_json(weather_url, timeout=TIMEOUT_SEGUNDOS)
    except HTTPError as exc:
        return f"Erro ao consultar clima em {city_clean} (HTTP {exc.code})."
    except (URLError, TimeoutError, OSError):
        return f"Não foi possível consultar o clima em {city_clean} agora (sem internet ou timeout de 5s)."
    except (ValueError, KeyError, json.JSONDecodeError):
        return f"Resposta inválida ao consultar o clima em {city_clean}."

    current = data.get("current")
    if not isinstance(current, dict) or "temperature_2m" not in current:
        return f"Dados de clima indisponíveis para {label} no momento."

    try:
        temp = float(current["temperature_2m"])
        feels = float(current.get("apparent_temperature", temp))
        humidity = int(round(float(current.get("relative_humidity_2m", 0))))
        wind = float(current.get("wind_speed_10m", 0.0))
        code = int(current.get("weather_code", -1))
    except (TypeError, ValueError):
        return f"Não foi possível interpretar os dados de clima para {label}."

    desc = WMO_DESCRIPTIONS_PT.get(code, "")
    temp_str = f"{temp:.1f}°C".replace(".", ",")
    feels_str = f"{feels:.1f}°C".replace(".", ",")
    wind_str = f"{wind:.0f} km/h"
    desc_part = f", {desc}" if desc else ""
    return f"Clima em {label}: {temp_str} (sensação {feels_str}){desc_part}, umidade {humidity}%, vento {wind_str}."


def abrir_busca(termo: str, plataforma: str = "google", allow_browser: bool = True) -> str:
    """Abre uma busca segura no navegador padrão respeitando a permissão de browser."""
    query = str(termo or "").strip()
    if not query:
        return "Informe um termo para realizar a busca."

    plat = str(plataforma or "google").strip().lower()
    encoded = quote_plus(query)

    if plat in ("youtube", "yt", "busca_youtube"):
        url = f"https://www.youtube.com/results?search_query={encoded}"
        plat_label = "YouTube"
    else:
        url = f"https://www.google.com/search?q={encoded}"
        plat_label = "Google"

    if not allow_browser:
        return (
            f"Abertura do navegador desativada nas preferências (Navegador: OFF). "
            f"Busca no {plat_label} pronta: {url}"
        )

    try:
        opened = webbrowser.open(url, new=2)
    except Exception as exc:
        return f"Não foi possível abrir o navegador para buscar '{query}': {exc}"

    if not opened:
        return f"Link de busca gerado ({plat_label}): {url}"
    return f"Busca aberta no {plat_label} para: '{query}'."


def executar_tool(
    tool_nome: str,
    tool_param: str | None = None,
    allow_browser: bool = True,
) -> str:
    """Despacha a execução segura de uma tool pelo nome."""
    nome = str(tool_nome or "").strip().lower()
    param = (tool_param or "").strip()

    if nome in ("hora", "consultar_hora"):
        return consultar_hora()
    if nome in ("cotacao", "cotação", "consultar_cotacao"):
        return consultar_cotacao(param or "USD")
    if nome in ("clima", "consultar_clima"):
        return consultar_clima(param or DEFAULT_WEATHER_CITY)
    if nome == "busca_google":
        return abrir_busca(param, plataforma="google", allow_browser=allow_browser)
    if nome == "busca_youtube":
        return abrir_busca(param, plataforma="youtube", allow_browser=allow_browser)
    if nome == "abrir_busca":
        if ":" in param:
            plat, termo = param.split(":", 1)
            return abrir_busca(termo.strip(), plataforma=plat.strip(), allow_browser=allow_browser)
        return abrir_busca(param, plataforma="google", allow_browser=allow_browser)

    return f"Ferramenta desconhecida: '{tool_nome}'."
