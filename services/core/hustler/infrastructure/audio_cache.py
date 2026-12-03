import hashlib
import json
import os
from pathlib import Path
from typing import Awaitable, Callable

import structlog

from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming

logger = structlog.get_logger()

class AudioCache:
    """
    K-504: Akıllı Önbellek (Audio Cache) Mekanizması.
    Aynı metin ve aynı ses profili (voice_id) ile gelen TTS isteklerini 
    API'ye gitmeden doğrudan diskten okuyarak LLM/TTS maliyetlerini sıfırlar.
    """
    def __init__(self, cache_dir: str = ".cache/audio"):
        self.cache_dir = cache_dir
        if not os.path.exists(self.cache_dir):
            os.makedirs(self.cache_dir, exist_ok=True)
            
    def _generate_cache_key(self, text: str, voice_id: str) -> str:
        """
        Metin ve Voice ID'yi birleştirip normalize ederek
        deterministik (tekrar edilebilir) SHA-256 hash üretir.
        """
        normalized_text = text.strip().lower()
        # Hash çakışmasını (Collision) önlemek için araya benzersiz bir ayıraç (:::) koyuyoruz.
        raw_key = f"{voice_id}:::{normalized_text}"
        return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()

    def _timings_path(self, text: str, voice_id: str) -> Path:
        return Path(self.cache_dir) / f"{self._generate_cache_key(text, voice_id)}.timings.json"

    def save_timings(
        self, text: str, voice_id: str, timings: list[WordTiming], duration_sec: float
    ) -> Path:
        t_path = self._timings_path(text, voice_id)
        payload = {
            "duration_sec": float(duration_sec),
            "timings": [{"word": w.word, "start_ms": w.start_ms, "end_ms": w.end_ms} for w in timings],
        }
        t_path.parent.mkdir(parents=True, exist_ok=True)
        t_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return t_path

    def load_timings(self, text: str, voice_id: str) -> tuple[list[WordTiming], float] | None:
        t_path = self._timings_path(text, voice_id)
        if not t_path.is_file():
            return None
        try:
            raw = json.loads(t_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(raw, dict):
            return None
        raw_list = raw.get("timings")
        if not isinstance(raw_list, list):
            return None
        timings = [
            WordTiming(word=str(x["word"]), start_ms=int(x["start_ms"]), end_ms=int(x["end_ms"]))
            for x in raw_list
            if isinstance(x, dict) and "word" in x and "start_ms" in x and "end_ms" in x
        ]
        dur = float(str(raw.get("duration_sec") or 0.0))
        return timings, dur
        
    async def get_or_fetch(
        self, text: str, voice_id: str, fetch_callback: Callable[[str], Awaitable[None]], ext: str = ".mp3"
    ) -> str:
        """
        Metin önbellekte varsa dosya yolunu döner (Cache Hit).
        Yoksa fetch_callback (API Adaptörü) aracılığıyla dosyayı üretir (Cache Miss).
        """
        safe_ext = ext if ext in (".mp3", ".wav") else ".mp3"
        cache_key = self._generate_cache_key(text, voice_id)
        output_path = os.path.join(self.cache_dir, f"{cache_key}{safe_ext}")
        
        # Disk Kontrolü
        if os.path.exists(output_path):
            logger.info("Cache Hit (Önbellekten Okundu)", cache_key=cache_key[:8], voice_id=voice_id)
            return output_path
            
        logger.info("Cache Miss (API'ye Gidiliyor)", cache_key=cache_key[:8], voice_id=voice_id)
        
        # Callback'i (örn. ElevenLabs Adapter) tetikle ve dosyanın diske yazılmasını bekle
        await fetch_callback(output_path)
        
        # Fiziksel doğrulama (Callback sessizce çökerse veya dosyayı yaratmazsa engelle)
        if not os.path.exists(output_path):
            raise RuntimeError(f"KRİTİK HATA: Fetch Callback '{output_path}' dosyasını fiziksel olarak oluşturamadı!")
            
        return output_path
