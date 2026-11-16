from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.generators.subtitle_generator import AssDocument, SubtitleStyle
from services.core.hustler.generators.timeline_compiler import SlotClip, TimelineCompiler
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming

FFMPEG = shutil.which("ffmpeg")


def _filter_graph(cmd: list[str]) -> str:
    return cmd[cmd.index("-filter_complex") + 1]


def test_broll_chain_uses_slot_transitions_and_offsets() -> None:
    slots = [
        SlotClip(0, 2, media=("a.png",), motion="zoom_in"),
        SlotClip(2, 4, transition="fade_black", media=("b.png",)),
        SlotClip(4, 6, transition="whip_left", media=("c.png",)),
    ]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(slots, "t.wav", "s.ass", "out.mp4", 6.0, mode="broll")
    graph = _filter_graph(cmd)
    assert "xfade=transition=fadeblack:duration=0.6:offset=2.000" in graph
    assert "xfade=transition=slideleft:duration=0.25:offset=4.000" in graph
    assert "zoompan=z='min(1+0.0015*on,1.2)'" in graph
    assert cmd[-1] == "out.mp4" and cmd[-3:-1] == ["-t", "6.000"]


def test_split_vertical_stacks_two_inputs_and_center_overlay_blurs() -> None:
    slots = [
        SlotClip(0, 3, layout="split_vertical", media=("a.png", "b.mp4")),
        SlotClip(3, 6, layout="center_overlay", media=("c.png",)),
    ]
    cmd = TimelineCompiler(RenderProfile.FINAL).build(slots, "t.wav", "s.ass", "out.mp4", 6.0, mode="broll")
    graph = _filter_graph(cmd)
    assert "vstack=inputs=2" in graph and "scale=1080:960" in graph
    assert "boxblur=20:2" in graph and "drawbox=" in graph
    assert cmd.count("-i") == 4  # 2 (split) + 1 (overlay) + ses


def test_split_without_second_media_uses_black_half() -> None:
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 3, layout="split_vertical", media=("a.png",))], "t.wav", "s.ass", "o.mp4", 3.0, mode="broll"
    )
    assert "color=c=black:s=540x480" in _filter_graph(cmd)


def test_blueprint_overlays_only_slots_with_media_in_their_window() -> None:
    slots = [SlotClip(0, 2, media=("a.png",)), SlotClip(2, 4), SlotClip(4, 6, media=("b.png",))]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "o.mp4", 6.0, mode="blueprint", base_video="base.mp4"
    )
    graph = _filter_graph(cmd)
    assert "overlay=enable='between(t,0.000,2.000)'" in graph
    assert "overlay=enable='between(t,4.000,6.000)'" in graph
    assert "between(t,2.000,4.000)" not in graph
    assert cmd[cmd.index("-i") + 1] == "base.mp4"


def test_voice_audio_input_is_not_looped() -> None:
    cmd = TimelineCompiler(RenderProfile.DRAFT).build([SlotClip(0, 2, media=("a.png",))], "t.wav", "s.ass", "o.mp4", 2.0, mode="broll")
    audio_pos = cmd.index("t.wav")
    assert cmd[audio_pos - 1] == "-i" and "-stream_loop" not in cmd[audio_pos - 3 : audio_pos]


def test_empty_slots_rejected() -> None:
    with pytest.raises(ValueError):
        TimelineCompiler().build([], "t.wav", "s.ass", "o.mp4", 3.0)


