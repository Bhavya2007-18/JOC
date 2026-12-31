# How JOC works

The engineering behind the app. For what it does and how to run it, see the [README](../README.md).

- [Monitor loop](#monitor-loop)
- [Engines](#engines)
- [Security, thermal and other details](#security-pipeline)
- [Performance notes and limitations](#performance-notes--limitations)
- [Engine settings](#tunable-engine-parameters)
- [Project structure](#project-structure)

---

## Monitor loop

A background thread takes a snapshot every 5 seconds and passes it through nine stages. The result is pushed to the interface over a WebSocket.

```mermaid
flowchart TD
    S["Snapshot: CPU, memory, disk, processes, services, network"] --> B["1 Baseline<br/>what is normal on this PC"]
    B --> T["2 Threat<br/>score from 0 to 100"]
    T --> C["3 Causal<br/>which process caused it"]
    C --> P["4 Prediction<br/>1 and 5 minutes ahead"]
    P --> X["5 Explanation<br/>in plain language"]
    X --> H["6 Thermal<br/>temperature and state"]
    H --> HP["7 Thermal prediction<br/>time until critical"]
    HP --> PT["8 Patterns<br/>spike, burst, leak, stable"]
    PT --> E["9 Telemetry<br/>process starts and stops"]
    E --> A["Autopilot<br/>decide, act, measure, learn"]
    A --> W["WebSocket to the interface"]
```

## Engines

### Intelligence & Cognition Pipeline (9-Stage)
- **Baseline Engine** — Adaptive sliding-window statistics (mean, σ, z-score) over CPU and RAM to define "normal" behavior
- **Threat Engine** — Multi-factor composite scoring (z-score magnitude, rate-of-change, duration, cross-metric correlation) with EMA smoothing (SAFE → SUSPICIOUS → THREAT → CRITICAL)
- **Causal Engine** — Temporal directed-graph construction that links resource-heavy processes to system spikes, producing root-cause chains and topological edge weights via BFS traversal
- **Predictive Engine** — Calibrated Holt's Double Exponential Smoothing for 1-minute and 5-minute CPU/RAM forecasts with time-to-critical estimation
- **XAI Engine** — Translates raw metrics and decision traces into structured, human-readable narratives (summary, cause, impact, prediction, recommended action, autonomy rationale)
- **Thermal Intelligence** — Hardware sensor adapters (`LibreHardwareMonitor` WMI / `pynvml`) with synthetic fallback, hysteresis state classification (COOL → WARM → HOT → CRITICAL), velocity tracking, and thermal risk scoring
- **Thermal Predictor** — Forecasts future temperature with time-to-critical alerts; integrates into the causal graph for cross-domain root-cause analysis
- **Pattern Cognition & Cross-Scenario Learning** — Classifies workload dynamics (`spike`, `burst`, `oscillation`, `leak`, `stable`) and persists response efficacy in SQLite (`pattern_memory.db`)
- **ETW / Process Telemetry Stream** — Kernel process-start/stop event polling (ETW provider with `psutil` fallback) auto-linked into the causal graph

### Security Analysis
- **Process Scanner** — Classifies running processes by file location, digital signature and behavior, and flags programs that pretend to be a trusted one
- **Threat Detection** — Rule-based threat identification for suspicious processes, unknown binaries, idle resource hogs, and background suspicious activity
- **Risk Scoring** — Dynamic risk score (0–100) mapped to LOW / MODERATE / HIGH risk levels
- **Recommendation Engine** — Generates contextual, actionable security recommendations per detected threat
- **Continuous Monitor** — Background thread with adaptive scan intervals (faster when risk is high), deduplication via hash comparison, and alert persistence

### Autonomy Layer
- **Decision Engine** — Weighted decision-making informed by threat, causal, and predictive data
- **Action Engine** — Executes approved system actions (process kills, tweaks) with dry-run support
- **Feedback Engine** — Measures pre/post action effectiveness
- **Learning Engine** — Adjusts decision weights based on historical action outcomes
- **Memory Engine** — Pattern-matching lookup for recurring threat signatures
- **Preemptive Engine** — Early intervention when predictions indicate imminent resource exhaustion
- **Audit Logger** — Deterministic tick-level audit trail of all autonomous decisions

### System Optimization
- **Fix Engine** — Safe process termination (by name or PID) with critical-process protection and full action logging
- **Tweak System** — Registry of system tweaks (power modes, visual effects, disk cleanup, startup management) with dry-run preview, risk guards, and one-click revert
- **Power Modes** — Smart / Beast mode enforcement with thermal-aware safeguards
- **Storage Intelligence** — Filesystem scanning, junk cleaning, duplicate detection (hash-based), cold file identification, and storage breakdown analytics. You choose the files; they go to the Recycle Bin, and one copy of every duplicate is always kept

### Simulation (Red/Blue Team)
- **Red Agent** — Multi-wave attack simulation (CPU probe → memory leak → CPU flood → multi-vector assault) with configurable seeds for reproducibility
- **Blue Agent** — Rule-based defensive responses (throttle, cache flush) to red agent attacks
- **Simulation Engine** — Async tick loop with start/pause/resume/reset and adjustable speed

### Security Pipeline

The security module operates **independently** in its own background thread:

1. **Enumerate** all running processes via `psutil`
2. **Classify** each process against known-safe lists and behavioral heuristics
3. **Detect threats** — suspicious processes, unknown binaries, idle resource hogs, background anomalies
4. **Score risk** — aggregate threat count → 0-100 score → LOW / MODERATE / HIGH
5. **Generate recommendations** — contextual remediation advice per threat
6. **Deduplicate** — hash-compare results against previous scan to avoid redundant alerts
7. **Adapt interval** — increase scan frequency when risk score exceeds 70

### Thermal Intelligence

JOC estimates temperature from CPU usage via a synthetic fallback model and applies:
- **EMA Smoothing** (α = 0.35) for signal stability
- **Hysteresis State Machine** with separate enter/exit thresholds to prevent mode oscillation
- **Thermal Velocity** classification (stable / rising / spiking)
- **Preemptive Power Mode Guard** — automatically downgrades BEAST → SMART mode when a real sensor indicates HIGH or CRITICAL risk

---

## Performance Notes / Limitations

- **Platform**: Primary target is **Windows**. Service enumeration uses `psutil.win_service_iter()` which is Windows-only; other platforms gracefully degrade.
- **Temperature**: Hardware temperature reading depends on platform-specific sensor adapters. The fallback synthetic model (`40 + cpu_usage * 0.5`) provides an approximation only: it is labelled as an estimate and never triggers thermal protection. For real readings, use an NVIDIA GPU or keep LibreHardwareMonitor running.
- **Snapshot Overhead**: All process data comes from one shared Windows system call (`utils/process_sampler.py`), so a snapshot takes roughly 0.3s with several hundred processes.
- **Process Enumeration**: Some system processes may return `AccessDenied` — these are silently skipped.
- **Causal Graph Decay**: The causal graph applies a 0.98 decay factor per cycle. Long-running root causes will naturally lose weight over time, which is intentional to keep the graph current.
- **Predictive Warm-up**: The predictive engine requires ≥ 5 observations (~25 seconds) before trend labels become meaningful. The baseline engine requires ≥ 10 samples (~50 seconds) for reliable z-scores.
- **Frontend Polling**: The frontend relies on WebSocket for real-time data. If the WebSocket disconnects, data will stale until reconnection.

---

### Tunable Engine Parameters

Located in `backend/intelligence/config.py`:

```python
CPU_THRESHOLD = 80             # CPU usage % to trigger HIGH_CPU issue
MEMORY_THRESHOLD = 80          # Memory usage % to trigger HIGH_MEMORY issue
PROCESS_COUNT_THRESHOLD = 300  # Max background process count
SNAPSHOT_INTERVAL_SECONDS = 5  # Monitor loop frequency
MAX_HISTORY_LENGTH = 100       # Rolling snapshot history size
CPU_WEIGHT = 0.4               # Health score: CPU weight
MEMORY_WEIGHT = 0.4            # Health score: Memory weight
PROCESS_WEIGHT = 0.2           # Health score: Process count weight
```

---

## Project Structure

```
JOC/
├── backend/
│   ├── main.py                        # FastAPI app entry point, router registration, startup events
│   ├── api/                           # REST API route handlers
│   │   ├── analyze.py                 # /analyze endpoint (system diagnostics)
│   │   ├── fix.py                     # /fix endpoint (process kill, tweak execution)
│   │   ├── intelligence_routes.py     # Intelligence pipeline data endpoints
│   │   ├── security_routes.py         # Security analysis endpoints
│   │   ├── security_alerts_routes.py  # Security alert retrieval
│   │   ├── security_monitor_routes.py # Security monitor control (start/stop/status)
│   │   ├── sentinel_routes.py         # WebSocket real-time broadcast
│   │   ├── simulation_routes.py       # Simulation control (start/pause/reset)
│   │   ├── storage_routes.py          # Storage intelligence endpoints
│   │   ├── system_routes.py           # System info and thermal state
│   │   ├── optimizer_routes.py        # Power mode and cleanup controls
│   │   ├── autonomy_routes.py         # Autonomy layer status and control
│   │   └── tweak.py                   # Tweak listing and execution
│   ├── intelligence/                  # Core intelligence engines
│   │   ├── engine.py                  # Primary diagnostic analysis engine (issues, anomalies, changes)
│   │   ├── baseline_engine.py         # Adaptive sliding-window baseline (mean, σ, z-score)
│   │   ├── threat_engine.py           # Multi-factor threat scoring with EMA smoothing
│   │   ├── causal_engine.py           # Temporal causal graph for root-cause analysis
│   │   ├── predictive_engine.py       # Holt's Double Exponential Smoothing forecasts
│   │   ├── xai_engine.py             # Explainable AI narrative generation
│   │   ├── thermal_engine.py          # Thermal state classification with hysteresis
│   │   ├── thermal_predictor.py       # Thermal forecasting and risk prediction
│   │   ├── thermal_adapters.py        # Platform-specific temperature sensor adapters
│   │   ├── monitor_loop.py            # Central 5-second monitor loop (orchestrates all engines)
│   │   ├── snapshot_provider.py       # System data collector (CPU, RAM, disk, processes, services)
│   │   ├── fixer.py                   # Safe process termination and tweak execution
│   │   ├── action_store.py            # Action history persistence
│   │   ├── models.py                  # Data models (SystemSnapshot, Issue, DiagnosticReport)
│   │   ├── config.py                  # Engine thresholds and weights
│   │   ├── constants.py               # Critical process whitelist
│   │   └── tweaks/                    # System tweak registry, executor, guards, and definitions
│   ├── security/                      # Security analysis module
│   │   ├── security_engine.py         # Orchestrator: process scan → threats → risk → recommendations
│   │   ├── security_monitor.py        # Background continuous monitoring thread
│   │   ├── threat_engine.py           # Rule-based threat classification
│   │   ├── process_engine.py          # Process enumeration and classification
│   │   ├── risk_engine.py             # Risk score calculation
│   │   ├── recommendation_engine.py   # Actionable recommendation generation
│   │   ├── alert_engine.py            # Alert threshold detection and persistence
│   │   ├── network_engine.py          # Network connection analysis
│   │   └── sec_config.py             # Security configuration and process whitelists
│   ├── autonomy/                      # Self-healing autonomy layer
│   │   ├── orchestrator.py            # Main autonomy tick loop (7-step cycle)
│   │   ├── decision_engine.py         # Weighted decision logic
│   │   ├── action_engine.py           # Action execution with dry-run
│   │   ├── feedback_engine.py         # Post-action effectiveness measurement
│   │   ├── learning_engine.py         # Adaptive weight adjustment
│   │   ├── memory_engine.py           # Pattern-matching memory lookup
│   │   ├── preemptive_engine.py       # Early intervention signals
│   │   └── audit_log.py              # Tick-level audit trail
│   ├── simulation/                    # Red/Blue team simulation
│   │   └── engine.py                  # Async simulation loop with agent orchestration
│   ├── agents/                        # Simulation agents
│   │   ├── red_agent.py               # Multi-wave attack agent
│   │   └── blue_agent.py             # Defensive response agent
│   ├── storage/                       # Storage intelligence module
│   │   ├── scanner.py                 # Filesystem scanner
│   │   ├── breakdown.py               # Storage usage breakdown
│   │   ├── junk_cleaner.py            # Junk file detection and cleanup
│   │   ├── duplicate_finder.py        # Hash-based duplicate file detection
│   │   ├── cold_files.py             # Cold (unused) file identification
│   │   ├── suggestions.py            # Storage optimization suggestions
│   │   ├── cleanup.py                 # Cleanup operations
│   │   └── db.py                      # SQLite storage for snapshots
│   ├── services/                      # System service integrations
│   │   ├── optimizer/                 # Power mode, cleanup, process management
│   │   ├── intelligence/              # Intelligence service layer
│   │   ├── system_monitor/            # System monitoring services
│   │   ├── thermal/                   # Thermal service layer
│   │   ├── red_team/ & blue_team/     # Simulation service layer
│   │   └── rollback.py               # Action rollback support
│   ├── core/                          # Core configuration
│   │   └── config.py                  # Validation config with env var / JSON file support
│   ├── models/                        # Pydantic data models
│   ├── state/                         # Shared system state (WebSocket broadcast source)
│   ├── events/                        # Event management system
│   ├── training/                      # Training data and model artifacts
│   └── utils/                         # Logging and system utilities
├── frontend_new/                      # React 19 + Vite interface
│   └── src/
│       ├── pages/                     # One file per page
│       ├── components/                # Story, dial, chart, dialogs and shared controls (ui.jsx)
│       ├── api/                       # API client (Axios)
│       ├── store/                     # Zustand global state
│       ├── hooks/                     # Custom React hooks
│       ├── lib/                       # Live connection, story, actions, wording and formatting
│       └── three/                     # Live 3D scenes (three.js)
├── accelaration_script/               # CPU/GPU stress-testing scripts
│   ├── gpu_script.py                  # PyTorch CUDA matrix multiplication loop
│   ├── cpu_script.py                  # Multi-core CPU stress generator
│   └── both_script.py                # Combined CPU + GPU/matrix stress generator
├── docs/                              # Technical documentation
├── requirements.txt                   # Python dependencies
├── diagnose_tweaks.py                 # Tweak diagnostic runner
└── .gitignore
```
