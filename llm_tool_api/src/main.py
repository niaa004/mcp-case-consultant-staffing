import os
import logging
from typing import List, Dict, Any, Optional

import httpx
from fastapi import FastAPI, Query, HTTPException
from pydantic import BaseModel

# Logging (simple, readable in Docker logs)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("llm_tool_api")

app = FastAPI(title="llm-verktøy-api")

CONSULTANT_API_BASE_URL = os.getenv("CONSULTANT_API_BASE_URL", "http://consultant_api:8000").rstrip("/")

USE_LLM_SUMMARY = os.getenv("USE_LLM_SUMMARY", "false").lower() == "true"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")


class SummaryResponse(BaseModel):
    sammendrag: str


def availability_percent(load_percent: int) -> int:
    # tilgjengelighet = 100 - belastning_prosent, clamp 0..100
    return max(0, min(100, 100 - load_percent))


async def llm_summary_via_openrouter(required_skill: str, min_avail: int, matches: List[Dict[str, Any]]) -> str:
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY is not set (but USE_LLM_SUMMARY=true)")

    people_lines = "\n".join(
        [f"- {m['navn']}: {m['tilgjengelighet']}% tilgjengelighet" for m in matches]
    )

    prompt = (
        "Du er en intern assistent for staffing.\n"
        "Skriv ett kort sammendrag på norsk i samme stil som eksempelet.\n"
        "Ikke finn på nye data.\n\n"
        f"Krav: minst {min_avail}% tilgjengelighet og ferdighet '{required_skill}'.\n"
        f"Konsulenter:\n{people_lines}\n\n"
        "Svar kun med selve sammendragsteksten."
    )

    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(url, headers=headers, json=payload)
        r.raise_for_status()
        data = r.json()

    return data["choices"][0]["message"]["content"].strip()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/tilgjengelige-konsulenter/sammendrag", response_model=SummaryResponse)
async def tilgjengelige_konsulenter_sammendrag(
    min_tilgjengelighet_prosent: int = Query(..., ge=0, le=100),
    påkrevd_ferdighet: Optional[str] = Query(None, min_length=1),
    paakrevd_ferdighet: Optional[str] = Query(None, min_length=1),
) -> SummaryResponse:
    required_skill_raw = påkrevd_ferdighet or paakrevd_ferdighet
    if not required_skill_raw:
        raise HTTPException(
            status_code=422,
            detail="Missing required query parameter: påkrevd_ferdighet (or paakrevd_ferdighet).",
        )

    skill = required_skill_raw.strip().lower()

    logger.info(
        "Request: min_tilgjengelighet_prosent=%s, required_skill=%s, USE_LLM_SUMMARY=%s",
        min_tilgjengelighet_prosent,
        required_skill_raw,
        USE_LLM_SUMMARY,
    )

    # 1) Fetch from consultant_api
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            url = f"{CONSULTANT_API_BASE_URL}/konsulenter"
            logger.info("Fetching consultants from %s", url)
            r = await client.get(url)
            r.raise_for_status()
            consultants: List[Dict[str, Any]] = r.json()
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Could not reach consultant_api: {e}") from e
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"consultant_api error: {e.response.status_code}") from e
    except ValueError as e:
        raise HTTPException(status_code=502, detail="Invalid JSON from consultant_api") from e

    # 2) Filter
    matches: List[Dict[str, Any]] = []
    for c in consultants:
        ferdigheter = [str(s).lower() for s in (c.get("ferdigheter") or [])]

        try:
            load = int(c.get("belastning_prosent", 100))
        except (TypeError, ValueError):
            load = 100

        avail = availability_percent(load)

        if avail >= min_tilgjengelighet_prosent and skill in ferdigheter:
            matches.append({"navn": c.get("navn", "Ukjent"), "tilgjengelighet": avail})

    logger.info("Filtering result: %d matches", len(matches))

    # 3) If 0 matches
    if not matches:
        return SummaryResponse(
            sammendrag=(
                f"Fant 0 konsulenter med minst {min_tilgjengelighet_prosent}% tilgjengelighet "
                f"og ferdigheten '{required_skill_raw}'."
            )
        )

    # Sort by availability desc
    matches.sort(key=lambda x: x["tilgjengelighet"], reverse=True)

    # Deterministic summary (default / fallback)
    deterministic_lines = [
        f"Fant {len(matches)} konsulenter med minst {min_tilgjengelighet_prosent}% tilgjengelighet "
        f"og ferdigheten '{required_skill_raw}'."
    ]
    for m in matches:
        deterministic_lines.append(f"{m['navn']} har {m['tilgjengelighet']}% tilgjengelighet.")
    deterministic_summary = " ".join(deterministic_lines)

    # Optional LLM summary with safe fallback
    if USE_LLM_SUMMARY:
        logger.info("LLM enabled → calling OpenRouter (model=%s)", OPENROUTER_MODEL)
        try:
            llm_text = await llm_summary_via_openrouter(required_skill_raw, min_tilgjengelighet_prosent, matches)
            logger.info("OpenRouter summary generated successfully")
            return SummaryResponse(sammendrag=llm_text)
        except Exception as e:
            logger.warning("OpenRouter failed (%s). Falling back to deterministic summary.", e)
            return SummaryResponse(sammendrag=deterministic_summary)

    return SummaryResponse(sammendrag=deterministic_summary)