def _run(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(cmd, capture_output=True, timeout=120, check=False)


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
@pytest.mark.parametrize("mode", ["broll", "blueprint"])
def test_compiled_graph_actually_renders_with_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    for name, color in (("a.png", "red"), ("b.png", "blue")):
        _run([FFMPEG, "-y", "-f", "lavfi", "-i", f"color=c={color}:s=320x568:d=1", "-frames:v", "1", name])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=2:r=30", "-pix_fmt", "yuv420p", "c.mp4"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=6", "t.wav"])
    ass = AssDocument.generate(
        [WordTiming(word="merhaba", start_ms=0, end_ms=800)], SubtitleStyle.from_studio("sans", "sm", "#FFFFFF", 80, "box")
    )
    Path("s.ass").write_text(ass, encoding="utf-8")

    slots = [
        SlotClip(0, 2, media=("a.png",), motion="zoom_in"),
        SlotClip(2, 4, layout="split_vertical", transition="whip_left", media=("a.png", "c.mp4")),
        SlotClip(4, 6, layout="center_overlay", transition="fade_black", media=("b.png",)),
    ]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out.mp4", 6.0, mode="broll" if mode == "broll" else "blueprint", base_video="c.mp4"
    )
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    out = Path("out.mp4")
    assert out.is_file() and out.stat().st_size > 1000
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        res = _run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "out.mp4"])
        assert abs(float(res.stdout.decode().strip()) - 6.0) < 0.5


def test_audio_ducking_graph_uses_sidechain_and_slot_mute_windows() -> None:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    slots = [SlotClip(0, 2, media=("a.png",)), SlotClip(2, 4, media=("b.png",), keep_template_audio=False)]
    mix = AudioMixSpec(template_volume=0.5, voice_volume=0.9, duck=True, template_available=True)
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "o.mp4", 4.0, mode="blueprint", base_video="base.mp4", mix=mix
    )
    graph = _filter_graph(cmd)
    assert "[0:a]volume=0.50,volume='if(between(t,2.000,4.000),0,1)':eval=frame" in graph
    assert "asplit=2[vmix][vsc]" in graph and "sidechaincompress=" in graph
    assert cmd[cmd.index("-map", cmd.index("-map") + 1) + 1] == "[aout]"


def test_audio_without_template_audio_maps_voice_directly_or_scaled() -> None:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    build = TimelineCompiler(RenderProfile.DRAFT).build
    raw = build([SlotClip(0, 2, media=("a.png",))], "t.wav", "s.ass", "o.mp4", 2.0, mode="broll")
    assert raw[raw.index("-map", raw.index("-map") + 1) + 1] == "1:a"
    scaled = build([SlotClip(0, 2, media=("a.png",))], "t.wav", "s.ass", "o.mp4", 2.0, mode="broll", mix=AudioMixSpec(voice_volume=0.5))
    assert "[1:a]volume=0.50[aout]" in _filter_graph(scaled)


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
@pytest.mark.parametrize("duck", [True, False])
def test_blueprint_with_template_audio_renders_with_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, duck: bool
) -> None:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec, has_audio_stream

    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "color=c=red:s=320x568:d=1", "-frames:v", "1", "a.png"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=2:r=30", "-f", "lavfi", "-i", "sine=frequency=220:d=2",
          "-pix_fmt", "yuv420p", "-shortest", "base.mp4"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=4", "t.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="x", start_ms=0, end_ms=500)], SubtitleStyle()), encoding="utf-8")
    if shutil.which("ffprobe"):
        assert has_audio_stream("base.mp4") is True
        assert has_audio_stream("a.png") is False
    slots = [SlotClip(0, 2, media=("a.png",)), SlotClip(2, 4, keep_template_audio=False)]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out.mp4", 4.0, mode="blueprint", base_video="base.mp4",
        mix=AudioMixSpec(template_volume=0.6, voice_volume=1.0, duck=duck, template_available=True),
    )
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out.mp4").stat().st_size > 1000


def test_fit_mode_contain_adds_aspect_decrease_and_obsidian_pad() -> None:
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 3, fit_mode="contain", media=("a.png",))], "t.wav", "s.ass", "o.mp4", 3.0, mode="broll"
    )
    assert "force_original_aspect_ratio=decrease,pad=540:960:(ow-iw)/2:(oh-ih)/2:color=#07090E" in _filter_graph(cmd)


