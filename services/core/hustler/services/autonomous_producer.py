"""5 adımlı otonom Shorts üretim hattı (Brief -> Araştırma -> Senarist -> Yönetmen -> Ses)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Literal, Optional

from fastapi import Request
from pydantic import TypeAdapter
import structlog

from services.core.hustler.api.routes.channel_media import build_template_cues, get_or_build_channel_profile
from services.core.hustler.api.routes.channel_schemas import TemplateTtsRequest
from services.core.hustler.api.routes.pipeline import (
    AudioRequest, StudioSubtitleStyle, _resolve_chat_llm, _resolve_env_key, generate_audio,
)
from services.core.hustler.infrastructure.elevenlabs_voices import ElevenLabsVoiceSettingsPayload
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.services.assistant_router import ModelMode, execute_routed_chat
from services.core.hustler.services.format_recipe import build_format_recipe, instantiate_recipe
from services.core.hustler.services.short_critic import evaluate_short_draft
from services.core.hustler.services.template_audio_extractor import compute_audio_waveform_peaks
from services.core.hustler.services.template_render_prep import _parse_word_timings, _sync_slot_subtitles_to_ass
from services.core.hustler.services.visual_asset_resolver import resolve_slots_visuals
from services.core.hustler.services.web_researcher import ResearchPack, run_web_research
from services.core.hustler.storage.channels import Channel, ChannelRepository, ChannelTemplate
from services.core.hustler.storage.jobs import JobRepository, JobStateError, JobStatus

logger = structlog.get_logger()

_BEAT_TR: dict[str, str] = {
    "hook": "Kanca", "context": "Bağlam", "tension": "Gerilim",
    "proof": "Kanıt", "twist": "Kırılma", "payoff_loop": "Kapanış & Döngü",
}
_VISUAL_FALLBACK: dict[str, tuple[str, str, str]] = {
    "hook": ("zoom_in", "zoom", "Dramatic close-up vertical 9:16 key visual, high contrast lighting, sharp focus --ar 9:16"),
    "context": ("push_in", "cut", "Atmospheric wide vertical 9:16 establishing scene matching story setting, crisp detail --ar 9:16"),
    "tension": ("pulse", "whip", "Dynamic tense vertical 9:16 composition, moody shadows, dramatic angle --ar 9:16"),
    "proof": ("slow_zoom", "crossfade", "Clean vertical 9:16 visual evidence card scene, high clarity, studio lighting --ar 9:16"),
    "twist": ("zoom_out", "whip_left", "Striking unexpected reveal frame in vertical 9:16 composition, bold contrast --ar 9:16"),
    "payoff_loop": ("pull_out", "loop_seam", "Satisfying circular resolution vertical 9:16 shot linking back to opening --ar 9:16"),
}
_VALID_MOTIONS = frozenset({"none", "zoom_in", "zoom_out", "pulse", "push_in", "pull_out", "slow_zoom", "slide_left", "slide_right", "hud_scan", "hud_glow", "parallax"})
_VALID_TRANS = frozenset({"cut", "crossfade", "fade_black", "whip", "whip_left", "whip_right", "zoom", "pop", "slide_up", "loop_seam"})


@dataclass(frozen=True)
class ProduceSpec:
    channel_id: str
    prompt: str
    template_id: Optional[str] = None
    duration_sec: float = 0.0
    mode: Literal["balanced", "fast", "deep"] = "balanced"
    voice_id: Optional[str] = None
    generate_audio: bool = True


def _default_produce_recipe(duration_sec: float) -> dict[str, object]:
    tot = max(6.0, float(duration_sec or 30.0))
    scene_count = max(6, min(10, round(tot / 3.8)))
    if tot / scene_count > 5.0:
        scene_count = max(scene_count, int((tot + 4.99) // 5.0))
    mid = ("context", "tension", "proof", "twist")
    roles = ["hook"] + [mid[i % 4] for i in range(scene_count - 2)] + ["payoff_loop"]
    step = round(tot / scene_count, 2)
    slots: list[dict[str, object]] = []
    for idx, role in enumerate(roles):
        st = round(idx * step, 2)
        en = tot if idx == scene_count - 1 else round((idx + 1) * step, 2)
        mot, tr, _vp = _VISUAL_FALLBACK.get(role, _VISUAL_FALLBACK["context"])
        slots.append({"slot_id": f"slot_{idx + 1}", "start_sec": st, "end_sec": en, "motionEffect": mot, "transition": tr, "layout": "fullscreen"})
    return build_format_recipe(tot, slots, {"wpm": 150}, "")


def _select_recipe(templates: list[ChannelTemplate], preferred_id: Optional[str], duration_sec: float) -> tuple[dict[str, object], str]:
    chosen: Optional[ChannelTemplate] = next((t for t in templates if preferred_id and t.id == preferred_id), None)
    if chosen is None:
        return _default_produce_recipe(duration_sec or 30.0), ""
    dna = chosen.template_dna or {}
    raw_rec = dna.get("recipe")
    if isinstance(raw_rec, dict) and isinstance(raw_rec.get("rhythm"), dict):
        return {str(k): v for k, v in raw_rec.items()}, chosen.id
    return build_format_recipe(chosen.duration_sec, chosen.slots, dna, chosen.narration_script), chosen.id


async def create_initial_produce_template(
    repo: ChannelRepository, channel: Channel, templates: list[ChannelTemplate], spec: ProduceSpec,
) -> tuple[ChannelTemplate, dict[str, object]]:
    recipe, src_id = _select_recipe(templates, spec.template_id, spec.duration_sec)
    target_dur = spec.duration_sec if spec.duration_sec > 0 else None
    slots, sub_style = instantiate_recipe(recipe, target_duration_sec=target_dur)
    eff_dur = float(str(slots[-1]["end_sec"])) if slots else float(spec.duration_sec or 30.0)
    default_voice = (
        "nPczCjzI2devNBz1zQrb"
        if _resolve_env_key("ELEVENLABS_API_KEY")
        else ("gemini:Charon:documentary_deep" if _resolve_env_key("GEMINI_API_KEY") else "edge:tr-TR-AhmetNeural@documentary_deep")
    )
    voice_id = (spec.voice_id or "").strip() or default_voice
    tpl = await repo.create_template(
        channel_id=channel.id, title=spec.prompt.strip()[:64] or f"{channel.name} Yeni Kurgu",
        base_video_path="", duration_sec=eff_dur, slots=slots, narration_script=spec.prompt.strip(),
        voice_id=voice_id, mode="broll", subtitle_style=sub_style, has_original_audio=False,
        bgm_path="", template_dna={"recipe": recipe, "source_template_id": src_id, "produce_mode": spec.mode},
    )
    return tpl, recipe


async def _emit_step(
    job_repo: JobRepository, broker: EventBroker | None, job_id: str,
    channel_id: str, template_id: str, step: int, pct: int, label: str, summary: str,
    status: JobStatus = JobStatus.GENERATING,
) -> None:
    try:
        await job_repo.update(job_id, status, progress_pct=pct, current_step=f"{step}/5 • {label}", output_path=template_id)
    except JobStateError:
        return
    if broker:
        broker.broadcast("produce.progress", {
            "job_id": job_id, "channel_id": channel_id, "template_id": template_id,
            "step": step, "progress_pct": pct, "label": label, "summary": summary, "status": status.value,
        })


def _word_budget(recipe: dict[str, object], duration_sec: float) -> tuple[int, int]:
    pace = recipe.get("pace")
    raw_wpm = pace.get("wpm") if isinstance(pace, dict) else 150
    try:
        wpm = max(110, min(190, int(str(raw_wpm or 150))))
    except (TypeError, ValueError):
        wpm = 150
    return wpm, max(12, round(duration_sec * wpm / 60.0))


def _trim_words(text: str, max_words: int) -> str:
    words = text.split()
    return " ".join(words[:max_words]) if len(words) > max_words else text.strip()


def _deterministic_scenes(prompt: str, slots: list[dict[str, object]], research: ResearchPack, target_words: int) -> list[dict[str, object]]:
    n = max(1, len(slots))
    per_slot_cap = max(3, round((target_words * 1.1) / n))
    fact_idx = 0
    out: list[dict[str, object]] = []
    for idx, s in enumerate(slots):
        role = str(s.get("beat_role") or ("hook" if idx == 0 else ("payoff_loop" if idx == n - 1 else "context")))
        if role == "hook":
            txt = f"{prompt.strip()} neden herkesin sandığından farklı?"
        elif role == "payoff_loop":
            txt = f"Kısacası {prompt.strip().split()[0]} dengesini belirleyen asıl detay tam da bu."
        elif fact_idx < len(research.facts):
            txt = research.facts[fact_idx]
            fact_idx += 1
        elif role == "tension":
            txt = "Asıl kritik kırılma noktası tam bu aşamada ortaya çıkıyor."
        else:
            txt = f"{prompt.strip()} akışında ikinci belirleyici adım burada gizli."
        mot, tr, vp = _VISUAL_FALLBACK.get(role, _VISUAL_FALLBACK["context"])
        out.append({"subtitle": _trim_words(txt, per_slot_cap), "visual_prompt": f"{vp}, subject: {prompt[:48]}", "search_query": prompt.strip()[:60], "motionEffect": s.get("motionEffect") or mot, "transition": s.get("transition") or tr})
    return out


def _parse_llm_scenes(raw: str, slots: list[dict[str, object]], prompt: str, research: ResearchPack, target_words: int) -> list[dict[str, object]] | None:
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE | re.DOTALL).strip()
    m = re.search(r"\{.*\}", fenced, flags=re.DOTALL)
    if not m:
        return None
    try:
        parsed = json.loads(m.group(0))
    except Exception:
        return None
    items = parsed.get("scenes") if isinstance(parsed, dict) else None
    if not isinstance(items, list) or not items:
        return None
    fallback = _deterministic_scenes(prompt, slots, research, target_words)
    out: list[dict[str, object]] = []
    for idx, fb in enumerate(fallback):
        src = items[idx] if idx < len(items) and isinstance(items[idx], dict) else {}
        sub = str(src.get("subtitle") or fb["subtitle"]).strip()
        vp = str(src.get("visual_prompt") or fb["visual_prompt"]).strip()
        sq = str(src.get("search_query") or fb.get("search_query") or "").strip()
        out.append({
            "subtitle": sub,
            "visual_prompt": vp if "--ar 9:16" in vp else f"{vp} --ar 9:16",
            "search_query": sq,
            "motionEffect": str(src.get("motionEffect") or fb["motionEffect"]),
            "transition": str(src.get("transition") or fb["transition"]),
        })
    return out


async def _write_and_direct_scenes(
    prompt: str, niche_label: str, slots: list[dict[str, object]],
    research: ResearchPack, mode: Literal["balanced", "fast", "deep"], target_words: int, request: Request,
    critic_issues: list[str] | None = None,
) -> tuple[str, list[dict[str, object]]]:
    beat_desc = ", ".join(f"{i + 1}:{s.get('beat_role', 'context')}({round(float(str(s.get('end_sec', 1))) - float(str(s.get('start_sec', 0))), 1)}s)" for i, s in enumerate(slots))
    facts_txt = " | ".join(research.facts[:4]) if research.facts else "Genel konu bilgisi"
    critic_hint = f" Önceki Eleştirmen bulgularını düzelt: {'; '.join(critic_issues)}." if critic_issues else ""
    llm_prompt = (
        f"Konu: {prompt}. Niş: {niche_label}. Sahne sayısı: {len(slots)} ({beat_desc}). "
        f"Toplam seslendirme kelimesi hedefi: ~{target_words} kelime (maks {round(target_words * 1.2)}). Doğrulanmış bilgiler: {facts_txt}.{critic_hint} "
        'Yalnızca JSON döndür: {"scenes": [{"subtitle": "Türkçe kısa cümle", "search_query": "3-5 concrete English words for real footage search (NO camera jargon)", "visual_prompt": "9:16 vertical cinematic English prompt --ar 9:16", "motionEffect": "zoom_in", "transition": "cut"}]}'
    )
    route_mode: ModelMode = "fast" if mode == "fast" else ("deep" if mode == "deep" else "auto")
    raw_reply, _, _ = await execute_routed_chat(
        llm_prompt, route_mode, "detailed" if mode == "deep" else "concise", prompt,
        _resolve_env_key("GEMINI_API_KEY"), _resolve_env_key("GROQ_API_KEY"),
        lambda: "", llm=_resolve_chat_llm(request),
    )
    scenes = _parse_llm_scenes(raw_reply, slots, prompt, research, target_words) if raw_reply else None
    if scenes is None:
        scenes = _deterministic_scenes(prompt, slots, research, target_words)
    max_total = max(14, int(round(target_words * 1.25)))
    directed: list[dict[str, object]] = []
    used_words = 0
    for idx, s in enumerate(slots):
        sc = scenes[idx]
        role = str(s.get("beat_role") or "context")
        sub_words = str(sc["subtitle"]).split()
        rem = max(3, max_total - used_words)
        clean_sub = " ".join(sub_words[:rem])
        used_words += len(clean_sub.split())
        mot = str(sc["motionEffect"])
        tr = str(sc["transition"])
        directed.append({
            **s,
            "subtitle": clean_sub,
            "search_query": str(sc.get("search_query") or "").strip(),
            "prompt": str(sc["visual_prompt"]),
            "motionEffect": mot if mot in _VALID_MOTIONS else "zoom_in",
            "transition": tr if tr in _VALID_TRANS else "cut",
            "layout": s.get("layout") if s.get("layout") in {"fullscreen", "split_vertical", "center_overlay"} else "fullscreen",
            "directive": f"{_BEAT_TR.get(role, 'Sahne')} • {clean_sub[:42]}",
        })
    narration = " ".join(str(x["subtitle"]).strip() for x in directed if str(x["subtitle"]).strip())
    return narration, directed


_SUB_STYLE_ADAPTER = TypeAdapter(StudioSubtitleStyle)


def _to_studio_sub_style(raw: dict[str, object] | None) -> Optional[StudioSubtitleStyle]:
    if not raw:
        return None
    try:
        return _SUB_STYLE_ADAPTER.validate_python(raw)
    except Exception:
        return None


def _merge_warnings(dna: dict[str, object], extra: list[str]) -> None:
    if not extra:
        return
    raw_prev = dna.get("production_warnings")
    merged = [str(w) for w in raw_prev if str(w).strip()] if isinstance(raw_prev, list) else []
    for msg in extra:
        if msg and msg not in merged:
            merged.append(msg)
    dna["production_warnings"] = merged


async def _generate_audio_with_fallback(
    tpl_id: str, narration: str, primary_voice: str, sub_style: Optional[StudioSubtitleStyle], request: Request
) -> dict[str, object]:
    candidates = [(primary_voice or "").strip() or "edge:tr-TR-EmelNeural", "edge:tr-TR-AhmetNeural", "edge:tr-TR-EmelNeural"]
    if _resolve_env_key("GEMINI_API_KEY"):
        candidates.append("gemini:Kore")
    voices = list(dict.fromkeys(candidates))
    last_err = ""
    for vid in voices:
        try:
            res = await generate_audio(
                AudioRequest(
                    script_id=tpl_id,
                    text=narration,
                    voice_id=vid,
                    subtitle_style=sub_style,
                    voice_settings=ElevenLabsVoiceSettingsPayload(),
                ),
                request,
            )
            aud_path = str(res.get("audio_path") or "")
            if aud_path and Path(aud_path).is_file() and Path(aud_path).stat().st_size > 0:
                return res
            last_err = f"Boş ses dosyası ({vid})"
        except Exception as exc:
            last_err = str(exc)
            logger.warning("tts_fallback_attempt_failed", template_id=tpl_id, voice_id=vid, error=last_err)
    raise RuntimeError(last_err or "Tüm TTS sesleri başarısız oldu")


async def _run_audio_step(
    tpl: ChannelTemplate, narration: str, slots: list[dict[str, object]],
    dna: dict[str, object], repo: ChannelRepository, request: Request,
) -> tuple[str, list[dict[str, object]], dict[str, object], str]:
    from services.core.hustler.api.routes.channel_render import _scale_slots_to_duration, _sync_slot_texts_from_words

    sub_style = _to_studio_sub_style(tpl.subtitle_style)
    audio_res = await _generate_audio_with_fallback(tpl.id, narration, tpl.voice_id, sub_style, request)
    aud_path = str(audio_res.get("audio_path") or "")
    ass_path = str(audio_res.get("ass_path") or f"cache_audio/{tpl.id}.ass")
    dur = float(str(audio_res.get("duration_seconds") or tpl.duration_sec))
    wt = _parse_word_timings(audio_res.get("word_timings"))
    raw_cues = audio_res.get("subtitle_cues")
    cues = [dict(c) for c in raw_cues if isinstance(c, dict)] if isinstance(raw_cues, list) and raw_cues else build_template_cues(narration, dur)
    last_slot_end = float(str(slots[-1].get("end_sec") or tpl.duration_sec)) if slots else tpl.duration_sec
    scaled = _scale_slots_to_duration(slots, dur) if abs(dur - last_slot_end) >= 0.15 else slots
    new_slots = _sync_slot_texts_from_words(scaled, wt) if wt else scaled
    _sync_slot_subtitles_to_ass(new_slots, ass_path, dur, TemplateTtsRequest(subtitle_style=sub_style), has_real_alignment=bool(audio_res.get("has_real_alignment")), word_timings=wt, cues=cues)
    peaks = compute_audio_waveform_peaks(Path(aud_path), bars=64) if aud_path else []
    next_dna = {**dna, **({"waveform_peaks": peaks} if peaks else {})}
    await repo.update_template(tpl.channel_id, tpl.id, duration_sec=dur, slots=new_slots, narration_script=narration, subtitle_cues=cues, audio_path=aud_path, ass_path=ass_path, template_dna=next_dna)
    return aud_path, new_slots, next_dna, f"{round(dur, 1)}s ses ve kelime senkronu tamamlandı"


async def _critic_and_revise(
    channel_id: str, spec: ProduceSpec, niche_label: str, base_slots: list[dict[str, object]],
    recipe: dict[str, object], research: ResearchPack, target_words: int, pool_assets: list[object],
    narration: str, resolved_slots: list[dict[str, object]], visual_summary: dict[str, int],
    vis_warnings: list[str], request: Request,
) -> tuple[str, list[dict[str, object]], dict[str, int], dict[str, object]]:
    from services.core.hustler.storage.channels import ChannelMediaAsset

    assets = [a for a in pool_assets if isinstance(a, ChannelMediaAsset)]
    critic = evaluate_short_draft(resolved_slots, narration, recipe, research.facts, visual_summary, revision_count=0)
    raw_overall = critic.get("overall")
    overall = int(raw_overall) if isinstance(raw_overall, (int, float)) else 0
    if overall >= 85 or spec.mode == "fast":
        return narration, resolved_slots, visual_summary, critic
    raw_issues = critic.get("issues")
    issues = [str(x) for x in raw_issues] if isinstance(raw_issues, list) else []
    narration2, directed2 = await _write_and_direct_scenes(
        spec.prompt, niche_label, base_slots, research, spec.mode, target_words, request, critic_issues=issues
    )
    allow_ai_2 = not any("429" in w or "quota" in w.lower() or "resource_exhausted" in w.lower() or "too many requests" in w.lower() for w in vis_warnings)
    resolved2, summary2 = await resolve_slots_visuals(
        channel_id, directed2, assets, facts=research.facts, mode=spec.mode, allow_ai_images=allow_ai_2, warnings_out=vis_warnings, topic_hint=spec.prompt
    )
    critic2 = evaluate_short_draft(resolved2, narration2, recipe, research.facts, summary2, revision_count=1)
    raw_ov2 = critic2.get("overall")
    overall2 = int(raw_ov2) if isinstance(raw_ov2, (int, float)) else 0
    if overall2 >= overall:
        return narration2, resolved2, summary2, critic2
    return narration, resolved_slots, visual_summary, {**critic, "revision_count": 1}


async def _finalize_step5_audio_and_critic(
    tpl: ChannelTemplate, spec: ProduceSpec, narration: str, resolved_slots: list[dict[str, object]],
    recipe: dict[str, object], facts: list[str], visual_summary: dict[str, int],
    dna: dict[str, object], critic: dict[str, object], repo: ChannelRepository, request: Request,
) -> str:
    aud_path, final_slots, next_dna, fin_msg = "", resolved_slots, dna, "Ses atlandı; senaryo ve sahneler hazır"
    if spec.generate_audio and narration.strip():
        try:
            aud_path, final_slots, next_dna, fin_msg = await _run_audio_step(tpl, narration, resolved_slots, dna, repo, request)
        except Exception as tts_exc:
            _merge_warnings(next_dna, [f"Seslendirme atlandı: {str(tts_exc)[:160]}"])
            fin_msg = "Senaryo/sahneler hazır; ses uyarısı kaydedildi"
    aud_ok = bool(aud_path and Path(aud_path).is_file() and Path(aud_path).stat().st_size > 0)
    prev_rev = int(str(critic.get("revision_count") or 0))
    next_dna["critic"] = evaluate_short_draft(final_slots, narration, recipe, facts, visual_summary, revision_count=prev_rev, has_audio=aud_ok)
    await repo.update_template(tpl.channel_id, tpl.id, template_dna=next_dna)
    return fin_msg


async def run_autonomous_produce(
    job_id: str, tpl: ChannelTemplate, recipe: dict[str, object], channel: Channel, spec: ProduceSpec,
    repo: ChannelRepository, job_repo: JobRepository, request: Request,
    broker: EventBroker | None = None, running_jobs: dict[str, asyncio.Task[None]] | None = None,
) -> None:
    try:
        profile = await get_or_build_channel_profile(repo, channel, request, force_refresh=False)
        dna: dict[str, object] = dict(tpl.template_dna or {"recipe": recipe})
        await _emit_step(job_repo, broker, job_id, channel.id, tpl.id, 1, 15, "Brief & Reçete", f"{len(tpl.slots)} sahneli reçete hazırlandı")

        research = ResearchPack(summary="", facts=[], sources=[], provider="offline_fallback")
        if spec.mode != "fast":
            research = await run_web_research(spec.prompt, profile.niche_label, profile.audience)
        dna["research"] = research.to_dict()
        await repo.update_template(channel.id, tpl.id, template_dna=dna)
        res_msg = f"{len(research.sources)} kaynak doğrulandı" if research.sources else ("Hızlı mod: araştırma atlandı" if spec.mode == "fast" else "Çevrimdışı yedek bilgi")
        await _emit_step(job_repo, broker, job_id, channel.id, tpl.id, 2, 35, "Web Araştırma", res_msg)

        wpm, target_words = _word_budget(recipe, tpl.duration_sec)
        narration, directed_slots = await _write_and_direct_scenes(spec.prompt, profile.niche_label, tpl.slots, research, spec.mode, target_words, request)
        await _emit_step(job_repo, broker, job_id, channel.id, tpl.id, 3, 60, "Süre-Bütçeli Senarist", f"~{len(narration.split())} kelime ({wpm} WPM)")

        pool_assets = await repo.list_media_assets(channel.id)
        vis_warnings: list[str] = []
        resolved_slots, visual_summary = await resolve_slots_visuals(
            channel.id, directed_slots, pool_assets, facts=research.facts, mode=spec.mode, allow_ai_images=True, warnings_out=vis_warnings, topic_hint=spec.prompt
        )
        narration, resolved_slots, visual_summary, critic = await _critic_and_revise(
            channel.id, spec, profile.niche_label, tpl.slots, recipe, research, target_words,
            list(pool_assets), narration, resolved_slots, visual_summary, vis_warnings, request,
        )
        dna["visual_summary"] = visual_summary
        dna["critic"] = critic
        _merge_warnings(dna, vis_warnings)
        init_cues = build_template_cues(narration, tpl.duration_sec)
        await repo.update_template(channel.id, tpl.id, slots=resolved_slots, narration_script=narration, subtitle_cues=init_cues, template_dna=dna)
        c_score = critic.get("overall", 0)
        await _emit_step(job_repo, broker, job_id, channel.id, tpl.id, 4, 78, "Yönetmen", f"{len(resolved_slots)} sahne • {sum(visual_summary.values())} görsel • Eleştirmen {c_score}/100")

        await _emit_step(job_repo, broker, job_id, channel.id, tpl.id, 5, 95, "Ses & Hizalama", "Seslendirme ve kelime senkronu başlatıldı")
        fin_msg = await _finalize_step5_audio_and_critic(
            tpl, spec, narration, resolved_slots, recipe, research.facts, visual_summary, dna, critic, repo, request
        )
        await _emit_step(job_repo, broker, job_id, channel.id, tpl.id, 5, 100, "Ses & Hizalama", fin_msg, status=JobStatus.COMPLETED)
    except asyncio.CancelledError:
        try:
            await job_repo.update(job_id, JobStatus.CANCELLED, current_step="İptal edildi")
        except JobStateError:
            pass
        raise
    except Exception as exc:
        logger.warning("autonomous_produce_failed", job_id=job_id, error=str(exc))
        try:
            await job_repo.update(job_id, JobStatus.FAILED, current_step="Hata", error_message=str(exc)[:300])
        except JobStateError:
            pass
        if broker:
            broker.broadcast("produce.progress", {"job_id": job_id, "channel_id": channel.id, "template_id": tpl.id, "step": 0, "progress_pct": 0, "label": "Hata", "summary": str(exc)[:200], "status": "FAILED"})
    finally:
        if running_jobs is not None:
            running_jobs.pop(job_id, None)
