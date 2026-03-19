from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests
from rapidfuzz import fuzz, process
from unidecode import unidecode

IBGE_API_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
UF_CODES = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT",
    "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO",
    "RR", "SC", "SP", "SE", "TO",
}


def normalize_for_match(text: str) -> str:
    normalized = unidecode(str(text or "")).lower()
    chars = [ch if ch.isalpha() else " " for ch in normalized]
    return " ".join("".join(chars).split())


def compact_key(text: str) -> str:
    return normalize_for_match(text).replace(" ", "")


class IBGERepository:
    def __init__(self, data_path: Path):
        self.data_path = data_path
        self.uf_to_cities: dict[str, list[str]] = {}
        self._exact_index: dict[str, dict[str, str]] = {}
        self._compact_index: dict[str, dict[str, str]] = {}
        self._compact_choices: dict[str, list[str]] = {}

    def load(self) -> None:
        municipalities = self._load_or_fetch_data()
        uf_to_cities: dict[str, list[str]] = {uf: [] for uf in UF_CODES}

        for item in municipalities:
            uf = item.get("uf")
            city_name = item.get("nome")
            if not uf or not city_name or uf not in UF_CODES:
                continue
            uf_to_cities[uf].append(city_name)

        for uf, cities in uf_to_cities.items():
            unique_cities = sorted(set(cities))
            self.uf_to_cities[uf] = unique_cities

            exact_map = {normalize_for_match(name): name for name in unique_cities}
            compact_map = {compact_key(name): name for name in unique_cities}

            self._exact_index[uf] = exact_map
            self._compact_index[uf] = compact_map
            self._compact_choices[uf] = list(compact_map.keys())

    def find_best_city(self, uf: str, raw_city: str, fuzzy_cutoff: int = 88) -> tuple[str | None, int | None]:
        uf = uf.upper()
        if uf not in self.uf_to_cities:
            return None, None

        city_norm = normalize_for_match(raw_city)
        city_compact = compact_key(raw_city)

        exact_hit = self._exact_index[uf].get(city_norm)
        if exact_hit:
            return exact_hit, 100

        compact_hit = self._compact_index[uf].get(city_compact)
        if compact_hit:
            return compact_hit, 99

        if not city_compact:
            return None, None

        fuzzy_hit = process.extractOne(
            city_compact,
            self._compact_choices[uf],
            scorer=fuzz.ratio,
            score_cutoff=fuzzy_cutoff,
        )

        if not fuzzy_hit:
            return None, None

        match_key, score, _ = fuzzy_hit
        return self._compact_index[uf].get(match_key), int(score)

    def _load_or_fetch_data(self) -> list[dict[str, Any]]:
        if self.data_path.exists() and self.data_path.stat().st_size > 0:
            with self.data_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
                if isinstance(data, list) and data:
                    return data

        response = requests.get(IBGE_API_URL, timeout=60)
        response.raise_for_status()
        payload = response.json()

        simplified: list[dict[str, Any]] = []
        for city in payload:
            microrregiao = city.get("microrregiao") or {}
            mesorregiao = microrregiao.get("mesorregiao") or {}
            uf_info = mesorregiao.get("UF") or {}

            uf = uf_info.get("sigla")
            nome = city.get("nome")
            if uf and nome:
                simplified.append({"nome": nome, "uf": uf})

        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        with self.data_path.open("w", encoding="utf-8") as file:
            json.dump(simplified, file, ensure_ascii=False)

        return simplified
