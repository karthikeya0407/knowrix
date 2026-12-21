"""What an answer cost, from its token usage and the configured prices (TD-083).

Prices are US dollars per million tokens (`KNOWRIX_LLM_PRICES`). Prompt-cache reads and writes
are priced separately; when a price list gives no cache prices, the usual ratios are used
(reads 0.1 × input, writes 1.25 × input for the 5-minute cache). Unknown models cost `None`
rather than a guess.
"""

from collections.abc import Mapping
from decimal import Decimal

from app.generation.providers import Usage

MILLION = Decimal(1_000_000)


def answer_cost(
    model: str, usage: Usage, prices: Mapping[str, Mapping[str, float]]
) -> Decimal | None:
    price = prices.get(model)
    if price is None or "input" not in price or "output" not in price:
        return None
    input_price = Decimal(str(price["input"]))
    output_price = Decimal(str(price["output"]))
    cache_read = Decimal(str(price.get("cache_read", price["input"] * 0.1)))
    cache_write = Decimal(str(price.get("cache_write", price["input"] * 1.25)))
    total = (
        usage.input_tokens * input_price
        + usage.output_tokens * output_price
        + usage.cache_read_tokens * cache_read
        + usage.cache_write_tokens * cache_write
    ) / MILLION
    return total.quantize(Decimal("0.000001"))
