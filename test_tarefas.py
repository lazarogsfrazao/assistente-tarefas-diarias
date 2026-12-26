from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from dados import (
    DailyTask,
    DailyTaskManager,
    MemoryManager,
    Mission,
    MissionManager,
    ProfileManager,
    SettingsManager,
    Task,
    TaskManager,
    build_daily_summary,
    resumir_contexto_para_ia,
)
from ia_parser import (
    KEYRING_SERVICE_NAME,
    AcaoAssistenteIA,
    AssistenteProvider,
    ContextoAssistente,
    GeminiProvider,
    IAParserError,
    ListaTarefasIA,
    OfflineFallbackProvider,
    OrquestradorIA,
    ProviderFallbackError,
    RespostaAssistenteIA,
    ResultadoAssistenteIA,
    ResultadoGeracaoIA,
    TarefaGeradaIA,
    fallback_offline_acoes,
    fallback_offline_assistente,
    fallback_offline_tarefas,
    gerar_tarefas_com_ia,
    obter_api_key,
    origem_api_key,
    processar_comando_assistente,
    remover_api_key_keyring,
)
from tools import (
    DEFAULT_WEATHER_CITY,
    TIMEOUT_SEGUNDOS,
    abrir_busca,
    consultar_clima,
    consultar_cotacao,
    consultar_hora,
    executar_tool,
)
from voice_io import VoiceController, VoiceIOError, ouvir_uma_vez


