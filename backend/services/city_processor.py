from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .ibge_repository import IBGERepository, UF_CODES


@dataclass
class ProcessResult:
    valid_cities: list[str]
    corrected_rows: list[dict[str, str]]
    removed_rows: list[dict[str, str]]
    stats: dict[str, int]


def split_city_uf(raw_value: str) -> tuple[str, str] | None:
    text = str(raw_value or "").strip()
    if not text:
        return None

    text = re.sub(r"\s+", " ", text)
    text = text.replace("_", " ").replace("/", " ")

    match = re.match(r"^(.*?)[\s\-]*([A-Za-z]{2})$", text)
    if not match:
        return None

    city = match.group(1).strip(" -")
    uf = match.group(2).upper()

    if not city or uf not in UF_CODES:
        return None

    return city, uf


class CityProcessor:
    def __init__(self, repository: IBGERepository):
        self.repository = repository

    def process(
        self,
        values: list[str],
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> ProcessResult:
        seen: set[str] = set()
        valid: list[str] = []
        corrected_rows: list[dict[str, str]] = []
        removed_rows: list[dict[str, str]] = []

        duplicates = 0
        corrected = 0
        total = len(values)

        for idx, raw in enumerate(values):
            original = str(raw or "").strip()

            if progress_callback and (idx % 400 == 0 or idx == total - 1):
                progress_callback(idx + 1, total)

            if not original:
                removed_rows.append({"entrada": "", "motivo": "Linha vazia"})
                continue

            parsed = split_city_uf(original)
            if not parsed:
                removed_rows.append({"entrada": original, "motivo": "Formato invalido (esperado Cidade-UF)"})
                continue

            city_raw, uf = parsed
            matched_city, score = self.repository.find_best_city(uf, city_raw)
            if not matched_city:
                removed_rows.append({
                    "entrada": original,
                    "motivo": "Municipio nao encontrado na base oficial do IBGE",
                })
                continue

            standardized = f"{matched_city}-{uf}"

            if standardized in seen:
                duplicates += 1
                removed_rows.append({
                    "entrada": original,
                    "motivo": "Duplicada apos padronizacao",
                })
                continue

            seen.add(standardized)
            valid.append(standardized)

            if original.lower() != standardized.lower() or (score is not None and score < 100):
                corrected += 1
                corrected_rows.append({
                    "entrada_original": original,
                    "cidade_corrigida": standardized,
                })

        stats = {
            "total_linhas": total,
            "validas": len(valid),
            "corrigidas": corrected,
            "removidas": len(removed_rows),
            "duplicadas": duplicates,
        }

        return ProcessResult(
            valid_cities=valid,
            corrected_rows=corrected_rows,
            removed_rows=removed_rows,
            stats=stats,
        )
