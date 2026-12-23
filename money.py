"""Splitting money without losing cents."""


def split(amount, weights):
    """Divide an amount across weights so the parts add back to it to the cent (largest remainder).
    Equal remainders go to the first key in sorted order, so the result never depends on dict order.
    A negative amount (a platform credit) is divided like the same positive one. Weights at or below 0 get nothing."""
    sign, cents = (-1 if amount < 0 else 1), round(abs(amount) * 100)
    total = sum(w for w in weights.values() if w > 0)
    raw = {k: cents * w / total for k, w in weights.items() if w > 0}
    out = {k: int(v) for k, v in raw.items()}
    left = cents - sum(out.values())
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), str(k)))[:left]:
        out[k] += 1
    return {k: sign * v / 100 for k, v in out.items() if v}
