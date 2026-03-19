from __future__ import annotations

import io
import threading
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.services.city_processor import CityProcessor
from backend.services.ibge_repository import IBGERepository

BASE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BASE_DIR / "frontend"
IBGE_DATA_PATH = BASE_DIR / "data" / "municipios_ibge.json"

app = FastAPI(title="Tratador de Cidades IBGE", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


class JobStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def create(self, filename: str) -> str:
        job_id = str(uuid.uuid4())
        with self._lock:
            self._jobs[job_id] = {
                "id": job_id,
                "filename": filename,
                "status": "queued",
                "progress": 0,
                "message": "Arquivo recebido",
                "stats": {},
                "output": None,
                "error": None,
            }
        return job_id

    def update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None


jobs = JobStore()
repository = IBGERepository(data_path=IBGE_DATA_PATH)
repository.load()
processor = CityProcessor(repository=repository)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/styles.css")
def styles() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "styles.css", media_type="text/css")


@app.get("/app.js")
def app_js() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "app.js", media_type="application/javascript")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/process")
async def process_file(background_tasks: BackgroundTasks, file: UploadFile = File(...)) -> dict[str, str]:
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Envie um arquivo .xlsx")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Arquivo vazio")

    job_id = jobs.create(file.filename)
    background_tasks.add_task(_run_processing_job, job_id, content)
    jobs.update(job_id, status="processing", progress=1, message="Iniciando processamento")

    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str) -> dict[str, Any]:
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job nao encontrado")

    return {
        "id": job["id"],
        "status": job["status"],
        "progress": job["progress"],
        "message": job["message"],
        "stats": job["stats"],
        "error": job["error"],
        "download_ready": bool(job["output"]) and job["status"] == "completed",
    }


@app.get("/api/jobs/{job_id}/download")
def download_result(job_id: str) -> StreamingResponse:
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job nao encontrado")

    if job["status"] != "completed" or not job["output"]:
        raise HTTPException(status_code=400, detail="Arquivo ainda nao esta pronto")

    output_name = f"tratado_{job_id[:8]}.xlsx"
    stream = io.BytesIO(job["output"])
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={output_name}"},
    )


def _pick_city_column(df: pd.DataFrame) -> str:
    for col in df.columns:
        col_text = str(col).strip().lower()
        if "cidade" in col_text or "municipio" in col_text:
            return col
    return df.columns[0]


def _run_processing_job(job_id: str, content: bytes) -> None:
    try:
        jobs.update(job_id, progress=10, message="Lendo arquivo Excel")
        dataframe = pd.read_excel(io.BytesIO(content), engine="openpyxl")

        if dataframe.empty or len(dataframe.columns) == 0:
            raise ValueError("Arquivo sem dados")

        jobs.update(job_id, progress=25, message="Identificando coluna de cidades")
        city_col = _pick_city_column(dataframe)
        values = dataframe[city_col].fillna("").astype(str).tolist()

        def on_progress(done: int, total: int) -> None:
            if total <= 0:
                return
            base = 35
            span = 50
            progress = base + int((done / total) * span)
            jobs.update(job_id, progress=min(progress, 85), message="Tratando e validando cidades")

        result = processor.process(values=values, progress_callback=on_progress)

        jobs.update(job_id, progress=90, message="Gerando arquivo de saida")
        output_bytes = _build_output_workbook(result)

        jobs.update(
            job_id,
            status="completed",
            progress=100,
            message="Processamento finalizado",
            stats=result.stats,
            output=output_bytes,
        )
    except Exception as exc:  # pylint: disable=broad-except
        jobs.update(
            job_id,
            status="failed",
            message="Falha no processamento",
            error=str(exc),
            progress=100,
        )


def _build_output_workbook(result) -> bytes:
    buffer = io.BytesIO()

    df_valid = pd.DataFrame({"cidade": result.valid_cities})
    df_corrected = pd.DataFrame(result.corrected_rows or [{"entrada_original": "", "cidade_corrigida": ""}])
    df_removed = pd.DataFrame(result.removed_rows or [{"entrada": "", "motivo": ""}])

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_valid.to_excel(writer, index=False, sheet_name="cidades_validas")
        df_corrected.to_excel(writer, index=False, sheet_name="cidades_corrigidas")
        df_removed.to_excel(writer, index=False, sheet_name="cidades_removidas")

    return buffer.getvalue()
