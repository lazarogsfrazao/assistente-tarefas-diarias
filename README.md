# Minhas Tarefas Diárias (Python + Tkinter + Gemini IA)

Aplicação desktop para organizar sua rotina diária com persistência local em JSON, modo descanso dos olhos, check-in diário automático e geração de tarefas a partir de texto livre com IA (Google Gemini).

## Principais recursos
- **Layout HUD em 3 colunas (`crimson_dark`):**
  - **Sidebar esquerda (~210px):** navegação entre **Tarefas**, **Tasks Diárias**, **Missões** e **Briefing**, card de **Progresso do Dia** e controles de preferências (**Tema Crimson HUD / Descanso dos Olhos**, **Navegador: ON/OFF**, **Perfil IA**, **Memória Curta**, **Chave IA**).
  - **Área central expansível:** cabeçalho compacto de 1 linha, **3 cartões de resumo** no topo (Tarefas de hoje, Tasks Diárias, Missões) e `Treeview` da aba ativa com criação via **`+ Nova tarefa`**.
  - **Painel lateral do assistente à direita (~308px):** status atual (`_assistant_panel`), **histórico rolável da conversa** e campo de comando com **`Ctrl+Enter`** (sem travar a UI).
- **Assistente IA com contrato de provedor, memória curta, múltiplas ações e Tools (`ia_parser.py` + `tools.py`):**
  - Arquitetura plugável via `AssistenteProvider` / `OrquestradorIA` (`GeminiProvider` padrão + `OfflineFallbackProvider`, pronta para futuro provedor local).
  - Lê tarefas de hoje/pendentes (`dados.py`), preferências (`perfil_usuario.json`) e **memória curta com deduplicação (`memory_store.json`)** antes de chamar o Gemini.
  - Executa ações estruturadas: **`criar`**, **`concluir`**, **`reagendar`**, **`memorizar`**, **`responder`** e **`consultar_tool`** (`hora`, `cotacao` USD/EUR/BTC, **clima via Open-Meteo sem chave** com padrão **Campo Grande**, `busca_google` e `busca_youtube` respeitando a permissão **`Navegador: ON/OFF`** no `SettingsManager`), rodando tudo fora da thread principal (`threading`, timeout de 5s).
  - **Aviso não bloqueante sem chave:** se não houver `GEMINI_API_KEY`, exibe aviso discreto com atalho para o `APIKeyDialog`, mantendo o uso offline 100% liberado.
  - **Controles opcionais de voz (`voice_io.py`, desligados por padrão):** botão pontual `Falar (1x)` (sem loop infinito) e leitura em voz alta `Ler voz: ON/OFF` via SAPI nativo do Windows (sem criar arquivos `.mp3`).

## Estrutura do projeto
```text
tarefas-diarias/
├── app.py               # Interface gráfica Tkinter com sidebar, abas, Briefing, memória e voz opcional
├── dados.py             # Managers (Task, DailyTask, Mission, Settings, Profile, Memory) e JSON
├── ia_parser.py         # Contrato de provedor (GeminiProvider + OfflineFallbackProvider) e parser
├── tools.py             # Tools seguras (timeout 5s): hora, cotação, Open-Meteo (sem chave), buscas
├── voice_io.py          # Leitura em voz alta SAPI nativa (zero .mp3) e captura pontual de voz
├── memory_store.json    # Memória curta de fatos/lembretes com deduplicação
├── perfil_usuario.json  # Memória de rotina, horários de foco e turnos preferidos
├── main.py              # Atalho de compatibilidade que chama app.py
├── requirements.txt     # Dependências (google-genai, pydantic, keyring)
├── test_tarefas.py      # Testes automatizados com unittest
├── tarefas.json         # Tarefas persistidas localmente
├── tasks_diarias.json   # Tasks diárias e histórico
├── missoes.json         # Missões e entradas diárias de validação
└── config.json          # Preferências da interface (Descanso dos Olhos e permissão de navegador)
```

## Configurar a chave da IA (`GEMINI_API_KEY`)
O `ia_parser.py` procura a chave nesta ordem:
1. Variável de ambiente `GEMINI_API_KEY`:
   ```powershell
   $env:GEMINI_API_KEY = "sua_chave_aqui"
   python app.py
   ```
2. Cofre seguro do sistema via **`keyring`** (serviço `assistente_pessoal_gemini`):
   ```powershell
   python -c "from ia_parser import salvar_api_key_keyring; salvar_api_key_keyring('sua_chave_aqui')"
   ```
3. **Fallback offline automático:** se não houver chave configurada ou se o Gemini falhar por rede, timeout ou cota, `fallback_offline_tarefas` gera as tarefas localmente e a prévia informa claramente `origem: offline_fallback` (ou `origem: ia` quando geradas online).

## Como executar
- Pelo **atalho na Área de Trabalho**: `Minhas Tarefas Diárias`
- Ou via terminal:
  ```powershell
  cd C:\Users\lazar\.gemini\antigravity\scratch\tarefas-diarias
  python app.py
  ```

## Como rodar os testes automatizados
```powershell
python -m unittest discover -v
```