def test_split_vertical_only_zone_b_places_black_top_and_media_bottom() -> None:
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 3, layout="split_vertical", media=(), media_b="b.mp4")], "t.wav", "s.ass", "o.mp4", 3.0, mode="broll"
    )
    graph = _filter_graph(cmd)
    assert "color=c=black:s=540x480" in graph
    assert "[c0t]" in graph and "[0:v]scale=540:480" in graph and "[c0b]" in graph


def test_playback_speed_applies_setpts_and_atempo_and_scales_duration() -> None:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 5, media=("a.png",))],
        "t.wav",
        "s.ass",
        "o.mp4",
        5.0,
        mode="broll",
        mix=AudioMixSpec(speed=1.25),
    )
    graph = _filter_graph(cmd)
    assert "setpts=PTS/1.250" in graph
    assert "atempo=1.25" in graph
    assert cmd[-3:-1] == ["-t", "4.000"]


def test_4layer_bgm_sfx_suppress_vocals_offset_and_caption_mask(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Görev 10.3: 4-katmanlı BGM+fade+ducking, adelay SFX, suppress_vocals, -ss offset ve mask_source_caption."""
    from services.core.hustler.generators.sfx_synthesizer import ensure_sfx_pack
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    monkeypatch.chdir(tmp_path)
    ensure_sfx_pack(tmp_path / "assets" / "sfx")
    bgm_file = tmp_path / "bgm.wav"
    assert FFMPEG is not None or True
    # Gerçek boş WAV oluştur (FFmpeg dışı AST testi için de geçerli)
    import wave
    with wave.open(str(bgm_file), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        wf.writeframes(b"\x00\x00" * 44100)

    slots = [
        SlotClip(0, 2, media=("clip.mp4",), media_offset_sec=1.5),
        SlotClip(2, 4, sfx="whoosh", sfx_volume=0.9),
    ]
    mix = AudioMixSpec(
        template_volume=0.5,
        voice_volume=1.0,
        duck=True,
        template_available=True,
        bgm_path=str(bgm_file),
        bgm_volume=0.35,
        sfx_volume=0.8,
        duck_level=0.2,
        suppress_vocals=True,
        bgm_offset_sec=1.0,
        bgm_fade_in=0.4,
        bgm_fade_out=0.8,
        mask_source_caption=True,
        caption_y_pct=78,
    )
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out.mp4", 4.0, mode="blueprint", base_video="base.mp4", mix=mix
    )
    graph = _filter_graph(cmd)
    assert "-ss" in cmd and "1.500" in cmd
    assert "pan=stereo|c0=c0-c1|c1=c1-c0,highpass=f=120" in graph
    assert "afade=t=in:st=0:d=0.40" in graph
    assert "afade=t=out:st=3.20:d=0.80" in graph
    assert "sidechaincompress=" in graph
    assert "adelay=2000|2000" in graph
    assert "drawbox=x=0:y=ih*0.710:w=iw:h=ih*0.14:color=black@0.86:t=fill" in graph


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_4layer_audio_bgm_sfx_mask_actually_renders_with_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.generators.sfx_synthesizer import ensure_sfx_pack
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    ensure_sfx_pack(tmp_path / "assets" / "sfx")
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=2:r=30", "-f", "lavfi", "-i", "sine=frequency=220:d=2",
          "-pix_fmt", "yuv420p", "-shortest", "base.mp4"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=4", "t.wav"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=110:d=3", "bgm.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="pro", start_ms=0, end_ms=1000)], SubtitleStyle()), encoding="utf-8")
    slots = [SlotClip(0, 2), SlotClip(2, 4, sfx="pop", sfx_volume=0.8)]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out_v2.mp4", 4.0, mode="blueprint", base_video="base.mp4",
        mix=AudioMixSpec(template_volume=0.4, voice_volume=1.0, duck=True, template_available=True, bgm_path="bgm.wav", bgm_volume=0.3, sfx_volume=0.8, suppress_vocals=True, mask_source_caption=True),
    )
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out_v2.mp4").stat().st_size > 1000

