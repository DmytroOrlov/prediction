"""Зафиксированные входы синтетического S6. Вычислять после заморозки."""
from hashlib import sha256


def reserved_inputs():
    raw = sha256(b"Predictions/X-007/holdout/1").digest()
    return dict(days=6, quota=7 + raw[0] % 3, stop=(2, 4),
                requests=(5 + raw[1] % 2, 6 + raw[2] % 2),
                stocks=(3 + raw[3] % 4, 2 + raw[4] % 4),
                delays=(2, 1), norms=(2, 3), demand=(3, 3),
                packs=(3, 1 + raw[5] % 2))
