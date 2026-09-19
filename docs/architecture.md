# VantageOS Architecture

## Runtime flow

```mermaid
flowchart TD
    U[User] --> V[Voice] & VI[Vision] & G[Gesture] & S[Sensor]
    V & VI & G & S --> P[Processors\nprovider-based]
    P --> F[Fusion Engine\ndedup · conflicts · active object]
    F --> C[Session Context\ntask · history · approvals]
    C --> I[Intent Engine\nlocal rules + entities]
    I --> R[Reasoning\nenrichment]
    R --> PL[Planner\nexplicit ActionPlan]
    PL --> PO[Policy Engine\nREAD / WRITE / HIGH_RISK / EXTERNAL]
    PO -->|needs approval| AP[Approval Manager\npending → approved/rejected]
    AP --> T[Tool Router\nschema · permissions · rate limit · timeout]
    PO -->|read/low-risk| T
    T --> A[Action Executor\nlifecycle · idempotency · retries]
    A --> M[Memory\n episodic · semantic · task + SQLite]
    M --> C
```

## Provider architecture

```mermaid
flowchart TD
    RT[Core Runtime] --> LLM[LLM Provider\nmock · openai_compatible]
    RT --> SP[Speech Provider\nmock · local · openai_compatible]
    RT --> VP[Vision Provider\nmock · local · http]
    RT --> GP[Gesture Provider\nmock · local]
    RT --> MEM[Memory Backend\nmemory · sqlite]
    MEM --> RET[Retriever\nexact · metadata · keyword\n→ vector-ready]
```

## Session architecture

```mermaid
flowchart TD
    U[User] --> S[Session\nuuid · vertical · TTL]
    S --> C[Context]
    C --> T[Task\ncurrent + state]
    C --> O[Observations\nfused multimodal]
    C --> M[Memory\nisolated by session/user]
    C --> A[Actions\nhistory + statuses]
    C --> E[Evidence\nprovenance everywhere]
    C --> P[Pending approvals]
```

## Approval lifecycle

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> AWAITING_APPROVAL: high-risk / external
    PROPOSED --> EXECUTING: read / low-risk
    AWAITING_APPROVAL --> APPROVED: approve
    AWAITING_APPROVAL --> REJECTED: reject
    AWAITING_APPROVAL --> EXPIRED: TTL
    APPROVED --> EXECUTING: resume plan
    EXECUTING --> SUCCEEDED
    EXECUTING --> FAILED
    EXECUTING --> CANCELLED: cancelled
    REJECTED --> [*]
    EXPIRED --> [*]
```

## Event vocabulary

`input.received · processor.started · processor.completed · context.updated ·
intent.detected · plan.created · tool.called · tool.completed ·
approval.requested · approval.decided · action.started · action.completed ·
memory.written · error`

Consumers: session event trail, metrics, WebSocket stream (`/ws/sessions/{id}`).