class TestTaskManager(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.storage_path = Path(self._tmp_dir.name) / "tarefas.json"
        self.manager = TaskManager(self.storage_path)

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_add_shift_and_persist_tasks(self) -> None:
        created = self.manager.add_task(
            "  Pagar conta de luz  ",
            priority="Alta",
            shift="Tarde",
            category="Finanças",
            task_date="2026-12-25",
        )
        self.assertEqual(created.title, "Pagar conta de luz")
        self.assertEqual(created.priority, "Alta")
        self.assertEqual(created.shift, "Tarde")
        self.assertEqual(created.category, "Finanças")
        self.assertFalse(created.completed)

        reloaded = TaskManager(self.storage_path)
        tasks = reloaded.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].id, created.id)
        self.assertEqual(tasks[0].shift, "Tarde")
        self.assertEqual(tasks[0].category, "Finanças")
        self.assertEqual(tasks[0].task_date, "2026-12-25")

    def test_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            self.manager.add_task("   ")
        with self.assertRaises(ValueError):
            self.manager.add_task("Estudar", priority="Urgente")
        with self.assertRaises(ValueError):
            self.manager.add_task("Estudar", shift="Madrugada")
        with self.assertRaises(ValueError):
            Task(title="")

    def test_ordering_priority_and_shift(self) -> None:
        self.manager.add_task("Arrumar mesa", priority="Baixa", shift="Manhã")
        high_night = self.manager.add_task("Relatório final", priority="Alta", shift="Noite")
        self.manager.add_task("Reunião", priority="Alta", shift="Manhã")
        self.manager.add_task("Responder e-mails", priority="Média", shift="Tarde")

        ordered_titles = [t.title for t in self.manager.list_tasks()]
        self.assertEqual(
            ordered_titles,
            ["Reunião", "Relatório final", "Responder e-mails", "Arrumar mesa"],
        )

        self.manager.toggle_task(high_night.id, day="2026-12-25")
        self.assertEqual(self.manager.list_tasks()[-1].id, high_night.id)

    def test_filters_shift_priority_and_search(self) -> None:
        t1 = self.manager.add_task("Comprar café", priority="Baixa", shift="Manhã")
        t2 = self.manager.add_task("Reunião com equipe", priority="Alta", shift="Tarde")
        self.manager.add_task("Comprar frutas", priority="Média", shift="Noite")
        self.manager.toggle_task(t1.id)

        self.assertEqual(len(self.manager.list_tasks(status="pendentes")), 2)
        self.assertEqual(len(self.manager.list_tasks(status="concluidas")), 1)
        self.assertEqual([t.id for t in self.manager.list_tasks(priority="Alta")], [t2.id])
        self.assertEqual([t.id for t in self.manager.list_tasks(shift="Tarde")], [t2.id])
        self.assertEqual(len(self.manager.list_tasks(search="COMPRAR")), 2)

    def test_daily_checkin_pull_and_archive(self) -> None:
        old_pending_1 = self.manager.add_task("Tarefa de ontem", priority="Alta", shift="Manhã", task_date="2026-12-24")
        old_pending_2 = self.manager.add_task("Tarefa atrasada", priority="Média", shift="Noite", task_date="2026-12-22")
        old_done = self.manager.add_task("Já concluída ontem", priority="Baixa", shift="Tarde", task_date="2026-12-24")
        self.manager.toggle_task(old_done.id, day="2026-12-24")
        self.manager.add_task("Tarefa de hoje", priority="Média", shift="Manhã", task_date="2026-12-25")

        overdue = self.manager.overdue_pending_tasks(day="2026-12-25")
        self.assertEqual({t.id for t in overdue}, {old_pending_1.id, old_pending_2.id})

        # Testar puxar para hoje
        moved = self.manager.pull_overdue_to_today(day="2026-12-25")
        self.assertEqual(moved, 2)
        self.assertEqual(self.manager.overdue_pending_tasks(day="2026-12-25"), [])
        reloaded = TaskManager(self.storage_path)
        pulled = reloaded.get_task(old_pending_1.id)
        assert pulled is not None
        self.assertEqual(pulled.task_date, "2026-12-25")

        # Testar arquivar tarefas atrasadas no dia seguinte
        archived_count = reloaded.archive_overdue_tasks(day="2026-12-26")
        self.assertEqual(archived_count, 3)
        self.assertEqual(len(reloaded.list_tasks(status="arquivadas")), 3)
        self.assertEqual(len(reloaded.list_tasks(status="pendentes")), 0)

        # Restaurar uma arquivada
        restored = reloaded.unarchive_task(old_pending_1.id, day="2026-12-26")
        self.assertFalse(restored.archived)
        self.assertEqual(restored.task_date, "2026-12-26")

    def test_legacy_json_compatibility(self) -> None:
        legacy_payload = [
            {
                "id": "abc12345",
                "title": "Tarefa antiga",
                "priority": "Alta",
                "completed": False,
                "created_at": "2026-12-20 09:30",
            }
        ]
        self.storage_path.write_text(json.dumps(legacy_payload), encoding="utf-8")
        loaded = TaskManager(self.storage_path)
        task = loaded.get_task("abc12345")
        assert task is not None
        self.assertEqual(task.shift, "Manhã")
        self.assertEqual(task.task_date, "2026-12-20")
        self.assertTrue(task.is_overdue_pending("2026-12-25"))

    def test_update_delete_and_corrupted_recovery(self) -> None:
        t1 = self.manager.add_task("Ler livro", priority="Baixa", shift="Noite")
        self.manager.update_task(t1.id, title="Ler 20 páginas", priority="Alta", shift="Manhã")
        updated = self.manager.get_task(t1.id)
        assert updated is not None
        self.assertEqual(updated.title, "Ler 20 páginas")
        self.assertEqual(updated.priority, "Alta")
        self.assertEqual(updated.shift, "Manhã")

        self.assertTrue(self.manager.delete_task(t1.id))
        self.assertFalse(self.manager.delete_task("inexistente"))

        self.storage_path.write_text("{json invalido", encoding="utf-8")
        recovered = TaskManager(self.storage_path)
        self.assertEqual(recovered.list_tasks(), [])
        self.assertTrue(self.storage_path.with_suffix(".json.bak").exists())


