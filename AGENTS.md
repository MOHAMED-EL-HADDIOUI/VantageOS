# AGENTS.md — VantageOS v1 (multimodal runtime)

Implemented runtime, not a prototype. 67 pytest tests, ruff + mypy clean.

## Entry points

- `multimodal_os.py: MultimodalOS` (SDK) and `vantageos.py` alias (`from vantageos import MultimodalOS`, `python -m vantageos …`).
- `src/cli/main.py` (`vantageos` console script): `demo|session|health|tools|verticals|eval|bench|serve`.
- `src/api/app.py:create_app(runtime)` — FastAPI + WebSocket, same domain runtime as SDK.
- Flow: `MultimodalOS(config)` → `await initialize()` → `start_session` → `process_voice/vision/gesture/sensor` / `execute_action` → `shutdown()`.

## Init order (in `initialize()`)

`Settings.load` → `MemoryStore` (storage from settings) → `ContextManager` →
`MultimodalOrchestrator` → `ActionExecutor` + `ToolRouter` → 4 default actions →
`build_catalog` (38 domain tools) → 4 processors registered → LLM provider.
All public methods raise before init (`InitializationError`); `process_input` raises when not running.

## Architecture notes (non-obvious)

- **Two registries**: orchestrator `action_handlers` (legacy, usually empty) vs `ActionExecutor` (real). Processor `.actions` are hints; the real path is pipeline: observation → `MultimodalFusionEngine` → `intent.parse` → `enrich` → `planner.plan` → `_run_plan` (tools/actions/approvals/memory).
- **Context duality**: `SessionContext` (canonical) vs `ContextState` (ephemeral bridge for processors). Always pass `session_id`; unknown IDs raise `SessionError`.
- **Handlers receive `**payload`** with `payload['context']` injected; may be sync or async. Never let observability break execution (see `_emit` guards).
- **Approvals**: high-risk/external steps create `ApprovalRequest`, stash remaining plan in `_pending_plans[approval_id]`, return `awaiting_approval`. `approve_action` resumes with `idempotency_key={session}:{approval}`. Double-decide raises `ApprovalDeniedError`.
- **Planner needs**: `EnrichedIntent.text` (raw transcript for draft content), `entity()` checks intent then fused. ID-less diagnosis returns a `show_information` clarification step — by design, don't "fix" it to guess.
- **Permissions**: `_execution_context` grants `default_permissions(vertical)`; writes require them. `order_part` additionally needs approval.
- **Rate limiter** uses `time.monotonic()` (loop-free). Tool schema failures raise `ToolError`; runtime failures return failed `ToolResult`.
- **Mocks are honest**: local providers validate structured frames; raw bytes without a model return empty/error, never canned 0.92s. Only `Mock*` providers synthesize data (`provenance="mock"`).

## Verify (all must pass)

```powershell
python -m pytest -q
python -m ruff check .; python -m ruff format --check .
python -m mypy src
python -m vantageos demo field-technician
python -m vantageos eval
```

CI (`.github/workflows/ci.yml`): py3.10–3.12 × install/lint/typecheck/tests/demo/eval. No external API keys anywhere in the matrix.
