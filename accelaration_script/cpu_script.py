"""Multi-core CPU stress test script for JOC thermal & anomaly validation."""

import argparse
import hashlib
import math
import multiprocessing as mp
import os
import time


def _cpu_worker(stop_at: float) -> None:
    payload = b"JOC_SENTINEL_CPU_STRESS_BLOCK" * 64
    acc = 1.0001
    try:
        while stop_at <= 0 or time.time() < stop_at:
            for i in range(2500):
                acc = math.sin(acc + i) * math.cos(acc - i) + 1.5
            hashlib.sha256(payload).digest()
            time.sleep(0.002)
    except KeyboardInterrupt:
        return


def start_cpu_workers(workers: int, duration: float = 0.0) -> list[mp.Process]:
    stop_at = (time.time() + duration) if duration > 0 else 0.0
    procs: list[mp.Process] = []
    for idx in range(max(1, workers)):
        p = mp.Process(target=_cpu_worker, args=(stop_at,), name=f"joc-cpu-stress-{idx}", daemon=True)
        p.start()
        procs.append(p)
    return procs


def stop_cpu_workers(procs: list[mp.Process]) -> None:
    for p in procs:
        if p.is_alive():
            p.terminate()
    for p in procs:
        p.join(timeout=2.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="JOC multi-core CPU stress generator")
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, (os.cpu_count() or 2) - 1),
        help="Number of CPU worker processes (default: logical_cores - 1)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="Duration in seconds (0 = run until Ctrl+C)",
    )
    args = parser.parse_args()

    print(f"[JOC CPU Stress] Spawning {args.workers} worker(s). Press Ctrl+C to stop.")
    procs = start_cpu_workers(args.workers, args.duration)
    try:
        if args.duration > 0:
            time.sleep(args.duration)
        else:
            while any(p.is_alive() for p in procs):
                time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[JOC CPU Stress] Stopping workers...")
    finally:
        stop_cpu_workers(procs)
        print("[JOC CPU Stress] Terminated cleanly.")


if __name__ == "__main__":
    mp.freeze_support()
    main()
