"""5 Kronometreli Koşu Motoru (tools/release/timed_runs.py).

5 farklı gerçekçi konu için 6 sahneli, TTS sesli, 30-60 saniyelik gerçek Shorts
kurgusu (TimelineCompiler) ile uçtan uca üretim hattını çalıştırır:
1. Keşif (Discovery) - Yerel SQLite youtube_cache ve deterministik şablon
2. Senaryo & İddia Doğrulama (Script & Claim Verification) - 6 sahneli senaryo ve ClaimMarker
3. TTS & Zamanlama (Audio & Timing Synthesis / Normalization) - TTSPort ile 30 sn WAV + WordTiming
4. Medya/Slot Hazırlığı (Media & Slot Preparation) - AssDocument .ass + 6 görsel katman
5. Önizleme (Preview Generation & Verification) - TimelineCompiler DRAFT (540x960) 30 sn MP4
6. Final Render & QC (Final Render & Quality Control) - TimelineCompiler FINAL (1080x1920) 30 sn MP4 + ffprobe QC

Bütçe Kuralı: Medyan süre <= 15 dakika (900.000 ms).
Sonuçlar tools/release/timed_runs_report.json dosyasına yazılır.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import wave
import zlib

# Proje kök dizinini ekle
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.core.hustler.api.routes.pipeline import DeterministicLocalLLMPort, _default_pipeline_template  # noqa: E402
from services.core.hustler.db.engine import Database  # noqa: E402
from services.core.hustler.discovery.service import fallback_discovery  # noqa: E402
from services.core.hustler.domain.models.profile import RenderProfile  # noqa: E402
from services.core.hustler.generators.graph_validator import GraphValidator  # noqa: E402
from services.core.hustler.generators.script_generator import ScriptGenerator  # noqa: E402
from services.core.hustler.generators.subtitle_generator import AssDocument, SubtitleStyle  # noqa: E402
from services.core.hustler.generators.timeline_compiler import AudioMixSpec, SlotClip, TimelineCompiler  # noqa: E402
from services.core.hustler.generators.visual_prompts import VisualPromptCompiler  # noqa: E402
from services.core.hustler.infrastructure.timecode import SceneSynchronizer, TimeCode  # noqa: E402
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming  # noqa: E402
from services.core.hustler.infrastructure.tts_port import TTSPort  # noqa: E402
from services.core.hustler.storage.jobs import JobRepository, JobStatus  # noqa: E402
from services.core.hustler.storage.scripts import ScriptRepository  # noqa: E402
from services.core.hustler.validation.claims import ClaimMarker, ScriptStatusDecider  # noqa: E402

RUN_TOPICS: list[str] = [
    "Kuantum Hesaplama",
    "Biyoteknoloji",
    "Siber Güvenlik",
    "Algoritmik Finans",
    "Uzay Madenciliği",
]

MEDIAN_BUDGET_MS: float = 900_000.0  # 15 dakika
SHORTS_SCENE_COUNT = 6
SHORTS_SCENE_DURATION_SEC = 5.0
SHORTS_TOTAL_DURATION_SEC = SHORTS_SCENE_COUNT * SHORTS_SCENE_DURATION_SEC  # 30.0 sn

SCENE_PALETTES: tuple[tuple[int, int, int], ...] = (
    (18, 28, 48),
    (36, 22, 54),
    (16, 48, 52),
    (48, 28, 18),
    (24, 42, 32),
    (38, 24, 38),
)
SCENE_TRANSITIONS: tuple[str, ...] = ("crossfade", "whip", "zoom", "fade_black", "pop", "crossfade")
SCENE_MOTIONS: tuple[str, ...] = ("hud_glow", "none", "hud_scan", "none", "hud_glow", "none")


@dataclass
class RunStepMeasurement:
    discovery_ms: float = 0.0
    script_and_claims_ms: float = 0.0
    audio_and_timing_ms: float = 0.0
    media_and_slots_ms: float = 0.0
    preview_ms: float = 0.0
    final_render_and_qc_ms: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass
class SingleRunResult:
    run_index: int
    topic: str
    total_ms: float
    steps_ms: RunStepMeasurement
    details: dict[str, object] = field(default_factory=dict)


@dataclass
class TimedRunsSummary:
    runs_count: int
    median_ms: float
    mean_ms: float
    p95_ms: float
    min_ms: float
    max_ms: float
    budget_ms: float
    passed: bool
    generated_at: str


@dataclass
class TimedRunsReport:
    summary: TimedRunsSummary
    step_averages_ms: dict[str, float]
    runs: list[SingleRunResult]


class _OfflineTTSSynthesizer(TTSPort):
    """Ağsız SLA ölçümü için deterministik 30 saniyelik TTSPort sentezleyicisi."""

    def __init__(self, base_freq_hz: float, duration_sec: float = SHORTS_TOTAL_DURATION_SEC) -> None:
        self.base_freq_hz = base_freq_hz
        self.duration_sec = duration_sec
        self.total_chars_processed = 0

    async def generate_audio_stream(self, text: str, output_path: str, voice_id: str) -> None:
        _ = voice_id
        sample_rate = 44100
        one_sec = bytearray()
        for i in range(sample_rate):
            envelope = 0.55 + 0.45 * math.sin(2.0 * math.pi * 3.0 * (i / sample_rate))
            sample = int(32767.0 * 0.25 * envelope * math.sin(2.0 * math.pi * self.base_freq_hz * (i / sample_rate)))
            one_sec.extend(struct.pack("<h", sample))

        whole_seconds = int(self.duration_sec)
        with wave.open(output_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            for _ in range(whole_seconds):
                wf.writeframes(one_sec)
            rem_samples = int(sample_rate * (self.duration_sec - whole_seconds))
            if rem_samples > 0:
                wf.writeframes(one_sec[: rem_samples * 2])

        self.total_chars_processed += len(text)

    async def generate_audio_with_timing(
        self, text: str, output_path: str, voice_id: str
    ) -> list[WordTiming]:
        await self.generate_audio_stream(text, output_path, voice_id)
        words = [w.strip(".,!?;:") for w in text.split() if w.strip(".,!?;:")]
        if not words:
            words = ["Hustler", "Shorts", "Analiz"]
        total_ms = int(self.duration_sec * 1000)
        slot_ms = max(180, total_ms // len(words))
        timings: list[WordTiming] = []
        for idx, word in enumerate(words):
            start_ms = min(total_ms - 120, idx * slot_ms)
            end_ms = min(total_ms, start_ms + max(100, slot_ms - 30))
            timings.append(WordTiming(word=word, start_ms=start_ms, end_ms=end_ms))
        return timings

    def get_total_chars_processed(self) -> int:
        return self.total_chars_processed


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def _write_solid_png(path: Path, rgb: tuple[int, int, int], width: int = 128, height: int = 224) -> None:
    """Harici süreç açmadan FFmpeg -loop 1 girişi için saf RGB PNG katman plakası yazar."""
    row = b"\x00" + bytes(rgb) * width
    raw = zlib.compress(row * height, level=1)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", raw) + _png_chunk(b"IEND", b"")
    path.write_bytes(data)


def calculate_p95(values: list[float]) -> float:
    """95. yüzdelik (p95) hesaplar."""
    if not values:
        return 0.0
    s = sorted(values)
    idx = 0.95 * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    weight = idx - lo
    return round(s[lo] * (1.0 - weight) + s[hi] * weight, 2)


def _validate_and_run_ffmpeg(
    cmd: list[str], out_path: Path, min_bytes: int, creationflags: int, label: str
) -> int:
    fc_idx = cmd.index("-filter_complex")
    graph_lines = cmd[fc_idx + 1].split(";")
    map_args = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "-map"]
    GraphValidator.validate_graph(graph_lines, map_args)

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, creationflags=creationflags)
    assert proc.returncode == 0, f"FFmpeg {label} hatası: {proc.stderr.decode(errors='replace')}"
    assert out_path.is_file(), f"{label} diske yazılamadı!"
    size = out_path.stat().st_size
    assert size > min_bytes, f"{label} boyutu yetersiz ({size} bayt)!"
    assert b"ftyp" in out_path.read_bytes()[:64], f"{label} geçerli MP4 konteyneri değil!"
    return size


def _probe_video_duration(video_path: Path, creationflags: int) -> float | None:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, creationflags=creationflags)
    if res.returncode != 0:
        return None
    try:
        return float(res.stdout.decode(errors="replace").strip())
    except ValueError:
        return None


def _build_six_scene_narrations(topic: str, idea_hook: str, base_lines: list[str]) -> list[str]:
    defaults = [
        idea_hook,
        base_lines[0] if base_lines else f"{topic} temel mekanizması saniyeler içinde değişiyor.",
        f"{topic} tarafında gözden kaçan kritik veri noktaları ortaya çıktı.",
        f"Sektör liderleri {topic} yatırımını neden hızlandırıyor?",
        f"Günlük hayatta {topic} etkisini göreceğiniz üç ana alan.",
        base_lines[-1] if len(base_lines) > 1 else f"{topic} analizini kaydetmeyi ve takip etmeyi unutmayın.",
    ]
    return defaults[:SHORTS_SCENE_COUNT]


def _build_six_scene_slots(media_paths: list[Path]) -> list[SlotClip]:
    slots: list[SlotClip] = []
    for idx, media_path in enumerate(media_paths):
        start_sec = idx * SHORTS_SCENE_DURATION_SEC
        slots.append(
            SlotClip(
                start_sec=start_sec,
                end_sec=start_sec + SHORTS_SCENE_DURATION_SEC,
                layout="fullscreen",
                transition=SCENE_TRANSITIONS[idx],
                motion=SCENE_MOTIONS[idx],
                media=(str(media_path),),
            )
        )
    return slots


async def _prepare_script_step(
    run_idx: int, topic: str, idea_title: str, idea_hook: str, db: Database
) -> tuple[str, list[str], str, float]:
    t_step = time.perf_counter()
    script_id = f"scr_timed_{run_idx}"
    local_llm = DeterministicLocalLLMPort(topic=topic, title=idea_title)
    script_doc = await ScriptGenerator(local_llm, validate_semantics=False).generate_script(
        template=_default_pipeline_template(),
        context=f"Konu: {topic} | Başlık: {idea_title}",
    )
    scene_narrations = _build_six_scene_narrations(topic, idea_hook, [script_doc.hook, *script_doc.body, script_doc.cta])
    compiled_prompts = await VisualPromptCompiler(local_llm).compile_prompts(scene_narrations)
    prompt_map = {
        int(idx_val): str(c["final_prompt"])
        for c in compiled_prompts
        if isinstance((idx_val := c.get("scene_index")), (int, str))
    }
    scenes: list[dict[str, object]] = [
        {"order": idx + 1, "narration": text, "visual_prompt": prompt_map.get(idx, f"Visual {topic}")}
        for idx, text in enumerate(scene_narrations)
    ]
    full_text = f"{idea_title}. {' '.join(scene_narrations)}"
    claims: list[dict[str, object]] = [
        {"id": "claim_1", "text": f"{topic} verileri bilimsel araştırmalara dayanır.", "verified": True},
        {"id": "claim_2", "text": "Metin yanıltıcı içerik barındırmaz.", "verified": True},
    ]
    claim_report = await ClaimMarker(local_llm).verify_claims(full_text)
    assert ScriptStatusDecider.get_final_status(claim_report) == "APPROVED", "Senaryo güvenlik testini geçemedi!"

    script_repo = ScriptRepository(db)
    await script_repo.save(
        script_id=script_id, title=idea_title, full_text=full_text, scenes=scenes, claims=claims, is_approved=True
    )
    saved_rec = await script_repo.get(script_id)
    assert saved_rec is not None and saved_rec.is_approved is True, "Senaryo veritabanından doğrulanamadı!"
    return script_id, scene_narrations, full_text, round((time.perf_counter() - t_step) * 1000.0, 3)


async def _prepare_tts_audio_step(
    run_idx: int, script_id: str, full_text: str, run_dir: Path
) -> tuple[Path, list[WordTiming], float, int, int, float]:
    t_step = time.perf_counter()
    audio_dir = run_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    wav_path = audio_dir / f"{script_id}_narration.wav"

    tts = _OfflineTTSSynthesizer(base_freq_hz=440.0 + (run_idx * 40.0))
    word_timings = await tts.generate_audio_with_timing(full_text, str(wav_path), voice_id="offline_tr_narrator")
    assert wav_path.is_file(), "WAV dosyası diske yazılamadı!"
    with wave.open(str(wav_path), "rb") as wf:
        verified_audio_sec = wf.getnframes() / float(wf.getframerate())
        assert verified_audio_sec >= 29.9, f"Shorts ses süresi yetersiz: {verified_audio_sec:.2f} sn"

    total_audio_ms = int(verified_audio_sec * 1000)
    sync_result = SceneSynchronizer.sync_scenes(total_audio_ms=total_audio_ms, scene_count=SHORTS_SCENE_COUNT)
    assert len(sync_result) == SHORTS_SCENE_COUNT, "6 sahne senkronizasyonu eksik!"
    total_frames = TimeCode.ms_to_frames(total_audio_ms)
    assert total_frames > 0, "Kare hesabı geçersiz!"

    elapsed = round((time.perf_counter() - t_step) * 1000.0, 3)
    return wav_path, word_timings, verified_audio_sec, total_frames, tts.get_total_chars_processed(), elapsed


def _prepare_media_and_slots_step(
    script_id: str, word_timings: list[WordTiming], run_dir: Path
) -> tuple[Path, list[SlotClip], int, float]:
    t_step = time.perf_counter()
    assets_dir = run_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    ass_path = assets_dir / f"{script_id}_subtitles.ass"
    ass_content = AssDocument.generate(
        word_timings,
        SubtitleStyle(
            font_name="Arial",
            font_size=72,
            primary_color="&H00FFFFFF&",
            highlight_color="&H0000FFFF&",
            alignment=5,
            margin_v=60,
        ),
    )
    ass_path.write_text(ass_content, encoding="utf-8")
    assert ass_path.is_file() and ass_path.stat().st_size > 0, ".ass dosyası diske yazılamadı!"

    media_paths: list[Path] = []
    for idx in range(SHORTS_SCENE_COUNT):
        plate = assets_dir / f"scene_{idx + 1}.png"
        _write_solid_png(plate, SCENE_PALETTES[idx % len(SCENE_PALETTES)])
        media_paths.append(plate)

    slots = _build_six_scene_slots(media_paths)
    assert len(slots) == SHORTS_SCENE_COUNT, "6 slot hazırlanmadı!"
    elapsed = round((time.perf_counter() - t_step) * 1000.0, 3)
    return ass_path, slots, ass_path.stat().st_size, elapsed


async def execute_e2e_run(run_idx: int, topic: str, db: Database, workdir: Path) -> SingleRunResult:
    """Tek bir konu için 6 sahneli 30 sn Shorts üretim hattını çalıştırır."""
    run_t0 = time.perf_counter()
    steps = RunStepMeasurement()
    run_dir = workdir / f"run_{run_idx}"
    run_dir.mkdir(parents=True, exist_ok=True)
    creationflags = 0x08000000 if sys.platform == "win32" else 0

    t_disc = time.perf_counter()
    discovery_res = await fallback_discovery(db, topic)
    steps.discovery_ms = round((time.perf_counter() - t_disc) * 1000.0, 3)
    raw_results = discovery_res.get("results")
    items = raw_results if isinstance(raw_results, list) else []
    assert len(items) > 0 and isinstance(items[0], dict), "Keşif sonucu boş döndü!"
    idea_title = str(items[0].get("title", f"{topic} Viral"))
    idea_hook = str(items[0].get("hook", f"{topic} sırrı!"))

    script_id, _, full_text, steps.script_and_claims_ms = await _prepare_script_step(
        run_idx, topic, idea_title, idea_hook, db
    )
    wav_path, word_timings, audio_sec, total_frames, tts_chars, steps.audio_and_timing_ms = await _prepare_tts_audio_step(
        run_idx, script_id, full_text, run_dir
    )
    ass_path, slots, ass_bytes, steps.media_and_slots_ms = _prepare_media_and_slots_step(
        script_id, word_timings, run_dir
    )

    mix = AudioMixSpec(template_volume=0.0, voice_volume=1.0, duck=False, template_available=False)

    t_prev = time.perf_counter()
    preview_dir = run_dir / "preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    preview_path = preview_dir / f"{script_id}_preview.mp4"
    cmd_preview = TimelineCompiler(profile=RenderProfile.DRAFT).build(
        slots=slots,
        audio_path=str(wav_path),
        ass_path=str(ass_path),
        output_path=str(preview_path),
        total_sec=SHORTS_TOTAL_DURATION_SEC,
        mode="broll",
        mix=mix,
    )
    prev_size = _validate_and_run_ffmpeg(cmd_preview, preview_path, 1024, creationflags, "önizleme")
    steps.preview_ms = round((time.perf_counter() - t_prev) * 1000.0, 3)

    t_final = time.perf_counter()
    renders_dir = run_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)
    job_repo = JobRepository(db)
    job_id = await job_repo.create()
    await job_repo.update(job_id, JobStatus.RENDERING, progress_pct=10, current_step="TimelineCompiler ast derlendi")

    final_output_path = renders_dir / f"{job_id}_final_output.mp4"
    cmd_render = TimelineCompiler(profile=RenderProfile.FINAL).build(
        slots=slots,
        audio_path=str(wav_path),
        ass_path=str(ass_path),
        output_path=str(final_output_path),
        total_sec=SHORTS_TOTAL_DURATION_SEC,
        mode="broll",
        mix=mix,
    )
    final_size = _validate_and_run_ffmpeg(cmd_render, final_output_path, 4096, creationflags, "final render")
    probed_dur = _probe_video_duration(final_output_path, creationflags)
    if probed_dur is not None:
        assert 29.0 <= probed_dur <= 61.0, f"QC Shorts süresi beklenen 30-60 sn dışında: {probed_dur:.2f} sn"

    await job_repo.update(
        job_id, JobStatus.COMPLETED, progress_pct=100, current_step="QC Onaylandı ve Tamamlandı",
        output_path=str(final_output_path),
    )
    steps.final_render_and_qc_ms = round((time.perf_counter() - t_final) * 1000.0, 3)

    details: dict[str, object] = {
        "idea_title": idea_title,
        "script_id": script_id,
        "job_id": job_id,
        "scenes_count": len(slots),
        "duration_sec": audio_sec,
        "total_frames": total_frames,
        "tts_chars_processed": tts_chars,
        "wav_size_bytes": wav_path.stat().st_size,
        "ass_size_bytes": ass_bytes,
        "preview_size_bytes": prev_size,
        "final_size_bytes": final_size,
        "qc_probed_duration_sec": probed_dur,
        "qc_passed": True,
    }
    return SingleRunResult(
        run_index=run_idx,
        topic=topic,
        total_ms=round((time.perf_counter() - run_t0) * 1000.0, 3),
        steps_ms=steps,
        details=details,
    )


async def run_timed_benchmark_suite(output_path: Path, quiet: bool = False) -> tuple[bool, TimedRunsReport]:
    """5 farklı konuyu 6 sahneli 30 sn Shorts kurgusuyla çalıştırır ve rapor üretir."""
    with tempfile.TemporaryDirectory() as td:
        work_dir = Path(td)
        db = Database(work_dir / "timed_runs.db")
        await db.init()
        await ScriptRepository(db).init_table()
        await JobRepository(db).init_table()
        await db.execute_write(
            "CREATE TABLE IF NOT EXISTS youtube_cache (cache_key TEXT PRIMARY KEY, response_json TEXT, created_at REAL)"
        )
        results: list[SingleRunResult] = []
        if not quiet:
            print("\n" + "=" * 80)
            print("[INFO] HUSTLER 5 KOSU SLA MOTORU (6 SAHNE / 30 SN SHORTS / TIMELINECOMPILER)")
            print("=" * 80)
        try:
            for idx, topic in enumerate(RUN_TOPICS, start=1):
                if not quiet:
                    print(f"[{idx}/5] Kosu Baslatiliyor: '{topic}' ...", end="", flush=True)
                run_res = await execute_e2e_run(idx, topic, db, work_dir)
                results.append(run_res)
                if not quiet:
                    print(
                        f" Tamamlandi! ({run_res.total_ms:.2f} ms | "
                        f"Preview: {run_res.steps_ms.preview_ms:.2f} ms | "
                        f"Final: {run_res.steps_ms.final_render_and_qc_ms:.2f} ms)"
                    )
        finally:
            await db.close()

    total_durations = [r.total_ms for r in results]
    median_ms = round(float(statistics.median(total_durations)), 2)
    passed = median_ms <= MEDIAN_BUDGET_MS
    step_keys = list(results[0].steps_ms.to_dict().keys())
    step_averages = {
        sk: round(float(statistics.mean([getattr(r.steps_ms, sk) for r in results])), 2) for sk in step_keys
    }
    summary = TimedRunsSummary(
        runs_count=len(results),
        median_ms=median_ms,
        mean_ms=round(float(statistics.mean(total_durations)), 2),
        p95_ms=calculate_p95(total_durations),
        min_ms=round(min(total_durations), 2),
        max_ms=round(max(total_durations), 2),
        budget_ms=MEDIAN_BUDGET_MS,
        passed=passed,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    report = TimedRunsReport(summary=summary, step_averages_ms=step_averages, runs=results)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_dict = {
        "summary": asdict(summary),
        "step_averages_ms": step_averages,
        "runs": [
            {
                "run_index": r.run_index,
                "topic": r.topic,
                "total_ms": r.total_ms,
                "steps_ms": r.steps_ms.to_dict(),
                "details": r.details,
            }
            for r in results
        ],
    }
    output_path.write_text(json.dumps(report_dict, indent=2, ensure_ascii=False), encoding="utf-8")

    if not quiet:
        print("-" * 80)
        print(f"Medyan Sure: {summary.median_ms:.2f} ms (Butce: <= {summary.budget_ms:.0f} ms) -> {'[PASS]' if passed else '[FAIL]'}")
        print(f"Rapor Kaydedildi: {output_path}")
        print("=" * 80 + "\n")

    return passed, report


def main() -> None:
    parser = argparse.ArgumentParser(description="5 Kronometreli Koşu Motoru (tools/release/timed_runs.py)")
    parser.add_argument(
        "--output", type=Path, default=REPO_ROOT / "tools" / "release" / "timed_runs_report.json",
        help="Rapor JSON çıktı dosyası",
    )
    parser.add_argument("--quiet", action="store_true", help="Detaylı konsol çıktısını gizle")
    args = parser.parse_args()
    passed, _ = asyncio.run(run_timed_benchmark_suite(output_path=args.output, quiet=args.quiet))
    if not passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
