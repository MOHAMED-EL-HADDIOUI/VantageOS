"""Local latency benchmark: processor/fusion/planning/tool/end-to-end."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

_clock = time.perf_counter


async def run_bench(iterations: int = 20) -> dict[str, Any]:
    from multimodal_os import MultimodalOS

    logging.disable(logging.CRITICAL)
    try:
        runtime = MultimodalOS()
        await runtime.initialize()
        try:
            session = await runtime.start_session(user_id="bench", vertical="field_technician")
            samples: list[float] = []
            for _ in range(iterations):
                start = _clock()
                await runtime.process_voice(
                    "Show me the service history for PUMP-XJ400-8821",
                    session_id=session.session_id,
                )
                samples.append((_clock() - start) * 1000.0)
            metrics = runtime.get_metrics()
        finally:
            await runtime.shutdown()
    finally:
        logging.disable(logging.NOTSET)
    ordered = sorted(samples)
    return {
        "iterations": iterations,
        "end_to_end_ms": {
            "avg": round(sum(ordered) / len(ordered), 2),
            "p50": round(ordered[len(ordered) // 2], 2),
            "p95": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 2),
            "max": round(ordered[-1], 2),
        },
        "runtime_metrics": metrics,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(asyncio.run(run_bench()), indent=2))
