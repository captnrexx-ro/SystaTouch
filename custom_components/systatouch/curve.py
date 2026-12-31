"""One explicitly confirmed, bounded heating circuit adjustment."""

import re
from dataclasses import dataclass
from decimal import Decimal

# Local scope for this Compact C installation, not controller limits.
LIMITS = {
    "base_temp": (30, 40, 1),
    "slope": (1, 1.6, 0.1),
    "heating_limit_temp": (16, 23, 1),
    "reduced_limit_temp": (6, 15, 1),
    "preheat": (60, 180, 10),
}


def number(value):
    raw = str(value).strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,3}(?:[.][0-9])?", raw):
        raise ValueError
    return Decimal(raw)


@dataclass(frozen=True)
class Change:
    field: str
    old: float
    target: float

    def __post_init__(self):
        if self.field not in LIMITS:
            raise ValueError
        low, high, delta = map(number, LIMITS[self.field])
        old, new = number(self.old), number(self.target)
        if not (
            low <= old <= high and low <= new <= high and 0 < abs(new - old) <= delta
        ):
            raise ValueError
        if self.field != "slope" and (old % 1 or new % 1):
            raise ValueError
        object.__setattr__(self, "old", float(old))
        object.__setattr__(self, "target", float(new))
