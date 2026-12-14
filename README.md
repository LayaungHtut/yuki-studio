# Yuki Studio

A high-performance **SvelteKit 5 + Python FastAPI** Live2D Studio — zero-SDK WebGL2 2.5D rendering, 10-chain Physics3 simulation, local MediaPipe ARKit 52 face tracking, interactive 3D Holo & SAR card studios, multi-character stage, and an async Python FastAPI backend for real-time bridges, in-browser rig creation, and layered PSD/Cubism exports.

## Architecture

| Layer | Tech | Location | Responsibilities |
|---|---|---|---|
| **2.5D Render & Physics Engine** | TypeScript + WebGL2 | [`src/lib/engine/`](./src/lib/engine) | 4×4 Cubic Bézier FFD, stencil-clipped jelly eyes, `Body → Neck → Head` FK, 10-chain Physics3 pendulums, local MediaPipe ARKit 52 + One-Euro filter, microphone lip-sync. |
| **Studio UI** | SvelteKit 3 + Svelte 5 Runes + Tailwind CSS v4 | [`src/routes/`](./src/routes), [`src/lib/components/`](./src/lib/components), [`src/lib/stores/`](./src/lib/stores) | Responsive stage, searchable character switcher, 6-tab inspector (Mood, Params, Physics, Layers + RGBA lightbox, Tracking, Bridges), transparent `?obs=1` mode. |
| **Realtime Bridges & Asset Server** | Python 3.11+ + FastAPI + Uvicorn | [`backend/yuki_backend/`](./backend/yuki_backend) | Agent Driver HTTP/WS, OBS Mirror WS, iPhone VTS UDP→SSE bridge, Presence counter, cached GitHub ref resolver, on-demand character pack serving, and in-memory rig ZIP export. |

## Quick Start

### 1. Install Frontend Dependencies

```bash
npm install
```

### 2. Install Python FastAPI Backend Dependencies

```bash
cd backend
uv sync --extra dev
```

*(On Windows with Application Control policies that block venv launchers, pass your system Python: `uv sync --python path/to/python.exe --extra dev`.)*

### 3. Run Both Servers

Run both the Python FastAPI backend (`:8000`) and SvelteKit dev server (`:5173`) with one command:

```bash
npm run dev:all
```

Or run them separately in two terminals:

```bash
# Terminal 1 — Python FastAPI backend (http://127.0.0.1:8000)
npm run backend

# Terminal 2 — SvelteKit dev server (http://localhost:5173, proxies /api and /ws to FastAPI)
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

## Features (Milestone 1)

- **Zero-SDK WebGL2 Renderer**: Runs 47+ RGBA layers with smooth 60fps mesh deformation and wireframe inspection (`W`).
- **Tracking Modes**:
  - **Cursor** — Smooth pointer-following head, gaze, and torso sway.
  - **Demo** — Lively idle figure-8 motion (`Space` to toggle).
  - **Webcam** — 100% local MediaPipe ARKit 52 tracking with **Privacy Mode** (renders dark landmark mesh only, hiding raw video).
  - **iPhone (VTS UDP)** — Connects to VTube Studio iOS over LAN UDP (`11125`) via FastAPI SSE stream.
  - **Manual** — Direct parameter slider control + 8 expression presets + 6 AIUEO visemes.
  - **Mic Lip-Sync** — Real-time Web Audio RMS mouth-open sync.
- **Layer Inspector & RGBA Lightbox**: Toggle visibility/opacity per part and click any layer to inspect the transparent PNG at `50%–400%` zoom.
- **OBS Browser Source Mode**: Open `/?obs=1&char=langcore` (or copy from the **Bridges** tab) for a transparent real-time WebSocket mirror from Studio.
- **AI Agent Driver API**: Control expressions, parameters, and character state externally via FastAPI (`POST /api/agent/state`, `POST /api/agent/perform`, `WS /ws/agent-driver`).
- **Rig ZIP Export**: Download any character's `rig.json` + RGBA parts via `GET /api/export/character-zip/{char_id}`.

## Keyboard Shortcuts

| Key | Action |
|---|---|
| `W` | Toggle mesh wireframe overlay |
| `R` | Reset stage zoom & pan (or double-click canvas) |
| `Space` | Toggle Demo / Cursor tracking mode |
| `Esc` | Close layer RGBA lightbox |

## FastAPI Endpoints

- `GET /api/health` — Backend health & configured asset directories
- `GET /api/characters` — Discovered character packs
- `GET /api/assets/characters/{path}` — On-demand character texture & rig serving
- `GET /api/export/character-zip/{char_id}` — In-memory character rig ZIP download
- `GET /api/obs/status` & `WS /ws/obs-mirror?role=studio|obs` — OBS Mirror bridge
- `GET /api/agent/status`, `POST /api/agent/state`, `POST /api/agent/perform`, `POST /api/agent/interrupt`, `WS /ws/agent-driver` — AI Agent Driver
- `GET /api/iphone/status`, `POST /api/iphone/connect`, `POST /api/iphone/disconnect`, `GET /api/iphone/stream` — VTS iPhone UDP→SSE bridge
- `GET|POST /api/presence` — Active studio session count
- `GET /api/github-ref?owner=...&repo=...&ref=...` — Cached GitHub commit SHA lookup

## Verification

```bash
# TypeScript & Svelte 5 checks
npm run check

# Production build
npm run build

# FastAPI backend tests
cd backend && pytest -v
```

## License

- **Source Code**: [GNU Affero General Public License v3.0 (AGPL-3.0-only)](./LICENSE).
- **Character Assets & Third-Party Models**: See [`ASSETS_LICENSE.md`](./ASSETS_LICENSE.md).
