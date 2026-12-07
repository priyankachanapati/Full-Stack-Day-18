"""Estimated model cost. Prices live in pricing.json (or the file named by LLM_PRICING_FILE) with
their
source and date, so the assumption behind every cost number is written down in one place."""

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_FILE = Path(__file__).with_name("pricing.json")


@dataclass(frozen=True)
class Price:
    input: float  # USD per 1M input tokens
    output: float  # USD per 1M output tokens


@lru_cache
def table() -> dict:
    return json.loads(Path(os.getenv("LLM_PRICING_FILE") or DEFAULT_FILE).read_text())


def price(model: str) -> Price | None:
    entry = table()["models"].get(model)
    return Price(float(entry["input"]), float(entry["output"])) if entry else None


def estimate(model: str, input_tokens: int, output_tokens: int) -> float:
    """USD; 0.0 for a model without a price (reported as `priced: false`)."""
    p = price(model)
    if p is None:
        return 0.0
    # rounded to 1e-10 USD: removes float noise (0.00016673000000000002) in spans and logs
    return round((input_tokens * p.input + output_tokens * p.output) / 1_000_000, 10)
