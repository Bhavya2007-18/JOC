<div align="center">

<img src="docs/images/logo.svg" alt="" width="88">

# JOC

**Your PC tells you what is wrong. JOC shows you why, and fixes it when you say so.**

[![Tests](https://github.com/Bhavya2007-18/JOC/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Bhavya2007-18/JOC/actions/workflows/tests.yml)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-07191d?labelColor=07191d&color=58e0c0)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-07191d?labelColor=07191d&color=58e0c0)
![React 19](https://img.shields.io/badge/React-19-07191d?labelColor=07191d&color=58e0c0)
![three.js](https://img.shields.io/badge/three.js-live%203D-07191d?labelColor=07191d&color=ff6f52)

[See it](#the-problem-the-cause-the-fix) · [What it does](#what-it-does) · [Get started](#get-started) · [Safety](#safety) · [How it works](docs/ARCHITECTURE.md)

<img src="docs/images/story.webp" alt="JOC moves from the problem, to the app that causes it, to the fix, around a live 3D model of the PC" width="100%">

</div>

## The problem, the cause, the fix

Task managers show numbers and leave the rest to you. JOC tells it as a short story, around a live 3D model of your own PC. The model has 1,000 blocks, and each one is 0.1% of your memory, processor or drive.

| Problem | Cause | Fix |
|:---:|:---:|:---:|
| <img src="docs/images/story-problem.webp" alt="Memory use as a large percentage next to a nearly full block of cubes, coral at the top" width="100%"> | <img src="docs/images/story-cause.webp" alt="One tower of blocks per app, with Chrome the largest" width="100%"> | <img src="docs/images/story-fix.webp" alt="The blocks that can be won back lift off in mint green" width="100%"> |
| How bad it is, and why it matters | Which app takes the most | What you can win back, before anything changes |

Every number is a live reading, or an estimate that says so. When nothing is wrong, JOC does not invent a problem.

## What it does

<table>
<tr>
<td width="50%" valign="top">

### Fixes, matched to problems
Find what bothers you on the left. The fix next to it lists exactly what it would change on this PC before you apply it. Undo is there wherever Windows allows it.

</td>
<td width="50%"><img src="docs/images/tweaks.webp" alt="Tweaks page: each problem on the left with its fix on the right" width="100%"></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/security.webp" alt="Security page: a sphere with one thread per open network connection and one unfamiliar app marked" width="100%"></td>
<td width="50%" valign="top">

### Security you can see
One thread for each open connection. Apps JOC does not know stand out, with the reason next to them. It works alongside your antivirus and does not replace it.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Storage without regret
Scan a folder for leftovers, old files and identical copies. You choose each file. Everything goes to the Recycle Bin, and one copy of a duplicate always stays.

</td>
<td width="50%"><img src="docs/images/storage.webp" alt="Storage page: the Windows drive as blocks, with free space as dots" width="100%"></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/stress-test.webp" alt="Stress test page: one column per processor thread, lit up under load" width="100%"></td>
<td width="50%" valign="top">

### A test for JOC itself
Puts a real load on the processor for a few seconds, then scores how quickly JOC noticed and what it advised.

</td>
</tr>
</table>

**Also inside**

- **Processes** with search, priority, pause and close. Windows and your antivirus are locked.
- **Insights** on where memory and processor use are heading, and what is behind them.
- **History** of every change, with undo.
- **Autopilot**, off by default. Until you allow more, it only notes what it would do.
- **Chill, Smart and Beast** modes for quiet, everyday and full speed.
- **Light and dark** themes, `Ctrl` `K` to find anything, full keyboard use and reduced motion.

<details>
<summary><b>More pictures</b></summary>
<br>

<img src="docs/images/overview-light.webp" alt="The Overview in the light theme" width="100%">

<img src="docs/images/processes.webp" alt="The process list" width="100%">

</details>

<sub>The pictures show the real app. App names were replaced with sample names.</sub>

## Get started

You need **Windows**, **Python 3.10+**, **Node.js 20.19+** and **Git**.

### Build the app

```bat
git clone https://github.com/Bhavya2007-18/JOC.git
cd JOC
cd frontend_new && npm install && cd ..
python build_desktop.py --install-deps
Install_JOC.bat
```

This builds `dist\JOC_Sentinel.exe`, a single file, and adds **JOC** to the Start menu. Your history stays in `%APPDATA%\JOC_Sentinel`.

<details>
<summary><b>Build options</b></summary>
<br>

| Option | What it does |
|---|---|
| `--onedir` | Builds a folder that starts faster than the single file |
| `--admin` | Asks for administrator rights at start |
| `--console` | Keeps a console window open for debugging |
| `--skip-ui` | Reuses the interface from the last build |
| `--install-deps` | Installs missing Python packages |

`build_desktop.bat` does the same with one double-click. `python backend/desktop_app.py` opens the window without building anything.

</details>

### Work on the code

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt

cd backend
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```bat
cd frontend_new
npm install
npm run dev
```

The interface is at `http://localhost:5173`, and the API docs are at `http://localhost:8000/docs`.

### Run the tests

```bat
cd backend
python -m pytest

cd ../frontend_new
npm test
```

The tests use a temporary data folder and only touch processes and files they create themselves. GitHub runs them for every pull request and every push to `main`.

## Safety

> [!CAUTION]
> JOC can close apps, change priorities and move files. **Fixes you apply are real.**

- **You see it first.** Every fix shows what it would change on this PC before you apply it.
- **Windows is off limits.** Essential Windows processes cannot be closed, not even through the API.
- **Autopilot starts in practice mode.** With `JOC_DRY_RUN` at its default of `true`, it only notes what it would do.
- **Only this computer.** The API refuses requests from other devices and other websites unless you list them in `JOC_ALLOWED_HOSTS`.
- **Everything is written down.** Each change is in History. Freed memory and cleared temporary files cannot be undone, and JOC says so beforehand.

The scripts in `accelaration_script/` push the processor and graphics card to their limits on purpose. Watch your temperatures when you run them.

## Good to know

- JOC is made for Windows. On other systems, parts of it do not work.
- Many PCs do not share their processor temperature. Keep [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) running and JOC picks it up. Without a sensor, JOC never presents its own estimate as a real temperature.
- The 3D scenes pause when they are out of sight, and rest after 30 seconds without input. Without WebGL, the app shows a dial instead.

## Under the hood

```mermaid
flowchart LR
    PC["Your PC"] -->|every 5 s| M["Monitor loop<br/>9 stages"]
    M --> D[("SQLite history")]
    M -->|WebSocket| UI["React interface<br/>three.js scenes"]
    UI -->|preview, apply, undo| F["Fixes with safety checks"]
    F --> PC
```

| | |
|---|---|
| **Backend** | Python, FastAPI, Uvicorn, Pydantic, psutil, SQLite |
| **Interface** | React 19, Vite 8, Tailwind CSS 4, Zustand, three.js |
| **Desktop** | pywebview (WebView2), PyInstaller |

[How JOC works](docs/ARCHITECTURE.md) covers the engines, the project structure and the limitations.

<details>
<summary><b>Environment variables</b></summary>
<br>

| Variable | Default | Description |
|---|---|---|
| `JOC_DRY_RUN` | `"true"` | Default for requests that do not say `dry_run` themselves. Keeps Autopilot in practice mode. Fixes you apply in the app are real either way. |
| `JOC_ALLOWED_HOSTS` | `""` | Comma-separated host names that may reach the API from other machines. Empty means this computer only. |
| `JOC_DATA_DIR` | `""` | Folder for JOC's database, history and logs, instead of the default location. |
| `JOC_AUTOPILOT_MODE` | `"assist"` | Default non-autonomy `ActionEngine` policy (`passive` / `assist` / `aggressive`). |
| `JOC_CPU_CEILING` | `90.0` | CPU usage ceiling (%) for simulation validation |
| `JOC_MEMORY_CEILING` | `90.0` | Memory usage ceiling (%) for simulation validation |
| `JOC_SIM_TIMEOUT` | `60` | Simulation timeout in seconds |
| `JOC_OBSERVATION_WINDOW` | `10` | Observation window in seconds for simulation scoring |
| `JOC_MAX_CONCURRENT_SIMS` | `1` | Maximum concurrent simulation runs |
| `JOC_SCORE_WEIGHT_DETECTION` | `40` | Scoring weight for threat detection accuracy |
| `JOC_SCORE_WEIGHT_DECISION` | `40` | Scoring weight for decision quality |
| `JOC_SCORE_WEIGHT_TIME` | `20` | Scoring weight for response time |
| `JOC_RESPONSE_TARGET` | `8.0` | Target response time in seconds |
| `JOC_SIM_LOG_PATH` | `"logs/simulation_logs.json"` | Path for simulation log output |
| `JOC_VALIDATION_CONFIG_PATH` | `""` | Optional JSON config file path (overrides env vars) |

</details>

## License

Made for education and demonstration. The project has no open-source license yet.
