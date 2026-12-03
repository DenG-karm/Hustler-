from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from pydantic.dataclasses import dataclass

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_schemas import get_channel_repo
from services.core.hustler.services.format_recipe import build_format_recipe, instantiate_recipe

router = APIRouter(dependencies=[Depends(verify_token)])


@dataclass
class RecipeInstantiateRequest:
    title: Optional[str] = None
    target_duration_sec: Optional[float] = None


@router.post("/channels/{channel_id}/templates/{template_id}/instantiate")
async def instantiate_template_recipe(
    channel_id: str,
    template_id: str,
    request: Request,
    payload: Optional[RecipeInstantiateRequest] = Body(default=None),
) -> dict[str, object]:
    """Kayıtlı şablonun FormatRecipe yapısından kaynak videoya dokunmadan yeni boş kurgu başlatır."""
    repo = get_channel_repo(request)
    source = await repo.get_template(channel_id, template_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kaynak format bulunamadı")

    req = payload or RecipeInstantiateRequest()
    dna = source.template_dna or {}
    raw_recipe = dna.get("recipe")
    if isinstance(raw_recipe, dict) and isinstance(raw_recipe.get("rhythm"), dict):
        recipe = {str(k): v for k, v in raw_recipe.items()}
    else:
        recipe = build_format_recipe(source.duration_sec, source.slots, dna, source.narration_script)

    slots, sub_style = instantiate_recipe(recipe, target_duration_sec=req.target_duration_sec)
    eff_dur = float(str(slots[-1]["end_sec"])) if slots else float(req.target_duration_sec or source.duration_sec or 18.0)
    next_title = (req.title or "").strip() or f"{source.title} — Yeni Video"

    created = await repo.create_template(
        channel_id=channel_id,
        title=next_title,
        base_video_path="",
        duration_sec=eff_dur,
        slots=slots,
        narration_script="",
        voice_id=source.voice_id,
        mode="broll",
        subtitle_style=sub_style,
        has_original_audio=False,
        bgm_path="",
        template_dna={"recipe": recipe, "source_template_id": template_id},
    )
    return {"template": created.to_dict(), "recipe": recipe, "source_template_id": template_id}
