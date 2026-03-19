from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pandas as pd
import requests


def create_input_file(path: Path) -> None:
    rows = [
        "SÃO PAULO-SP",
        "sao paulo sp",
        "Sao paolo-SP",
        "sãopaulo-sp",
        "JuazeirodoNorte-CE",
        "Juazeiro do Norte - CE",
        "Cidade Inexistente-CE",
        "Belohorizonte-MG",
    ]
    pd.DataFrame({"cidade": rows}).to_excel(path, index=False)


def wait_health(base_url: str, timeout_seconds: int = 60) -> None:
    started = time.time()
    while time.time() - started < timeout_seconds:
        try:
            response = requests.get(f"{base_url}/api/health", timeout=5)
            if response.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(1)
    raise TimeoutError("API nao respondeu ao healthcheck dentro do tempo esperado")


def run_smoke_test() -> None:
    root = Path(__file__).resolve().parents[2]
    input_file = root / "examples" / "teste_cidades.xlsx"
    output_file = root / "examples" / "teste_resultado.xlsx"

    create_input_file(input_file)

    command = [
        str(root / ".venv" / "Scripts" / "python.exe"),
        "-m",
        "uvicorn",
        "backend.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8010",
    ]

    process = subprocess.Popen(
        command,
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        base_url = "http://127.0.0.1:8010"
        wait_health(base_url)

        with input_file.open("rb") as file:
            response = requests.post(
                f"{base_url}/api/process",
                files={"file": (input_file.name, file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                timeout=120,
            )
        response.raise_for_status()
        job_id = response.json()["job_id"]

        stats = {}
        for _ in range(180):
            job_response = requests.get(f"{base_url}/api/jobs/{job_id}", timeout=20)
            job_response.raise_for_status()
            payload = job_response.json()

            if payload["status"] == "completed":
                stats = payload.get("stats", {})
                break
            if payload["status"] == "failed":
                raise RuntimeError(payload.get("error") or "Processamento falhou")

            time.sleep(1)
        else:
            raise TimeoutError("Processamento nao finalizou dentro do tempo esperado")

        download = requests.get(f"{base_url}/api/jobs/{job_id}/download", timeout=120)
        download.raise_for_status()
        output_file.write_bytes(download.content)

        df_valid = pd.read_excel(output_file, sheet_name="cidades_validas")
        print("SMOKE TEST: OK")
        print(f"Arquivo entrada: {input_file}")
        print(f"Arquivo saida:   {output_file}")
        print(f"Stats: {stats}")
        print("Primeiras cidades validas:")
        print(df_valid.head(10).to_string(index=False))
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == "__main__":
    run_smoke_test()
