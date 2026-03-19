from __future__ import annotations

from pathlib import Path

from backend.services.ibge_repository import IBGERepository


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parents[2]
    data_path = base_dir / "data" / "municipios_ibge.json"

    repository = IBGERepository(data_path=data_path)
    repository.load()

    print(f"Base do IBGE atualizada em: {data_path}")
