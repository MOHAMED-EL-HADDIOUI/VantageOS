<p align="center">
  <img src="assets/logo.svg" width="180" alt="VantageOS logo" />
</p>

<h1 align="center">VantageOS</h1>

<p align="center">
  <strong>The voice-first multimodal operating layer for professionals.</strong><br />
  Speak. Show. Gesture. VantageOS fuses environment context into explicit plans<br />
  and executes them through safe, approved, observable tool calls.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/version-1.0.0-purple?style=flat-square" alt="version 1.0.0" />
  <img src="https://img.shields.io/badge/tests-67_passing-green?style=flat-square" alt="67 tests passing" />
  <img src="https://img.shields.io/badge/license-MIT-yellow?style=flat-square" alt="MIT license" />
</p>

> **Status labels used below:** Implemented · Optional provider · Demo/mock · Future

---

## 1. Concept

Professionals work with their hands — on equipment, patients, designs, deals — while software demands tabs and forms. VantageOS flips that: **conversation and vision become the interface**, and a runtime pipeline turns multimodal input into explicit, approved actions:

```
Voice / Vision / Gesture / Sensor
        │  (providers: mock · local · HTTP/LLM-compatible)
        ▼
Session + Fusion → Intent → Plan → Policy → Tools → Approval → Action → Memory
        │                                                    │
        └────────────── events + metrics + traces ───────────┘
```

## 2. Architecture

```
┌──────────────────────────────────────────────────────────┐
│  Interfaces:  Python SDK · CLI · REST + WebSocket · Web UI│
├──────────────────────────────────────────────────────────┤
│  Runtime (MultimodalOS): sessions · fusion · intelligence │
│  planner · policies · approvals · idempotency · memory    │
├──────────────────────────────────────────────────────────┤
│  Providers:  speech │ vision │ gesture │ LLM              │
│  (mock default · local validation · HTTP/OpenAI-compatible)│
├──────────────────────────────────────────────────────────┤
│  Tools (38, schema-validated) → Mock business systems    │
│  work orders · inventory · EHR · CRM · assets             │
├──────────────────────────────────────────────────────────┤
│  Stores: in-memory (default) · SQLite · keyword retrieval │
└──────────────────────────────────────────────────────────┘
```

Layer ownership (`src/`): `core/` contracts·errors·config·events·orchestrator ·
`multimodal/` fusion · `intelligence/` intent·reasoning·planner·router·LLM ·
`providers/` speech·vision·gesture · `processors/` voice·vision·gesture·sensor ·
`context/` manager·memory·stores·retrieval · `actions/` executor·policies·approval ·
`tools/` catalog · `integrations/` mocks · `verticals/` configs · `api/` ·
`cli/` · `eval/` · `observability/`. See `docs/architecture.md` for Mermaid flows.

## 3. Capabilities

| Capability | Status | Notes |
|---|---|---|
| Voice / vision / gesture / sensor input | Implemented | One `async process(input, context)` interface per processor |
| Multimodal fusion (dedup, conflicts, active object) | Implemented | `MultimodalFusionEngine`, bounded 50-observation window |
| Local intent + entity extraction (60+ rules, 4 verticals) | Implemented | Offline, deterministic; LLM refinement optional |
| Explicit multi-step planner | Implemented | Plans are inspectable data; ID-less diagnosis asks for clarification |
| Risk policies + human approval + lifecycle states | Implemented | `READ < LOW_RISK_WRITE < HIGH_RISK_WRITE / EXTERNAL_SIDE_EFFECT` |
| Idempotent side effects + retries (reads) + timeouts | Implemented | Duplicate approvals replay, never duplicate orders |
| Memory: episodic/semantic/task + SQLite persistence + TTL | Implemented | Session-isolated, provenance on every record |
| 38 schema-validated tools + permissions + rate limits | Implemented | Backed by deterministic mock business systems |
| REST + WebSocket API + demo web console | Implemented | Same domain runtime as the SDK — no duplicated logic |
| LLM / STT / vision HTTP providers | Optional provider | OpenAI-compatible endpoints via env; mock by default |
| Real ML models on-device | Future | Provider seams are ready; mocks are clearly labeled |

## 4. Installation

```powershell
pip install -e ".[dev]"     # runtime (no hard deps) + pytest/ruff/mypy/httpx
pip install -e ".[api]"     # + fastapi/uvicorn for serve
```

Requires Python 3.10+. Verify: `python -m pytest -q`, `ruff check .`, `ruff format --check .`, `mypy src`.

## 5. Quickstart

```python
import asyncio
from vantageos import MultimodalOS  # or: from multimodal_os import MultimodalOS


async def main():
    os = MultimodalOS()
    await os.initialize()
    session = await os.start_session(user_id="tech_001", vertical="field_technician")

    result = await os.process_voice(
        "Show me the service history for PUMP-XJ400-8821",
        session_id=session.session_id,
    )
    print(result.intent, result.pipeline["status"])  # get_service_history completed
    await os.shutdown()


asyncio.run(main())
```

High-risk actions gate on approval instead of executing silently:

```python
from src.core.errors import ApprovalRequiredError

try:
    await os.execute_action("order_part", {"part_id": "VALVE-442"}, session_id=sid)
except ApprovalRequiredError as exc:
    await os.approve_action(exc.approval_id, sid)  # or reject_action(...)
```

