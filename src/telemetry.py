# import time
# from dataclasses import dataclass, field


# @dataclass
# class StageTimer:
#     """Tracks stage-wise durations in milliseconds for a single request."""

#     _start_total: float = field(default_factory=time.perf_counter)
#     _stage_starts: dict[str, float] = field(default_factory=dict)
#     durations_ms: dict[str, int] = field(
#         default_factory=lambda: {
#             "embed_ms": 0,
#             "retrieval_ms": 0,
#             "llm_ms": 0,
#         }
#     )

#     def start(self, stage: str) -> None:
#         self._stage_starts[stage] = time.perf_counter()

#     def stop(self, stage: str) -> int:
#         started = self._stage_starts.pop(stage, None)
#         if started is None:
#             return 0
#         elapsed = int(round((time.perf_counter() - started) * 1000))
#         self.durations_ms[stage] = self.durations_ms.get(stage, 0) + elapsed
#         return elapsed

#     def to_dict(self) -> dict[str, int]:
#         total_ms = int(round((time.perf_counter() - self._start_total) * 1000))
#         return {
#             "embed_ms": self.durations_ms.get("embed_ms", 0),
#             "retrieval_ms": self.durations_ms.get("retrieval_ms", 0),
#             "llm_ms": self.durations_ms.get("llm_ms", 0),
#             "latency_ms": total_ms,
#         }






import time
from dataclasses import dataclass, field


@dataclass
class StageTimer:
    """Tracks stage-wise durations in milliseconds for a single request."""

    _start_total: float = field(default_factory=time.perf_counter)
    _stage_starts: dict[str, float] = field(default_factory=dict)
    durations_ms: dict[str, int] = field(
        default_factory=lambda: {
            "embed_ms": 0,
            "retrieval_ms": 0,
            "llm_ms": 0,
        }
    )

    def start(self, stage: str) -> None:
        self._stage_starts[stage] = time.perf_counter()

    def stop(self, stage: str) -> int:
        started = self._stage_starts.pop(stage, None)
        if started is None:
            return 0
        elapsed = int(round((time.perf_counter() - started) * 1000))
        key = stage if stage.endswith("_ms") else f"{stage}_ms"
        self.durations_ms[key] = self.durations_ms.get(key, 0) + elapsed
        return elapsed

    def to_dict(self) -> dict[str, int]:
        now = time.perf_counter()
        active_stages = dict(self._stage_starts)
        for stage, started in active_stages.items():
            elapsed = int(round((now - started) * 1000))
            key = stage if stage.endswith("_ms") else f"{stage}_ms"
            self.durations_ms[key] = self.durations_ms.get(key, 0) + elapsed
            self._stage_starts.pop(stage, None)

        total_ms = int(round((now - self._start_total) * 1000))
        return {
            "embed_ms": self.durations_ms.get("embed_ms", 0),
            "retrieval_ms": self.durations_ms.get("retrieval_ms", 0),
            "llm_ms": self.durations_ms.get("llm_ms", 0),
            "latency_ms": total_ms,
        }




