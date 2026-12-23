"""Splitting money without losing cents."""


def split(amount, weights):
    """Divide an amount across weights so the parts add back to it to the cent (largest remainder).
    Equal remainders go to the first key in sorted order, so the result never depends on dict order."""
    cents = round(amount * 100)
    total = sum(weights.values())
    raw = {k: cents * w / total for k, w in weights.items() if w > 0}
    out = {k: int(v) for k, v in raw.items()}
    left = cents - sum(out.values())
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), str(k)))[:left]:
        out[k] += 1
    return {k: v / 100 for k, v in out.items() if v}
