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
    assert "xfade=transition=" in graph
    assert "color=c=black:s=540x960" in graph
    assert "base.mp4" not in cmd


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
        slots, "t.wav", "s.ass", "out.mp4", 6.0, mode="broll" if mode == "broll" else "blueprint", base_video="unused_base.mp4"
    )
    assert "unused_base.mp4" not in cmd
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    out = Path("out.mp4")
    assert out.is_file() and out.stat().st_size > 1000
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        res = _run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "out.mp4"])
        assert abs(float(res.stdout.decode().strip()) - 6.0) < 0.5


def test_audio_ducking_graph_uses_sidechain_and_slot_mute_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"\x00" * 64)
    monkeypatch.setattr("services.core.hustler.generators.timeline_compiler.has_audio_stream", lambda _p: True)

    slots = [SlotClip(0, 2, media=(str(clip),)), SlotClip(2, 4, media=("b.png",), keep_template_audio=False)]
    mix = AudioMixSpec(template_volume=0.5, voice_volume=0.9, duck=True, template_available=True)
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "o.mp4", 4.0, mode="blueprint", base_video="base.mp4", mix=mix
    )
    graph = _filter_graph(cmd)
    assert "base.mp4" not in cmd
    assert "concat=n=2:v=0:a=1" in graph and "volume=0.50" in graph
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
    slots = [SlotClip(0, 2, media=("clip.mp4",)), SlotClip(2, 4, media=("a.png",), keep_template_audio=False)]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out.mp4", 4.0, mode="broll", base_video="base_unused.mp4",
        mix=AudioMixSpec(template_volume=0.6, voice_volume=1.0, duck=duck, template_available=True),
    )
    assert "base_unused.mp4" not in cmd
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=2:r=30", "-f", "lavfi", "-i", "sine=frequency=220:d=2",
          "-pix_fmt", "yuv420p", "-shortest", "clip.mp4"])
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out.mp4", 4.0, mode="broll", base_video="base_unused.mp4",
        mix=AudioMixSpec(template_volume=0.6, voice_volume=1.0, duck=duck, template_available=True),
    )
    assert "base_unused.mp4" not in cmd
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out.mp4").stat().st_size > 1000


def test_fit_mode_contain_adds_aspect_decrease_and_blurred_bg() -> None:
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 3, fit_mode="contain", media=("a.png",))], "t.wav", "s.ass", "o.mp4", 3.0, mode="broll"
    )
    graph = _filter_graph(cmd)
    assert "[0:v]split=2[bg_0][fg_0]" in graph
    assert "boxblur=24:2,eq=brightness=-0.22[bgf_0]" in graph
    assert "[fg_0]scale=540:960:force_original_aspect_ratio=decrease[fgf_0]" in graph
    assert "[bgf_0][fgf_0]overlay=(W-w)/2:(H-h)/2,setsar=1" in graph


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_fit_mode_contain_blurred_bg_renders_1080x1920_with_ffmpeg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=1920x1080:d=1.2:r=30", "-pix_fmt", "yuv420p", "wide169.mp4"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=1.2", "t.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="contain", start_ms=0, end_ms=600)], SubtitleStyle()), encoding="utf-8")
    cmd = TimelineCompiler(RenderProfile.FINAL).build(
        [SlotClip(0, 1.2, fit_mode="contain", media=("wide169.mp4",))], "t.wav", "s.ass", "out_contain.mp4", 1.2, mode="broll"
    )
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out_contain.mp4").stat().st_size > 1000
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        probe = _run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", "out_contain.mp4"])
        assert probe.stdout.decode().strip() == "1080x1920"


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

    clip_file = tmp_path / "clip.mp4"
    clip_file.write_bytes(b"\x00" * 64)
    monkeypatch.setattr("services.core.hustler.generators.timeline_compiler.has_audio_stream", lambda _p: True)

    slots = [
        SlotClip(0, 2, media=(str(clip_file),), media_offset_sec=1.5),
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
        slots, "t.wav", "s.ass", "out.mp4", 4.0, mode="broll", base_video="base.mp4", mix=mix
    )
    graph = _filter_graph(cmd)
    assert "base.mp4" not in cmd
    assert "-ss" in cmd and "1.500" in cmd
    assert "pan=stereo|c0=c0-c1|c1=c1-c0,highpass=f=120" in graph
    assert "afade=t=in:st=0:d=0.40" in graph
    assert "afade=t=out:st=3.20:d=0.80" in graph
    assert "sidechaincompress=" in graph
    assert "adelay=" not in graph
    assert "delogo=" in graph and ":show=0" in graph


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
          "-pix_fmt", "yuv420p", "-shortest", "clip.mp4"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=4", "t.wav"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=110:d=3", "bgm.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="pro", start_ms=0, end_ms=1000)], SubtitleStyle()), encoding="utf-8")
    slots = [SlotClip(0, 2, media=("clip.mp4",)), SlotClip(2, 4, media=("clip.mp4",), sfx="pop", sfx_volume=0.8)]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out_v2.mp4", 4.0, mode="broll", base_video="base.mp4",
        mix=AudioMixSpec(template_volume=0.4, voice_volume=1.0, duck=True, template_available=True, bgm_path="bgm.wav", bgm_volume=0.3, sfx_volume=0.8, suppress_vocals=True, mask_source_caption=True),
    )
    assert "base.mp4" not in cmd
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out_v2.mp4").stat().st_size > 1000


