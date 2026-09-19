# AGENTS.md — VantageOS (Voice-First Multimodal OS)

Prototype-stage pure-Python repo. No build system, dependencies, tests, linters, or CI — only stdlib (`asyncio`, `dataclasses`, `logging`, `uuid`, `datetime`, `json`).

## Entry point

- `multimodal_os.py: MultimodalOS` is the only wiring layer. `src/__init__.py` re-exports just the orchestrator pieces.
- Typical usage: `MultimodalOS(config)` → `await initialize()` → `await start_session(user_id, vertical)` → `process_voice/vision/gesture(...)` / `execute_action(...)` → `await shutdown()`.
- Everything is `async` and must run inside a running event loop (e.g. `asyncio.run(...)`).

## Init order matters

`MultimodalOS.initialize()` must run before anything else (all public methods raise `RuntimeError` otherwise). Order inside it:
1. `MemoryStore.initialize()` → 2. `ContextManager.initialize(memory_store)` → 3. `MultimodalOrchestrator.initialize()` (sets `_running=True`; `process_input` raises without it) → 4. register 4 default actions → 5. init + `register_processor` for `voice`/`vision`/`gesture`.
- `ActionExecutor` / `ToolRouter` have no `initialize()` — construction is enough.

## Architecture (5 packages under `src/`)

- `core/orchestrator.py` — central dispatcher. `process_input(MultimodalInput)` looks up processor by `input_data.modality` string (`'voice'|'vision'|'gesture'|'sensor'`), returns `None` if unregistered, then runs `result.actions` through `action_handlers` (note: this registry is separate from `ActionExecutor` and empty by default).
- `processors/` — `VoiceProcessor`, `VisionProcessor`, `GestureProcessor` all share `async process(input_data: MultimodalInput, context_state) -> *Result` (each result has `.actions: list`). Voice accepts raw `str` as already-transcribed text, else treats content as audio bytes.
- `context/` — two different context types: `ContextManager.SessionContext` (canonical, keyed by uuid `session_id`, TTL default 3600s via `config['context_ttl']`) vs `Orchestrator.ContextState` (ephemeral). `MultimodalOS.process_*` bridges them by building an ad-hoc `ContextState` via `type(...)` when `session_id` is passed — pass `session_id` to keep `user_id`/`vertical`/task context, or the orchestrator silently starts an anonymous session.
- `actions/action_executor.py` — `execute(action={'type','payload'}, context, confirmed)`. Handlers are called as `handler(**payload)` with `payload['context']` injected; may be sync or async. Enforces `timeout_seconds` (default 30) via `asyncio.wait_for` and `requires_confirmation`. Only 4 actions pre-registered: `show_information`, `navigate_to`, `query_data`, `send_notification`.
- `actions/tool_router.py` — `route(tool_name, input_data, context)`. If `tool.requires_auth`, `context` must contain `{'authenticated': True}` or it raises. Rate limiting uses `asyncio.get_event_loop().time()` — needs a running loop.
- `verticals/` (`field_technician`, `clinician`, `creative`, `sales`) — declarative only: `*Config` dataclass + `get_*_actions()` / `get_*_tools()` + workflow dict. Nothing auto-registers; wire manually via `action_executor.register_action(...)` / `tool_router.register_tool(ToolDefinition(...))`.

## Stubs — do not treat as real

- All ML inference is canned placeholders: voice STT/NLU, vision `_detect_objects` (always one `equipment` @ 0.92), gesture `_recognize_gesture` (always `point` @ 0.92), cloud fallbacks, `MemoryStore._load_from_persistence` / `save_to_persistence` (`pass` — `persistence_backend` config key is a stub; all memory is in-process dicts).
- `database_query`, `api_call`, etc. in `tool_router.py` and `show_information` et al. in `action_executor.py` return empty stub dicts.

## Conventions / gotchas

- Config is a plain nested dict on `MultimodalOS(config)` with keys `memory`, `context`, `orchestrator`, `actions`, `tools`, `voice`, `vision`, `gesture`. No env files, no validation — missing keys fall back to defaults.
- History caps: conversation history trimmed 100→50, `to_dict()` keeps last 10, `get_relevant_context()` keeps last 5. Sessions expire silently (`get_session` returns `None`); call `cleanup_expired_sessions()` / `end_session()` (which calls sync `save_session_summary`) to persist.
- Imports are function-local in `multimodal_os.py` (e.g. `initialize`, `_register_default_actions`) — keep that pattern to avoid circulars between root module and `src.*`.
- Duplicate `from typing import ...` lines at top and inside methods are intentional-ish; harmless.

## Verify changes (no test suite)

```powershell
python -m py_compile multimodal_os.py src/core/orchestrator.py src/context/context_manager.py src/context/memory_store.py src/actions/action_executor.py src/actions/tool_router.py src/processors/voice_processor.py src/processors/vision_processor.py src/processors/gesture_processor.py
python -c "import asyncio; from multimodal_os import MultimodalOS; asyncio.run((lambda os=MultimodalOS(): os.initialize())())"
```