class TestDailyTasksMissionsAndSummary(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        root = Path(self._tmp_dir.name)
        self.task_manager = TaskManager(root / "tarefas.json")
        self.daily_manager = DailyTaskManager(root / "tasks_diarias.json")
        self.mission_manager = MissionManager(root / "missoes.json")
        self.settings = SettingsManager(root / "config.json")

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_daily_task_streak_and_shift(self) -> None:
        task = self.daily_manager.add_daily_task("Beber 2L de água", priority="Alta", shift="Tarde")
        self.assertEqual(task.shift, "Tarde")

        self.daily_manager.toggle_today(task.id, day="2026-12-24")
        self.daily_manager.toggle_today(task.id, day="2026-12-25")

        reloaded = DailyTaskManager(self.daily_manager.storage_path).get_daily_task(task.id)
        assert reloaded is not None
        self.assertEqual(reloaded.current_streak("2026-12-25"), 2)
        self.assertFalse(reloaded.is_completed_on("2026-12-26"))
        self.assertEqual(DailyTask(title="Alongar").shift, "Manhã")

    def test_mission_validation_and_daily_summary(self) -> None:
        today = "2026-12-25"
        t1 = self.task_manager.add_task("Enviar relatório", priority="Alta", shift="Manhã", task_date=today)
        self.task_manager.add_task("Organizar mesa", priority="Baixa", shift="Noite", task_date=today)
        self.task_manager.toggle_task(t1.id, day=today)

        d1 = self.daily_manager.add_daily_task("Meditar", priority="Média", shift="Manhã")
        self.daily_manager.toggle_today(d1.id, day=today)

        m1 = self.mission_manager.add_mission("Estudar Python", period="Semanal", priority="Alta")
        with self.assertRaises(ValueError):
            self.mission_manager.validate_today(m1.id, "   ", day=today)
        self.mission_manager.validate_today(m1.id, "Criei dados.py e app.py", day=today)

        summary = build_daily_summary(
            self.task_manager,
            self.daily_manager,
            self.mission_manager,
            day=today,
        )
        # 2 tarefas de hoje (1 concluída) + 1 task diária (1 concluída) + 1 missão (1 validada) = 3 de 4
        self.assertEqual(summary["concluidas_hoje"], 3)
        self.assertEqual(summary["total_hoje"], 4)

        with self.assertRaises(ValueError):
            Mission(title="Inválida", period="Anual")

    def test_settings_eye_comfort_persistence(self) -> None:
        self.assertFalse(self.settings.eye_comfort_mode)
        self.assertTrue(self.settings.allow_browser_open)
        self.settings.eye_comfort_mode = True
        self.settings.allow_browser_open = False
        reloaded = SettingsManager(self.settings.storage_path)
        self.assertTrue(reloaded.eye_comfort_mode)
        self.assertFalse(reloaded.allow_browser_open)


class TestIAParser(unittest.TestCase):
    def test_key_lookup_env_first_then_keyring(self) -> None:
        with patch.dict(os.environ, {"GEMINI_API_KEY": "env-key-1"}, clear=True):
            with patch("ia_parser.keyring.get_password", return_value="keyring-key-2") as mock_kr:
                self.assertEqual(obter_api_key(), "env-key-1")
                self.assertEqual(origem_api_key(), "ambiente")
                mock_kr.assert_not_called()

        with patch.dict(os.environ, {}, clear=True):
            with patch("ia_parser.keyring.get_password", return_value="keyring-key-2") as mock_kr:
                self.assertEqual(obter_api_key(), "keyring-key-2")
                self.assertEqual(origem_api_key(), "keyring")
                self.assertEqual(mock_kr.call_args.args[0], KEYRING_SERVICE_NAME)

        with patch.dict(os.environ, {}, clear=True):
            with patch("ia_parser.keyring.get_password", return_value=None):
                self.assertEqual(origem_api_key(), "nenhuma")

        with patch("ia_parser.keyring.get_password", side_effect=["secret", None, None, None]):
            with patch("ia_parser.keyring.delete_password") as mock_del:
                self.assertTrue(remover_api_key_keyring())
                mock_del.assert_called_once()

    def test_missing_key_executes_offline_fallback(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with patch("ia_parser.keyring.get_password", return_value=None):
                resultado = gerar_tarefas_com_ia("De manhã pagar boleto urgente; à noite estudar Python")

        self.assertIsInstance(resultado, ResultadoGeracaoIA)
        self.assertEqual(resultado.origem, "offline_fallback")
        self.assertIsNotNone(resultado.motivo_fallback)
        self.assertEqual(len(resultado.tarefas), 2)
        self.assertEqual(resultado.tarefas[0].prioridade, "Alta")
        self.assertEqual(resultado.tarefas[0].turno, "Manhã")
        self.assertEqual(resultado.tarefas[0].categoria, "Finanças")
        self.assertEqual(resultado.tarefas[1].turno, "Noite")
        self.assertEqual(resultado.tarefas[1].categoria, "Estudos")

    def test_empty_text_raises_friendly_error(self) -> None:
        with self.assertRaises(IAParserError):
            gerar_tarefas_com_ia("   ", api_key="fake-key")
        with self.assertRaises(IAParserError):
            fallback_offline_tarefas("   ")

    def test_network_timeout_and_quota_trigger_offline_fallback(self) -> None:
        erros = (
            ConnectionError("Failed to resolve host"),
            TimeoutError("Request timed out"),
            RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded"),
        )
        for erro in erros:
            fake_client = MagicMock()
            fake_client.models.generate_content.side_effect = erro
            with patch("ia_parser.genai.Client", return_value=fake_client):
                resultado = gerar_tarefas_com_ia("À tarde enviar relatório importante", api_key="fake-key")
            self.assertEqual(resultado.origem, "offline_fallback")
            self.assertTrue(len(resultado.tarefas) >= 1)
            self.assertEqual(resultado.tarefas[0].turno, "Tarde")
            self.assertEqual(resultado.tarefas[0].prioridade, "Alta")
            self.assertEqual(resultado.tarefas[0].categoria, "Trabalho")

    def test_structured_response_schema_returns_ia_origin(self) -> None:
        expected = ListaTarefasIA(
            tarefas=[
                TarefaGeradaIA(
                    titulo="Pagar boleto de internet",
                    prioridade="Alta",
                    turno="Manhã",
                    categoria="Finanças",
                ),
                TarefaGeradaIA(
                    titulo="Estudar Pydantic e Gemini",
                    prioridade="Média",
                    turno="Noite",
                    categoria="Estudos",
                ),
            ]
        )
        fake_response = MagicMock()
        fake_response.parsed = expected
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value = fake_response

        with patch("ia_parser.genai.Client", return_value=fake_client):
            resultado = gerar_tarefas_com_ia(
                "de manhã pagar boleto urgente e à noite estudar pydantic",
                api_key="fake-key",
            )

        self.assertEqual(resultado.origem, "ia")
        self.assertIsNone(resultado.motivo_fallback)
        self.assertEqual(len(resultado.tarefas), 2)
        self.assertEqual(resultado.tarefas[0].titulo, "Pagar boleto de internet")
        self.assertEqual(resultado.tarefas[0].categoria, "Finanças")

        call_kwargs = fake_client.models.generate_content.call_args.kwargs
        self.assertIs(call_kwargs["config"].response_schema, ListaTarefasIA)

    def test_profile_and_context_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pm = ProfileManager(root / "perfil_usuario.json")
            self.assertTrue((root / "perfil_usuario.json").exists())
            pm.update_profile(
                rotina="Trabalho das 9h às 18h",
                horarios_foco="Manhã cedo",
                turnos_preferidos={"Estudos": "Noite"},
                observacoes="Sem reuniões à noite",
            )
            reloaded_pm = ProfileManager(root / "perfil_usuario.json")
            prompt_perfil = reloaded_pm.resumo_para_prompt()
            self.assertIn("Trabalho das 9h às 18h", prompt_perfil)
            self.assertIn("Estudos: Noite", prompt_perfil)

            tm = TaskManager(root / "tarefas.json")
            t1 = tm.add_task("Pagar boleto", priority="Alta", shift="Manhã", category="Finanças", task_date="2026-12-25")
            ctx = resumir_contexto_para_ia(tm, day="2026-12-25")
            self.assertIn(f"[id={t1.id}]", ctx)
            self.assertIn("Pagar boleto", ctx)

    def test_contextual_assistant_multi_actions_online(self) -> None:
        expected = RespostaAssistenteIA(
            mensagem_assistente="Concluí 1 tarefa e movi 1 para a noite.",
            acoes=[
                AcaoAssistenteIA(tipo="concluir", task_id="abc12345", titulo="Pagar boleto"),
                AcaoAssistenteIA(tipo="reagendar", task_id="def67890", titulo="Estudar Python", turno="Noite"),
                AcaoAssistenteIA(tipo="criar", titulo="Comprar café", prioridade="Baixa", turno="Manhã", categoria="Casa"),
            ],
        )
        fake_response = MagicMock()
        fake_response.parsed = expected
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value = fake_response

        with patch("ia_parser.genai.Client", return_value=fake_client):
            res = processar_comando_assistente(
                texto_livre="Concluí o boleto, joga estudar python pra noite e adiciona comprar café",
                contexto_tarefas="- [id=abc12345] (PENDENTE) Pagar boleto\n- [id=def67890] (PENDENTE) Estudar Python",
                perfil_usuario="- Turnos preferidos: Estudos: Noite",
                api_key="fake-key",
            )

        self.assertIsInstance(res, ResultadoAssistenteIA)
        self.assertEqual(res.origem, "ia")
        self.assertEqual(len(res.acoes), 3)
        self.assertEqual(res.acoes[0].tipo, "concluir")
        self.assertEqual(res.acoes[1].tipo, "reagendar")
        self.assertEqual(res.acoes[1].turno, "Noite")
        self.assertEqual(res.acoes[2].tipo, "criar")

        call_kwargs = fake_client.models.generate_content.call_args.kwargs
        self.assertIs(call_kwargs["config"].response_schema, RespostaAssistenteIA)
        self.assertIn("PERFIL E PREFERÊNCIAS", call_kwargs["contents"])
        self.assertIn("CONTEXTO ATUAL DAS TAREFAS", call_kwargs["contents"])

    def test_contextual_assistant_offline_fallback_actions_and_summary(self) -> None:
        snapshot = [
            {
                "id": "t1",
                "title": "Pagar boleto de luz",
                "priority": "Alta",
                "shift": "Manhã",
                "category": "Finanças",
                "completed": False,
                "archived": False,
                "task_date": "2026-12-25",
            },
            {
                "id": "t2",
                "title": "Estudar Python",
                "priority": "Média",
                "shift": "Tarde",
                "category": "Estudos",
                "completed": False,
                "archived": False,
                "task_date": "2026-12-25",
            },
        ]
        # 1. Resumo offline
        resumo_resp = fallback_offline_acoes("Me dê um resumo do dia", tarefas_existentes=snapshot, hoje_iso="2026-12-25")
        self.assertEqual(resumo_resp.acoes[0].tipo, "responder")
        self.assertIn("2 pendente", resumo_resp.mensagem_assistente)

        # 2. Múltiplas ações offline quando falta chave
        with patch.dict(os.environ, {}, clear=True):
            with patch("ia_parser.keyring.get_password", return_value=None):
                res = processar_comando_assistente(
                    "Concluir pagar boleto; mover estudar python para a noite; comprar frutas",
                    tarefas_existentes=snapshot,
                    hoje_iso="2026-12-25",
                )
        self.assertEqual(res.origem, "offline_fallback")
        tipos = [a.tipo for a in res.acoes]
        self.assertEqual(tipos, ["concluir", "reagendar", "criar"])
        self.assertEqual(res.acoes[0].task_id, "t1")
        self.assertEqual(res.acoes[1].task_id, "t2")
        self.assertEqual(res.acoes[1].turno, "Noite")

    def test_task_manager_complete_and_reschedule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tm = TaskManager(Path(tmp) / "tarefas.json")
            t1 = tm.add_task("Revisar proposta", priority="Média", shift="Manhã", task_date="2026-12-25")
            tm.reschedule_task(t1.id, shift="Noite", task_date="2026-12-26", priority="Alta")
            updated = tm.get_task(t1.id)
            assert updated is not None
            self.assertEqual(updated.shift, "Noite")
            self.assertEqual(updated.task_date, "2026-12-26")
            self.assertEqual(updated.priority, "Alta")

            tm.complete_task(t1.id, day="2026-12-26")
            done = tm.get_task(t1.id)
            assert done is not None
            self.assertTrue(done.completed)
            self.assertEqual(done.completed_date, "2026-12-26")


class TestToolsAndOfflineDetection(unittest.TestCase):
    def test_consultar_hora(self) -> None:
        resp = consultar_hora()
        self.assertIn("Agora são", resp)
        self.assertEqual(TIMEOUT_SEGUNDOS, 5)

    def test_consultar_cotacao_and_timeout_handling(self) -> None:
        fake_json = {"USDBRL": {"bid": "5.82", "pctChange": "0.45"}}
        with patch("tools._http_get_json", return_value=fake_json) as mock_get:
            resp = consultar_cotacao("dólar")
            self.assertIn("R$ 5,82", resp)
            self.assertEqual(mock_get.call_args.kwargs.get("timeout"), 5)

        with patch("tools._http_get_json", side_effect=TimeoutError("timed out")):
            err = consultar_cotacao("BTC")
            self.assertIn("timeout", err.lower())

    def test_consultar_clima_open_meteo_sem_chave_e_campo_grande(self) -> None:
        self.assertEqual(DEFAULT_WEATHER_CITY, "Campo Grande")
        fake_open_meteo = {
            "current": {
                "temperature_2m": 28.4,
                "apparent_temperature": 30.1,
                "relative_humidity_2m": 61,
                "wind_speed_10m": 12.0,
                "weather_code": 2,
            }
        }
        # Sem nenhuma chave no ambiente, funciona via Open-Meteo com padrão Campo Grande
        with patch.dict(os.environ, {}, clear=True):
            with patch("tools._http_get_json", return_value=fake_open_meteo) as mock_get:
                resp = consultar_clima("")
                self.assertIn("Campo Grande", resp)
                self.assertIn("28,4°C", resp)
                self.assertIn("parcialmente nublado", resp)
                self.assertEqual(mock_get.call_args.kwargs.get("timeout"), 5)

        # Outra cidade: geocoding + forecast
        fake_geo = {"results": [{"name": "Curitiba", "admin1": "Paraná", "latitude": -25.42, "longitude": -49.27}]}
        with patch("tools._http_get_json", side_effect=[fake_geo, fake_open_meteo]):
            resp2 = consultar_clima("Curitiba")
            self.assertIn("Curitiba", resp2)
            self.assertIn("28,4°C", resp2)

    def test_abrir_busca_google_youtube_and_browser_permission(self) -> None:
        with patch("tools.webbrowser.open", return_value=True) as mock_open:
            r1 = abrir_busca("python tkinter", "google", allow_browser=True)
            self.assertIn("Google", r1)
            self.assertIn("google.com/search?q=python+tkinter", mock_open.call_args.args[0])

            r2 = abrir_busca("treino corrida", "youtube", allow_browser=True)
            self.assertIn("YouTube", r2)
            self.assertIn("youtube.com/results?search_query=treino+corrida", mock_open.call_args.args[0])

            mock_open.reset_mock()
            r_blocked = executar_tool("busca_google", "teste bloqueado", allow_browser=False)
            mock_open.assert_not_called()
            self.assertIn("desativada", r_blocked.lower())
            self.assertIn("https://www.google.com/search?q=teste+bloqueado", r_blocked)

    def test_executar_tool_dispatcher(self) -> None:
        self.assertIn("Agora são", executar_tool("hora"))
        with patch("tools.webbrowser.open", return_value=True):
            self.assertIn("YouTube", executar_tool("busca_youtube", "lofi"))

    def test_fallback_offline_assistente_detects_tools_before_tasks(self) -> None:
        r_hora = fallback_offline_assistente("Que horas são?")
        self.assertEqual(len(r_hora.acoes), 1)
        self.assertEqual(r_hora.acoes[0].tipo, "consultar_tool")
        self.assertEqual(r_hora.acoes[0].tool_nome, "hora")

        r_cot = fallback_offline_assistente("Qual a cotação do dólar, euro e bitcoin?")
        self.assertEqual([a.tool_param for a in r_cot.acoes], ["USD", "EUR", "BTC"])
        self.assertTrue(all(a.tipo == "consultar_tool" and a.tool_nome == "cotacao" for a in r_cot.acoes))

        r_clima = fallback_offline_assistente("Como está o clima em São Paulo hoje?")
        self.assertEqual(r_clima.acoes[0].tipo, "consultar_tool")
        self.assertEqual(r_clima.acoes[0].tool_nome, "clima")
        self.assertEqual(r_clima.acoes[0].tool_param, "São Paulo")

        r_google = fallback_offline_assistente("Pesquisar receitas saudáveis no google")
        self.assertEqual(r_google.acoes[0].tool_nome, "busca_google")
        self.assertIn("receitas saudáveis", r_google.acoes[0].tool_param or "")

        r_yt = fallback_offline_assistente("Buscar aula de python no youtube")
        self.assertEqual(r_yt.acoes[0].tool_nome, "busca_youtube")
        self.assertIn("aula de python", r_yt.acoes[0].tool_param or "")

        r_clima_default = fallback_offline_assistente("Como está o clima agora?")
        self.assertEqual(r_clima_default.acoes[0].tool_nome, "clima")
        self.assertEqual(r_clima_default.acoes[0].tool_param, "Campo Grande")

        r_mem = fallback_offline_assistente("Lembre que minha consulta é sexta às 14h")
        self.assertEqual(r_mem.acoes[0].tipo, "memorizar")
        self.assertIn("consulta", (r_mem.acoes[0].titulo or "").lower())

    def test_memory_store_dedup_and_prompt_injection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mm = MemoryManager(Path(tmp) / "memory_store.json")
            item1 = mm.add_memory("Meu médico é o Dr. Carlos.", tag="Fato")
            # Deduplicação básica (ignora caixa, espaços extras e pontuação final)
            item1_dup = mm.add_memory("  meu   médico é o dr. carlos  ", tag="Lembrete")
            self.assertEqual(item1.id, item1_dup.id)
            mm.add_memory("Reunião fixa toda segunda às 9h", tag="Lembrete")

            reloaded = MemoryManager(Path(tmp) / "memory_store.json")
            self.assertEqual(len(reloaded.list_memories()), 2)
            resumo = reloaded.resumo_para_prompt(query="médico")
            self.assertIn("dr. carlos", resumo.lower())

            fake_response = MagicMock()
            fake_response.parsed = RespostaAssistenteIA(
                mensagem_assistente="Seu médico é o Dr. Carlos.",
                acoes=[AcaoAssistenteIA(tipo="responder", mensagem_assistente="Seu médico é o Dr. Carlos.")],
            )
            fake_client = MagicMock()
            fake_client.models.generate_content.return_value = fake_response

            with patch("ia_parser.genai.Client", return_value=fake_client):
                res = processar_comando_assistente(
                    "Quem é meu médico?",
                    memoria_curta=resumo,
                    api_key="fake-key",
                )
            self.assertEqual(res.origem, "ia")
            sent_prompt = fake_client.models.generate_content.call_args.kwargs["contents"]
            self.assertIn("MEMÓRIA CURTA", sent_prompt)
            self.assertIn("dr. carlos", sent_prompt.lower())

            self.assertTrue(reloaded.delete_memory(item1.id))
            self.assertEqual(len(reloaded.list_memories()), 1)

    def test_pluggable_provider_contract_and_fallback(self) -> None:
        class FakeLocalProvider(AssistenteProvider):
            nome = "local_custom"

            def __init__(self, fail: bool = False) -> None:
                self._fail = fail

            def disponivel(self) -> bool:
                return True

            def processar(self, ctx: ContextoAssistente) -> ResultadoAssistenteIA:
                if self._fail:
                    raise ProviderFallbackError("Modelo local indisponível")
                return ResultadoAssistenteIA(
                    acoes=[AcaoAssistenteIA(tipo="responder", mensagem_assistente="OK local")],
                    mensagem_assistente="OK local",
                    origem="ia",
                )

        # 1. Provedor customizado plugável funciona direto no OrquestradorIA
        orq_ok = OrquestradorIA(primary_provider=FakeLocalProvider(fail=False))
        res_ok = orq_ok.executar(ContextoAssistente(texto_livre="Oi"))
        self.assertEqual(res_ok.mensagem_assistente, "OK local")

        # 2. Se o provedor sinalizar ProviderFallbackError, cai automaticamente no OfflineFallbackProvider
        orq_fb = OrquestradorIA(primary_provider=FakeLocalProvider(fail=True), fallback_provider=OfflineFallbackProvider())
        res_fb = orq_fb.executar(ContextoAssistente(texto_livre="Que horas são?"))
        self.assertEqual(res_fb.origem, "offline_fallback")
        self.assertEqual(res_fb.acoes[0].tool_nome, "hora")
        self.assertIn("indisponível", res_fb.motivo_fallback or "")
        self.assertIsInstance(GeminiProvider(api_key=""), AssistenteProvider)

    def test_voice_io_safe_and_no_mp3_leftovers(self) -> None:
        vc = VoiceController()
        vc.stop_speaking()
        # Sem SpeechRecognition instalado, deve lançar VoiceIOError amigável sem travar
        with patch.dict(sys.modules, {"speech_recognition": None}):
            with self.assertRaises(VoiceIOError):
                ouvir_uma_vez()
        project_mp3s = list(Path(__file__).resolve().parent.glob("*.mp3"))
        self.assertEqual(project_mp3s, [])


if __name__ == "__main__":
    unittest.main()