def test_independent_mask_coordinates_apply_in_broll_mode() -> None:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    mix_box = AudioMixSpec(mask_source_caption=True, mask_mode="box", mask_x_pct=0, mask_w_pct=100, caption_y_pct=82, mask_y_pct=30, mask_height_pct=20)
    cmd_box = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 3, media=("a.png",))], "t.wav", "s.ass", "out.mp4", 3.0, mix=mix_box
    )
    assert "drawbox=x=2:y=ih*0.200" in _filter_graph(cmd_box) or "drawbox=x=2:y=192:w=536:h=192:color=black@0.86:t=fill" in _filter_graph(cmd_box)

    mix_delogo = AudioMixSpec(mask_source_caption=True, mask_mode="delogo", mask_x_pct=12, mask_w_pct=76, mask_y_pct=48, mask_height_pct=14)
    cmd_delogo = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 3, media=("a.png",))], "t.wav", "s.ass", "out.mp4", 3.0, mix=mix_delogo
    )
    assert "delogo=" in _filter_graph(cmd_delogo) and ":show=0" in _filter_graph(cmd_delogo)


def test_sfx_amix_linear_gain_and_video_skips_zoompan() -> None:
    from services.core.hustler.generators.sfx_synthesizer import ensure_sfx_pack
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    ensure_sfx_pack()
    slots = [
        SlotClip(0, 2, media=("clip.mp4",), motion="zoom_in"),
        SlotClip(2, 4, media=("img.png",), layout="center_overlay", motion="zoom_in", sfx="pop"),
        SlotClip(4, 6, media=("clip2.mp4",), sfx="whoosh"),
    ]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out.mp4", 6.0, mode="broll", mix=AudioMixSpec(template_available=False)
    )
    graph = _filter_graph(cmd)
    # Aşama 17: Yapay geçiş SFX ses karışımı devre dışı; temiz ses çıkar
    assert "adelay=" not in graph and "sfx0" not in graph
    # Video slot (c0) zoompan almaz, center_overlay görsel (c1) zoompan korur
    assert graph.count("zoompan=") == 1
    assert "boxblur=20:2" in graph and "zoompan=z='min(1+0.0015*on,1.2)'" in graph


def test_fit_crop_x_focal_point_and_default_compat() -> None:
    from services.core.hustler.generators.timeline_compiler import clamp_crop_x

    for bad in (float("nan"), float("inf"), float("-inf"), "inf", "-inf", "nan", True, False, 10**400, None):
        assert clamp_crop_x(bad) == 50

    default_cmd = TimelineCompiler(RenderProfile.FINAL).build(
        [SlotClip(0, 2, media=("a.png",), fit_mode="cover", crop_x=50)], "t.wav", "s.ass", "o.mp4", 2.0
    )
    assert "crop=1080:1920,setsar=1" in _filter_graph(default_cmd)

    right_cmd = TimelineCompiler(RenderProfile.FINAL).build(
        [SlotClip(0, 2, media=("a.png",), fit_mode="cover", crop_x=85)], "t.wav", "s.ass", "o.mp4", 2.0
    )
    assert "crop=1080:1920:(iw-ow)*0.85:(ih-oh)/2,setsar=1" in _filter_graph(right_cmd)

    left_cmd = TimelineCompiler(RenderProfile.FINAL).build(
        [SlotClip(0, 2, layout="split_vertical", media=("a.png", "b.mp4"), crop_x=15)], "t.wav", "s.ass", "o.mp4", 2.0
    )
    assert "crop=1080:960:(iw-ow)*0.15:(ih-oh)/2,setsar=1" in _filter_graph(left_cmd)

    clamped_low = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 2, media=("a.png",), crop_x=-20)], "t.wav", "s.ass", "o.mp4", 2.0
    )
    clamped_high = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 2, media=("a.png",), crop_x=140)], "t.wav", "s.ass", "o.mp4", 2.0
    )
    assert "crop=540:960:(iw-ow)*0.00:(ih-oh)/2" in _filter_graph(clamped_low)
    assert "crop=540:960:(iw-ow)*1.00:(ih-oh)/2" in _filter_graph(clamped_high)


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_crop_x_renders_horizontal_image_with_ffmpeg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=1920x1080:d=1", "-frames:v", "1", "wide.png"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=1", "t.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="test", start_ms=0, end_ms=500)], SubtitleStyle()), encoding="utf-8")
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 1.0, media=("wide.png",), fit_mode="cover", crop_x=85)], "t.wav", "s.ass", "out_cropx.mp4", 1.0
    )
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out_cropx.mp4").stat().st_size > 1000


