<p align="center">
  <img src="assets/logo.svg" width="180" alt="VantageOS logo" />
</p>

<h1 align="center">VantageOS</h1>

<p align="center">
  <strong>The voice-first multimodal operating layer for professionals.</strong><br />
  Speak. Show. Gesture. VantageOS understands context from your environment<br />
  and acts across tools — in the field, the clinic, the studio, and the sales call.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/asyncio-native-green?style=flat-square" alt="asyncio native" />
  <img src="https://img.shields.io/badge/dependencies-zero-lightgrey?style=flat-square" alt="zero dependencies" />
  <img src="https://img.shields.io/badge/version-0.1.0-purple?style=flat-square" alt="version 0.1.0" />
  <img src="https://img.shields.io/badge/license-MIT-yellow?style=flat-square" alt="MIT license" />
</p>

---

## Why VantageOS?

Today's professionals juggle apps, tabs, manuals, and devices while doing real work with their hands. VantageOS flips that: **conversation and vision become the interface**, and the OS routes intent to the right tool.

| Capability | What it feels like |
|---|---|
| **Multimodal input** | Talk naturally, point the camera at anything, confirm with a gesture — all in one session |
| **Hybrid architecture** | Instant on-device handling for simple commands, cloud reasoning for complex queries |
| **Continuous context memory** | It remembers what you showed it, what you asked, and what task you're on |
| **Action execution** | Intent turns into real tool calls: diagnostics, lookups, orders, notifications |

## See it in action

**Show-and-tell** — point the camera at equipment and just ask:

> "What's wrong with this?" · "Show me the service history" · "Order this part"

**Continuous conversation** — context carries across turns and modalities: reference objects you showed earlier, interrupt mid-task, pick up where you left off.

**Low-latency by design** — wake word and basic commands (`stop`, `confirm`, `cancel`…) resolve on-device in milliseconds; only complex reasoning goes to the cloud.

**Privacy-first** — sensitive input stays on-device; cloud sync is selective and user-controlled (HIPAA-aware by design).

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│              Application Layer (Vertical-Specific)       │
├─────────────────────────────────────────────────────────┤
│              Action Orchestrator & Tool Router          │
├─────────────────────────────────────────────────────────┤
│              Context Engine & Memory Manager             │
├─────────────────────────────────────────────────────────┤
│     Voice    │    Vision    │   Gesture   │  Sensors    │
│   Processor  │   Processor  │  Processor  │  Processor  │
├─────────────────────────────────────────────────────────┤
│         On-Device ML Runtime (TensorFlow Lite, ONNX)    │
├─────────────────────────────────────────────────────────┤
│              Hardware Abstraction Layer                  │
└─────────────────────────────────────────────────────────┘
           ↕ Hybrid Sync ↕
┌─────────────────────────────────────────────────────────┐
│         Cloud Services (LLM, Memory, Analytics)         │
└─────────────────────────────────────────────────────────┘
```

| Layer | Module | Role |
|---|---|---|
| Orchestration | `src/core/orchestrator.py` | Dispatches `MultimodalInput` to the registered processor by modality, runs resulting actions |
| Input | `src/processors/` | `VoiceProcessor`, `VisionProcessor`, `GestureProcessor` — one shared `async process(input, context)` interface |
| Context | `src/context/` | `ContextManager` (sessions, TTL 1h) + `MemoryStore` (short/long-term memory) |
| Action | `src/actions/` | `ActionExecutor` (4 default actions) + `ToolRouter` (vertical toolchains, rate limits, auth) |
| Verticals | `src/verticals/` | Declarative configs, actions, tools, and workflows per profession |

## Built for four verticals

| Vertical | Superpower | Example flow |
|---|---|---|
| **Field Technicians** | Equipment diagnostics, repair guidance, parts ID | Scan unit → history → voice-guided repair → photo-verified work order |
| **Clinicians** | Patient data, documentation, imaging | Hands-free charting and image analysis at the point of care |
| **Creatives** | Design iteration, asset management | Talk through revisions, manage assets by voice and gesture |
| **Sales** | Demos, CRM updates, insights | Update the CRM mid-call, pull customer context on demand |

Each vertical ships a `*Config` dataclass plus `get_*_actions()`, `get_*_tools()`, and a reference workflow (see `src/verticals/`).

## Quickstart — 30 seconds

Zero dependencies. Standard library only. Everything is `async`.

```python
import asyncio
from multimodal_os import MultimodalOS

async def main():
    os = MultimodalOS()          # optional nested config dict
    await os.initialize()        # required first — wires memory, context, orchestrator, actions, processors

    session = await os.start_session(user_id="tech_001", vertical="field_technician")

    # Voice: raw text is treated as already-transcribed, bytes go through STT
    voice = await os.process_voice("Show me the repair guide for this unit",
                                   session_id=session.session_id)

    # Vision: show-and-tell — point the camera, get objects + suggested actions
    vision = await os.process_vision(camera_frame, session_id=session.session_id)

    # Gesture: point / swipe / pinch / thumbs_up map to intents from context
    gesture = await os.process_gesture(hand_tracking_data, session_id=session.session_id)

    # Explicit action dispatch (one of show_information, navigate_to, query_data, send_notification)
    result = await os.execute_action("query_data",
                                     {"source": "service_db", "query": "maintenance history"},
                                     session_id=session.session_id)

    await os.shutdown()

asyncio.run(main())
```

> Pass `session_id` to every `process_*` call — without it the orchestrator falls back to an anonymous session and loses your user/vertical/task context.

Verify your checkout with:

```powershell
python -m py_compile multimodal_os.py src/core/orchestrator.py src/context/context_manager.py src/context/memory_store.py src/actions/action_executor.py src/actions/tool_router.py src/processors/voice_processor.py src/processors/vision_processor.py src/processors/gesture_processor.py
python -c "import asyncio; from multimodal_os import MultimodalOS; asyncio.run((lambda os=MultimodalOS(): os.initialize())())"
```

## Project structure

```
VantageOS/
├── assets/logo.svg          # brand mark
├── multimodal_os.py         # MultimodalOS — the only wiring layer (start here)
└── src/
    ├── core/                # MultimodalOrchestrator, MultimodalInput, ContextState
    ├── processors/          # voice / vision / gesture
    ├── context/             # ContextManager (sessions) + MemoryStore
    ├── actions/             # ActionExecutor + ToolRouter
    └── verticals/           # field_technician / clinician / creative / sales
```

## Prototype status — honest notes

This is a **v0.1.0 architectural prototype**: ML inference is canned placeholders (fixed STT transcript, one `equipment` detection @ 0.92, always-`point` gesture), tool handlers return stub dicts, and memory is in-process (persistence backends are no-ops). The value here is the **wiring**: session lifecycle, modality dispatch, context propagation, and the action/tool registries are real and extensible.

## Roadmap

- Real on-device models (wake word, lightweight detection) behind the processor interfaces
- Persistent memory backends (SQLite / Redis) in `MemoryStore`
- Sensor processor + streaming responses
- Vertical integrations (work-order systems, EHR, CRM) via `ToolRouter`
- Evaluation harness and conformance tests per vertical

## Contributing

Prototype stage — issues and PRs welcome. Keep the stdlib-only constraint, keep imports function-local in `multimodal_os.py` (avoids circulars), and run the verify commands above before pushing.

## License

MIT — see `LICENSE` (to be added) or use freely with attribution.
