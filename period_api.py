"""Optional REST entry point for the n8n workflow."""

from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from i18n import set_lang
from period_metrics import InvalidCSV, MAX_BYTES, compare_pair

app = FastAPI(title="AdProfit Period Comparison")


@app.post("/v1/compare")
def compare_uploads(
    previous: Annotated[UploadFile, File()],
    current: Annotated[UploadFile, File()],
    currency: Annotated[str, Form(pattern=r"^[A-Z]{3}$")] = "USD",
    lang: Annotated[Literal["uk", "en"], Form()] = "uk",
):
    set_lang(lang)
    try:
        return compare_pair(previous.file.read(MAX_BYTES + 1), current.file.read(MAX_BYTES + 1), currency)
    except InvalidCSV as exc:
        raise HTTPException(422, detail={**exc.details, "message": str(exc)}) from exc