def test_stage11_scale_crop_xy_and_clip_speed_graph() -> None:
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 2.0, media=("clip.mp4",), fit_mode="cover", scale=140, crop_x=25, crop_y=75, clip_speed=1.5)],
        "t.wav", "s.ass", "o.mp4", 2.0,
    )
    graph = _filter_graph(cmd)
    assert "-t" in cmd and "3.000" in cmd
    assert "scale=756:1344:force_original_aspect_ratio=increase,crop=540:960:(iw-ow)*0.25:(ih-oh)*0.75" in graph
    assert "setpts=PTS/1.500,fps=30,trim=duration=2.000,setpts=PTS-STARTPTS" in graph


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_stage11_scale_crop_xy_clip_speed_renders_with_ffmpeg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=640x360:d=4:r=30", "-pix_fmt", "yuv420p", "clip.mp4"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=2", "t.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="pro", start_ms=0, end_ms=500)], SubtitleStyle()), encoding="utf-8")
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 2.0, media=("clip.mp4",), fit_mode="cover", scale=140, crop_x=25, crop_y=75, clip_speed=1.5)],
        "t.wav", "s.ass", "out_s11.mp4", 2.0,
    )
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out_s11.mp4").stat().st_size > 1000


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_stage113_broll_clip_audio_renders_with_ffmpeg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=4:r=30", "-f", "lavfi", "-i", "sine=frequency=220:d=4", "-pix_fmt", "yuv420p", "-shortest", "clip_a.mp4"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "color=c=green:s=320x568:d=1", "-frames:v", "1", "img_b.png"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=4", "t.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="test", start_ms=0, end_ms=500)], SubtitleStyle()), encoding="utf-8")

    slots = [
        SlotClip(0, 2.0, media=("clip_a.mp4",), media_offset_sec=0.5, clip_speed=1.25, clip_volume=90),
        SlotClip(2.0, 4.0, media=("img_b.png",)),
    ]
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        slots, "t.wav", "s.ass", "out_broll_aud.mp4", 4.0, mode="broll",
        mix=AudioMixSpec(template_volume=0.6, voice_volume=1.0, template_available=True),
    )
    graph = _filter_graph(cmd)
    assert "concat=n=2:v=0:a=1" in graph and "anullsrc=" in graph
    assert "volume=0.54,atempo=1.25" in graph and "[tpl]" in graph
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]
    assert Path("out_broll_aud.mp4").stat().st_size > 1000


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_stage18_sidechain_apad_preserves_bgm_after_short_voice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from array import array
    import math
    import subprocess
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec

    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "color=c=black:s=320x568:d=1", "-frames:v", "1", "bg.png"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=1.5", "voice.wav"])
    _run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=220:d=4.0", "bgm.wav"])
    Path("s.ass").write_text(AssDocument.generate([WordTiming(word="kısa", start_ms=0, end_ms=500)], SubtitleStyle()), encoding="utf-8")

    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0, 4.0, media=("bg.png",))], "voice.wav", "s.ass", "out_apad.mp4", 4.0,
        mix=AudioMixSpec(template_available=False, bgm_path="bgm.wav", bgm_volume=0.6, duck=True, voice_volume=1.0),
    )
    assert "apad=whole_dur=4.000" in _filter_graph(cmd)
    proc = _run(cmd)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1500:]

    pcm_proc = subprocess.run(
        [FFMPEG, "-nostdin", "-ss", "2.4", "-t", "1.0", "-i", "out_apad.mp4", "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
        capture_output=True, timeout=15, check=True,
    )
    samples = array("h")
    samples.frombytes(pcm_proc.stdout[: len(pcm_proc.stdout) - (len(pcm_proc.stdout) % 2)])
    rms = math.sqrt(sum(s * s for s in samples) / max(1, len(samples)))
    assert rms > 500