## 6. Offline demo

```powershell
python -m vantageos demo field-technician
python -m vantageos demo clinician
python -m vantageos demo creative
python -m vantageos demo sales
```

The field-technician story runs the full chain — vision → diagnosis → history → part → inventory → **approval** → order → work order — with zero credentials. Add `--manual` to approve interactively.

## 7. API

```powershell
python -m vantageos serve  # http://127.0.0.1:8000 (+ / for the web console)
```

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/ready` | Liveness vs dependency readiness |
| POST / GET / DELETE | `/sessions`, `/sessions/{id}` | Session lifecycle |
| POST | `/inputs/voice‖vision‖gesture‖sensor` | Multimodal input |
| POST | `/actions/execute` | Direct action (202 + `approval_id` when gated) |
| POST | `/approvals/{id}/approve‖reject` | Human decisions |
| GET | `/sessions/{id}/context‖events‖memory` | Inspection |
| GET | `/tools`, `/verticals`, `/metrics` | Discovery + observability |
| WS | `/ws/sessions/{id}` | Live event stream; send `{"action":"approve", …}` |

## 8. Configuration

Copy `.env.example` to `.env`. SDK dict keys win over env, env wins over defaults:

| Variable | Default | Meaning |
|---|---|---|
| `VANTAGE_STORAGE` | `memory` | `memory` or `sqlite` |
| `VANTAGE_DB_PATH` | `./data/vantageos.db` | SQLite file |
| `VANTAGE_LLM_PROVIDER` | `mock` | `mock` or `openai_compatible` (+ `VANTAGE_LLM_BASE_URL`, `VANTAGE_API_KEY`) |
| `VANTAGE_SPEECH_PROVIDER` | `mock` | `mock`, `local`, `openai_compatible` |
| `VANTAGE_VISION_PROVIDER` | `mock` | `mock`, `local`, `http` (+ `VANTAGE_VISION_HTTP_URL`) |
| `VANTAGE_GESTURE_PROVIDER` | `mock` | `mock` or `local` |
| `VANTAGE_SESSION_TTL` / `VANTAGE_MEMORY_TTL` | `3600` / `86400` | Seconds |
| `VANTAGE_API_HOST` / `VANTAGE_API_PORT` | `127.0.0.1` / `8000` | Serve binding |

Invalid values fail fast at startup (`ConfigurationError`). No credentials are ever logged (key-name redaction).

## 9. Providers

Every external capability has a **mock** (offline, deterministic, `provenance="mock"`) and a real seam: rule-based local validation for structured device frames, plus HTTP for OpenAI-dialect chat completions, speech transcription, and vision detection. Missing optional config falls back to mock with a warning — startup never fails for lack of keys.

## 10. Verticals

| Vertical | Tools (excerpt) | Demo |
|---|---|---|
| Field technician | identify/diagnose equipment, history, guides, parts, inventory, work orders, orders | Full approval story |
| Clinician | patient/visit/document reads, note drafts (review-flagged), imaging metadata | Chart → visits → draft |
| Creative | asset search/inspect/create, project context, briefs, variations | Find → brief |
| Sales | account/opportunity/product lookup, summaries, CRM notes, follow-ups | Lookup → summary → note |

Clinician tools are documentation-workflow only — the system never performs diagnosis.

## 11. Security

Env-only secrets · secret redaction in logs · per-session isolation (memories filtered by session/user) · tool permissions per vertical · schema validation before every call · payload-driven (no code execution from input) · bounded histories/TTLs · configurable timeouts · approval gates on all side effects.

## 12. Testing

```powershell
python -m pytest -q   # 67 tests: unit + integration + API + WS + failures + regression
```

Covers lifecycle, sessions/TTL/isolation, memory backends, fusion/conflicts, intent/entities, planner, providers, policies, approvals/expiry, idempotency, timeouts, permissions, rate limits, the 4 verticals, every API route, a full WebSocket flow, and 10+ failure modes (bad sessions, malformed payloads, unauthorized tools, provider timeouts, duplicate approvals, conflicting modalities).

## 13. Evaluation

```powershell
python -m vantageos eval    # 8 scenarios, real measured accuracy/latency
python -m vantageos bench --n 20
```

Latest: **8/8 scenarios, intent 1.00 / entity 1.00 / tool 1.00, 0 policy violations, ~0.5 ms end-to-end** (local, in-process).

## 14. Docker

```powershell
docker compose up   # API on :8000, SQLite persisted in volume
```

`Dockerfile` (3.12-slim, healthcheck on `/health`) and `docker-compose.yml` included. Usable without Docker.

## 15. Project structure

```
VantageOS/
├── multimodal_os.py / vantageos.py  # SDK entry + package alias (python -m vantageos)
├── pyproject.toml / Dockerfile / docker-compose.yml / .env.example
├── assets/logo.svg
├── src/core|multimodal|intelligence|providers|processors|context|
│   actions|tools|integrations|verticals|observability|api|cli|eval/
├── tests/  (67)   scripts/bench.py   docs/architecture.md
```

## 16. Roadmap

Real on-device models behind provider seams · vector retrieval (FAISS/Qdrant) behind `MemoryRetriever` · OpenTelemetry exporter behind `Tracer` · streaming LLM responses over WS · multi-user authN/Z for the API · production hardening checklist in `docs/`.

## License

MIT — see `LICENSE`.
