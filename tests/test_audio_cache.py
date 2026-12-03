"""AudioCache gerçek disk mantığı (tmp_path); yalnızca TTS callback'i sahte."""

import hashlib
from pathlib import Path

import pytest

from services.core.hustler.infrastructure.audio_cache import AudioCache


class Recorder:
    def __init__(self, write: bool = True) -> None:
        self.paths: list[str] = []
        self.write = write

    async def __call__(self, output_path: str) -> None:
        self.paths.append(output_path)
        if self.write:
            Path(output_path).write_bytes(b"MP3")


def test_cache_dir_is_created(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b"

    AudioCache(str(target))

    assert target.is_dir()


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("Merhaba", "  merhaba  ", True),
        ("MERHABA", "merhaba", True),
        ("merhaba", "merhaba!", False),
    ],
)
def test_key_normalization(tmp_path: Path, a: str, b: str, same: bool) -> None:
    cache = AudioCache(str(tmp_path))

    assert (
        cache._generate_cache_key(a, "v") == cache._generate_cache_key(b, "v")
    ) is same


def test_key_is_exact_sha256_and_voice_sensitive(tmp_path: Path) -> None:
    cache = AudioCache(str(tmp_path))

    assert (
        cache._generate_cache_key(" Hi ", "v1")
        == hashlib.sha256(b"v1:::hi").hexdigest()
    )
    assert cache._generate_cache_key("hi", "v1") != cache._generate_cache_key(
        "hi", "v2"
    )


async def test_miss_calls_callback_once_then_hit_skips_it(tmp_path: Path) -> None:
    cache = AudioCache(str(tmp_path))
    cb = Recorder()

    first = await cache.get_or_fetch("selam", "v", cb)
    second = await cache.get_or_fetch("SELAM", "v", cb)

    assert first == second
    assert first.endswith(".mp3")
    assert Path(first).read_bytes() == b"MP3"
    assert cb.paths == [first]


async def test_callback_that_creates_no_file_raises(tmp_path: Path) -> None:
    cache = AudioCache(str(tmp_path))

    with pytest.raises(RuntimeError, match="fiziksel olarak oluşturamadı"):
        await cache.get_or_fetch("x", "v", Recorder(write=False))


async def test_callback_exception_propagates_and_nothing_is_cached(
    tmp_path: Path,
) -> None:
    cache = AudioCache(str(tmp_path))

    async def failing(_: str) -> None:
        raise ConnectionError("tts down")

    with pytest.raises(ConnectionError):
        await cache.get_or_fetch("x", "v", failing)

    assert list(tmp_path.iterdir()) == []


async def test_10k_char_text_still_produces_fixed_length_filename(
    tmp_path: Path,
) -> None:
    cache = AudioCache(str(tmp_path))

    path = await cache.get_or_fetch("a" * 10_000, "v", Recorder())

    assert len(Path(path).stem) == 64


async def test_save_and_load_timings_sidecar(tmp_path: Path) -> None:
    from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming

    cache = AudioCache(str(tmp_path))
    assert cache.load_timings("merhaba", "v1") is None
    timings = [WordTiming(word="Merhaba", start_ms=0, end_ms=650), WordTiming(word="dünya", start_ms=700, end_ms=1450)]
    t_path = cache.save_timings("  Merhaba  ", "v1", timings, 1.5)
    assert t_path.name.endswith(".timings.json") and t_path.is_file()
    loaded = cache.load_timings("merhaba", "v1")
    assert loaded == (timings, 1.5)


async def test_generate_audio_fallback_skips_cache_and_writes_silent_wav(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import struct
    import wave
    from httpx import ASGITransport, AsyncClient
    from services.core.hustler.main import SESSION_TOKEN, app
    from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.setattr("services.core.hustler.api.routes.pipeline._resolve_env_key", lambda _k: "")

    class _FailingEdge:
        async def generate_audio_with_timing(self, text: str, output_path: str, voice_id: str) -> list[WordTiming]:
            _ = (text, output_path, voice_id)
            raise OSError("edge offline")

    monkeypatch.setattr("services.core.hustler.api.routes.pipeline._build_edge_tts_port", lambda: _FailingEdge())
    cache = AudioCache(str(tmp_path / "audio_cache"))
    old_cache = getattr(app.state, "audio_cache", None)
    old_tts = getattr(app.state, "tts_port", None)
    app.state.audio_cache = cache
    app.state.tts_port = None
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            long_text = " ".join(f"kelime{i}" for i in range(25))  # > 5sn
            r1 = await client.post("/api/v1/pipeline/audio", headers=headers, json={"script_id": "fb_1", "voice_id": "v1", "text": long_text})
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["tts_mode"] == "fallback"
            assert d1["has_real_alignment"] is False
            assert list((tmp_path / "audio_cache").iterdir()) == []
            wav_p = Path(str(d1["audio_path"]))
            with wave.open(str(wav_p), "rb") as wf:
                frames = wf.readframes(wf.getnframes())
                dur_actual = wf.getnframes() / float(wf.getframerate())
            assert dur_actual > 5.0
            samples = struct.unpack(f"<{len(frames) // 2}h", frames)
            assert set(samples) == {0}

            class _MockTts:
                async def generate_audio_with_timing(self, text: str, output_path: str, voice_id: str) -> list[WordTiming]:
                    _ = (text, voice_id)
                    Path(output_path).write_bytes(b"ID3" + b"\x00" * 64)
                    return [WordTiming(word="Gerçek", start_ms=0, end_ms=1200)]

            app.state.tts_port = _MockTts()
            r2 = await client.post("/api/v1/pipeline/audio", headers=headers, json={"script_id": "el_1", "voice_id": "v1", "text": long_text})
            r3 = await client.post("/api/v1/pipeline/audio", headers=headers, json={"script_id": "el_2", "voice_id": "v1", "text": long_text})
            assert r2.json()["tts_mode"] == "elevenlabs"
            assert r3.json()["tts_mode"] == "elevenlabs"
            assert r3.json()["has_real_alignment"] is True
            assert r3.json()["word_count"] == 1
            assert r3.json()["duration_seconds"] == 1.2
    finally:
        app.state.audio_cache = old_cache
        app.state.tts_port = old_tts
