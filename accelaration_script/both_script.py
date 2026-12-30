"""Combined CPU + GPU stress test script for JOC multi-vector & thermal validation."""

import argparse
import multiprocessing as mp
import os
import time

from cpu_script import start_cpu_workers, stop_cpu_workers


def _run_gpu_or_matrix_loop(duration: float = 0.0) -> None:
    stop_at = (time.time() + duration) if duration > 0 else 0.0

    try:
        import torch  # type: ignore

        device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"[JOC Combined Stress] PyTorch matrix workload active on '{device}'.")
        while stop_at <= 0 or time.time() < stop_at:
            a = torch.randn(2500, 2500, device=device)
            b = torch.randn(2500, 2500, device=device)
            _ = torch.matmul(a, b)
            if device == "cuda":
                torch.cuda.synchronize()
            time.sleep(0.01)
        return
    except ImportError:
        pass

    import numpy as np

    print("[JOC Combined Stress] PyTorch not installed; falling back to NumPy dense GEMM loop.")
    while stop_at <= 0 or time.time() < stop_at:
        a = np.random.standard_normal((1200, 1200))
        b = np.random.standard_normal((1200, 1200))
        _ = a @ b
        time.sleep(0.01)


def main() -> None:
    parser = argparse.ArgumentParser(description="JOC combined CPU + GPU stress generator")
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, (os.cpu_count() or 2) // 2),
        help="Number of CPU worker processes (default: half of logical cores)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="Duration in seconds (0 = run until Ctrl+C)",
    )
    args = parser.parse_args()

    print(f"[JOC Combined Stress] Starting {args.workers} CPU worker(s) + matrix workload. Press Ctrl+C to stop.")
    procs = start_cpu_workers(args.workers, args.duration)
    try:
        _run_gpu_or_matrix_loop(args.duration)
    except KeyboardInterrupt:
        print("\n[JOC Combined Stress] Stopping all workloads...")
    finally:
        stop_cpu_workers(procs)
        print("[JOC Combined Stress] Terminated cleanly.")


if __name__ == "__main__":
    mp.freeze_support()
    main()
