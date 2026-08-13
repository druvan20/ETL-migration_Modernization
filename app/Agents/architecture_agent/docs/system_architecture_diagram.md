# ETL Migration Intelligence System Architecture Diagram

```mermaid
flowchart TB
    User["User / Migration Engineer"]

    subgraph API["Pipeline Interface"]
        FastAPI["FastAPI Pipeline API<br/>start / status / resume / HITL decision"]
        Bootstrap["Bootstrap Layer<br/>create workspace<br/>initialize MigrationContext<br/>set entry/stop agent"]
    end

    subgraph Control["LangGraph Control Plane"]
        Orchestrator["High-Level Orchestrator<br/>async execution<br/>routing decisions<br/>rework decisions"]
        Nodes["Thin Node Wrappers<br/>agent_1_node<br/>agent_2_node<br/>agent_3_node<br/>agent_4_node<br/>agent_5_node"]
        Validation["Validation Layer<br/>state validation<br/>schema checks<br/>artifact ownership"]
    end

    subgraph State["Shared State And Persistence"]
        Context["MigrationContext / Global State<br/>run status<br/>artifact refs<br/>confidence<br/>gates<br/>errors"]
        Store["Workspace Persistence<br/>state.json<br/>hitl_log.jsonl<br/>output artifacts"]
        Observability["Observability<br/>LangSmith / Phoenix / OpenTelemetry<br/>spans, traces, diagnostics"]
    end

    subgraph Agents["Migration Agents"]
        A1["Agent 1: Analyze Code<br/>source inventory<br/>lineage<br/>business rules<br/>analysis report"]
        A2["Agent 2: Document Code<br/>technical spec<br/>functional spec<br/>metadata sidecar"]
        A3["Agent 3: Future-State Analysis<br/>target options<br/>workload profile<br/>risks<br/>recommendations"]
        A4["Agent 4: Architecture<br/>migration plan<br/>topology<br/>ADRs<br/>build spec"]
        A5["Agent 5: ETL Developer<br/>PySpark<br/>DAGs<br/>Terraform<br/>tests"]
    end

    subgraph HITL["Human-In-The-Loop Gates"]
        G2["Documentation Review<br/>approve / rework / reject"]
        G3["Business Review<br/>approve / rework / reject"]
        G4["Architecture Review<br/>approve / rework / reject"]
        G5["Implementation Review<br/>approve / rework / reject"]
    end

    subgraph Outputs["Final Migration Package"]
        Package["Completed Migration Package<br/>analysis<br/>specs<br/>future-state brief<br/>migration plan<br/>build spec<br/>generated code<br/>validation reports"]
        Blocked["Rejected / Blocked Run"]
    end

    User --> FastAPI --> Bootstrap --> Context
    Bootstrap --> Store
    FastAPI --> Orchestrator

    Orchestrator <--> Context
    Context --> Store
    Orchestrator --> Nodes
    Orchestrator --> Observability

    Nodes --> A1 --> Validation --> Context
    Nodes --> A2 --> Validation
    Nodes --> A3 --> Validation
    Nodes --> A4 --> Validation
    Nodes --> A5 --> Validation

    Context -. "artifact refs and typed handoff" .-> A2
    Context -. "technical + functional specs" .-> A3
    Context -. "future-state brief + specs" .-> A4
    Context -. "build spec + approved plan" .-> A5

    A2 --> G2
    G2 -->|"approve"| A3
    G2 -->|"documentation rework"| A2
    G2 -->|"source analysis rework"| A1
    G2 -->|"reject"| Blocked

    A3 --> G3
    G3 -->|"approve"| A4
    G3 -->|"business rework"| A3
    G3 -->|"reject"| Blocked

    A4 --> G4
    G4 -->|"approve"| A5
    G4 -->|"architecture rework"| A4
    G4 -->|"business rework"| A3
    G4 -->|"reject"| Blocked

    A5 --> G5
    G5 -->|"approve"| Package
    G5 -->|"implementation rework"| A5
    G5 -->|"architecture rework"| A4
    G5 -->|"reject"| Blocked
```

## Runtime Path

```text
User
  -> Pipeline API
  -> Bootstrap
  -> LangGraph Orchestrator
  -> Thin Node Wrapper
  -> Agent
  -> Validation
  -> MigrationContext
  -> Persistence
```

## Key Idea

Agents do not call each other directly. The orchestrator owns execution order,
state transitions, validation, human review gates, retry behavior, and rework
routing. Agent-to-agent dependencies are carried through typed artifact
references in `MigrationContext`.
