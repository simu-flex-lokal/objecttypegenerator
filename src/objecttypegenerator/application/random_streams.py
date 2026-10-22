"""Independent, reproducible random streams per run step and Gemeinde.

Each stream is seeded from (base seed, step name, AGS). Adding a step or a technology therefore does not
change the draws of the others, and a Gemeinde's results do not depend on which other Gemeinden are
processed in the same run.
"""

import zlib
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RandomStreams:
    seed: int
    ags: str

    def for_step(self, step: str) -> np.random.Generator:
        entropy = [self.seed, zlib.crc32(step.encode("utf-8")), int(self.ags)]
        return np.random.default_rng(np.random.SeedSequence(entropy))
