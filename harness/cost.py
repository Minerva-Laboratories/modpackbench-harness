"""What a run would have cost at the public API prices. A run on a subscription is not billed this way: the figure is there to
compare models. The prices are kept here with their date, so an old run keeps a cost that can be explained.
"""
PRICES_DATE = "2026-12-25"
PRICES_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
# US dollars per million tokens: input, cache write kept 5 minutes, cache write kept 1 hour, cache read, output.
# Haiku 5.5 is not here: its price depends on the length of each prompt, which the totals of a run do not tell.
PRICES = {
    "claude-fable-5-2": (8, 10, 16, 0.20, 40),
    "claude-opus-5-6": (4, 5, 8, 0.20, 20),
    "claude-opus-5-5": (4, 5, 8, 0.20, 20),
    "claude-opus-5": (5, 6.25, 10, 0.50, 25),
    "claude-sonnet-5-6": (2, 2.50, 4, 0.10, 10),
    "claude-sonnet-5-5": (2, 2.50, 4, 0.10, 10),
    "claude-sonnet-5": (2, 2.50, 4, 0.20, 10),
}
PARTS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")


def hour_share(events):
    """The part of the cache writes kept for 1 hour, from the usage in the transcript. None if it does not say."""
    short = long = 0
    for event in events:
        if event.get("type") == "assistant":
            kinds = (event["message"].get("usage") or {}).get("cache_creation") or {}
            short += kinds.get("ephemeral_5m_input_tokens") or 0
            long += kinds.get("ephemeral_1h_input_tokens") or 0
    return long / (short + long) if short + long else None


def cost_parts(model, tokens, share):
    """Dollars for each of PARTS, or None when the model has no price here or the kind of cache write is not known."""
    if model not in PRICES or (share is None and tokens["cache_write"]):
        return None
    long = tokens["cache_write"] * (share or 0)
    amounts = (tokens["input"], tokens["cache_write"] - long, long, tokens["cache_read"], tokens["output"])
    return {name: n * price / 1e6 for name, n, price in zip(PARTS, amounts, PRICES[model])}


def cost(model, tokens, share):
    parts = cost_parts(model, tokens, share)
    return None if parts is None else sum(parts.values())


def cost_at(new_tokens, points):
    """Dollars when the run had used new_tokens, on the line between the two nearest of points: sorted (new tokens, dollars)."""
    before = (0, 0.0)
    for point in points:
        if point[0] >= new_tokens:
            width = point[0] - before[0]
            return before[1] + (point[1] - before[1]) * ((new_tokens - before[0]) / width if width else 1)
        before = point
    return before[1]
