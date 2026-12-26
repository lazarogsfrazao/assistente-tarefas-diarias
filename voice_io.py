from __future__ import annotations

import subprocess
import sys
import threading

_PS_TTS_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$text = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($text)) { exit 0 }
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$ptVoice = $synth.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'pt*' } | Select-Object -First 1
if ($ptVoice) { $synth.SelectVoice($ptVoice.VoiceInfo.Name) }
$synth.Rate = 1
$synth.Speak($text)
"""


class VoiceIOError(Exception):
    """Erro amigável para recursos opcionais de entrada de voz ou leitura em voz alta."""


class VoiceController:
    """Gerencia leitura em voz alta (Windows SAPI, sem arquivos .mp3) e captura pontual de voz."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tts_proc: subprocess.Popen | None = None

    def stop_speaking(self) -> None:
        with self._lock:
            proc = self._tts_proc
            self._tts_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass

    def speak_async(self, text: str) -> None:
        """Lê um texto em voz alta em background usando SAPI nativo (zero arquivos .mp3)."""
        cleaned = " ".join(str(text or "").split()).strip()
        if not cleaned:
            return
        # Limita leitura para respostas curtas e fluidas
        if len(cleaned) > 450:
            cleaned = cleaned[:447] + "..."

        self.stop_speaking()
        worker = threading.Thread(target=self._speak_worker, args=(cleaned,), daemon=True)
        worker.start()

    def _speak_worker(self, cleaned: str) -> None:
        if sys.platform != "win32":
            return

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", _PS_TTS_SCRIPT],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                creationflags=creationflags,
            )
        except OSError:
            return

        with self._lock:
            self._tts_proc = proc

        try:
            proc.communicate(input=cleaned, timeout=30)
        except (subprocess.TimeoutExpired, OSError):
            try:
                proc.kill()
            except OSError:
                pass
        finally:
            with self._lock:
                if self._tts_proc is proc:
                    self._tts_proc = None


def ouvir_uma_vez(timeout: int = 6, phrase_time_limit: int = 10) -> str:
    """Captura pontual de voz (1 tentativa única, sem loop infinito e sem criar arquivos .mp3)."""
    try:
        import speech_recognition as sr  # type: ignore[import-not-found]
    except ImportError as exc:
        raise VoiceIOError(
            "Entrada de voz opcional requer o pacote 'SpeechRecognition' (e 'pyaudio').\n"
            "Dica: no Windows você também pode ditar direto no campo de texto usando o atalho Win + H!"
        ) from exc

    recognizer = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.4)
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
    except sr.WaitTimeoutError as exc:
        raise VoiceIOError("Nenhuma fala detectada dentro do tempo limite. Tente falar logo após clicar.") from exc
    except Exception as exc:
        raise VoiceIOError(
            f"Não foi possível acessar o microfone ({exc}). "
            "Verifique as permissões de microfone ou use Win + H no Windows."
        ) from exc

    try:
        texto = recognizer.recognize_google(audio, language="pt-BR")
    except sr.UnknownValueError as exc:
        raise VoiceIOError("Não consegui entender o que foi dito. Tente falar um pouco mais claro.") from exc
    except Exception as exc:
        raise VoiceIOError(f"Falha ao transcrever voz agora: {exc}") from exc

    cleaned = str(texto or "").strip()
    if not cleaned:
        raise VoiceIOError("Nenhum texto foi capturado do áudio.")
    return cleaned
