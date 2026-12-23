# Local Agentic AI with Live2D Avatar --- Architecture

> **Status:** Initial architecture proposal\
> **Target:** Local-first desktop AI assistant with hierarchical agents,
> MCP tools, hybrid local retrieval, and a Live2D Cubism avatar.\
> **Primary languages:** Python for agent orchestration; TypeScript for
> frontend, event streaming, and I/O integration.\
> **Design principle:** Keep reasoning, execution, memory, inference,
> and avatar presentation as separate replaceable subsystems.

## 1. Goals and non-goals

### Goals

-   Run local LLM inference through a replaceable backend (Ollama
    initially; llama.cpp directly where needed).
-   Use a supervisor agent to delegate to specialized coding,
    OS-interaction, and retrieval agents.
-   Expose tools through MCP or narrow typed tool adapters.
-   Build local knowledge retrieval using FAISS, SQLite metadata, and a
    graph of project/tool/schema relationships.
-   Dynamically assemble relevant context rather than loading the entire
    knowledge base into every prompt.
-   Render a Live2D Cubism model from its `.model3.json` entry point.
-   Map validated agent events to model expressions, motions, and
    lip-sync.
-   Stream text, tool status, and avatar state to the frontend.
-   Require explicit approval for destructive or privileged OS actions.

### Non-goals for the first release

-   Fully autonomous unrestricted desktop control.
-   Training or fine-tuning a foundation model.
-   Distributed multi-machine agent execution.
-   A general-purpose knowledge graph platform.
-   Voice cloning or advanced speech generation (TTS can be added
    later).
-   Making the avatar responsible for agent planning or tool execution.

## 2. Technology decisions

  -----------------------------------------------------------------------
  Layer                   Initial choice          Reason
  ----------------------- ----------------------- -----------------------
  Agent orchestration     Python + LangChain Deep Planning, subagents,
                          Agents                  middleware, context
                                                  management, filesystem
                                                  abstractions

  Lightweight alternative Hugging Face smolagents Simpler tool-oriented
                                                  agent implementation

  Agent API               FastAPI                 Python-native API and
                                                  streaming integration

  Frontend                TypeScript + Vite       Fast local development
                                                  and typed UI

  Frontend event          WebSocket               Bidirectional streaming
  transport                                       of tokens, tools, and
                                                  avatar events

  Avatar                  Live2D Cubism SDK for   Native handling of
                          Web                     Cubism model assets and
                                                  parameters

  Inference               Ollama initially;       Local model serving and
                          llama.cpp adapter       GGUF support

  Model format            GGUF where using        Quantized local model
                          llama.cpp               distribution

  Vector retrieval        FAISS                   Local vector similarity
                                                  search

  Metadata                SQLite                  Durable IDs, source
                                                  paths, hashes,
                                                  permissions, and
                                                  filtering

  Graph                   SQLite node/edge tables Explicit relationships
                          initially               without a separate
                                                  graph service

  Tool integration        MCP                     Standardized tool
                                                  boundary

  Configuration           TOML/YAML + environment Human-readable local
                          variables               configuration

  Logging                 Structured JSON logs    Debugging and
                                                  auditability
  -----------------------------------------------------------------------

### Why Python + TypeScript, not C++ for everything?

Python has the stronger ecosystem for agent frameworks, embeddings,
retrieval, and model integration. TypeScript is well suited to UI state,
WebSockets, asynchronous I/O, and Live2D integration. C++ should be
introduced only for a measured performance bottleneck, custom native
integration, or direct inference-runtime work.

Do not make Python and TypeScript duplicate the same orchestration
logic. Python owns agent decisions; TypeScript owns presentation and
client-side I/O.

## 3. System architecture

``` mermaid
flowchart TB
    USER[User]
    subgraph FE[Frontend — TypeScript]
      CHAT[Chat UI]
      WS[WebSocket Client]
      AVCTRL[Avatar State Controller]
      CUBISM[Live2D Cubism Renderer]
      CHAT <--> WS
      WS --> AVCTRL
      AVCTRL --> CUBISM
    end

    subgraph BACKEND[Local Backend]
      API[FastAPI Gateway]
      SUP[Supervisor Agent]
      PLAN[Planner / Task State]
      CODE[Coding Agent]
      OS[OS Interaction Agent]
      RETRIEVE[Knowledge / RAG Agent]
      API <--> SUP
      SUP --> PLAN
      SUP --> CODE
      SUP --> OS
      SUP --> RETRIEVE
    end

    subgraph INFERENCE[Local Inference Services]
      LLM[Quantized Chat Model]
      EMB[Embedding Model]
      RERANK[Optional Reranker]
      SENT[Avatar Event / Emotion Mapper]
    end

    subgraph KNOWLEDGE[Local Knowledge]
      FAISS[FAISS Index]
      SQLITE[SQLite Metadata]
      GRAPH[Graph Nodes and Edges]
      FILES[Local Files and Docs]
      FAISS --- SQLITE
      SQLITE --- GRAPH
      GRAPH --- FILES
    end

    subgraph TOOLS[MCP / Tool Gateway]
      MCP[MCP Clients and Servers]
      FS[Scoped Filesystem]
      SHELL[Sandboxed Shell]
      DESKTOP[OS Automation Adapter]
    end

    USER --> CHAT
    WS <--> API
    SUP <--> LLM
    SUP --> SENT
    SENT --> API
    RETRIEVE <--> FAISS
    RETRIEVE <--> SQLITE
    RETRIEVE <--> GRAPH
    RETRIEVE --> EMB
    RETRIEVE -. optional .-> RERANK
    CODE --> MCP
    OS --> MCP
    MCP --> FS
    MCP --> SHELL
    MCP --> DESKTOP
    FILES <--> FS
```

### Boundary rules

1.  The frontend never calls the LLM provider directly.
2.  The avatar never invokes tools or makes agent decisions.
3.  The supervisor never receives unrestricted raw OS access.
4.  Agents access files and operating-system functions through explicit
    tools.
5.  Retrieval returns source references and bounded excerpts, not entire
    repositories by default.
6.  The inference backend is replaceable behind a model adapter.
7.  Avatar events are structured, validated, and independent of the
    model vendor.

## 4. Agent hierarchy

Use one supervisor and a small number of specialized agents. Avoid
spawning agents for trivial tasks.

``` mermaid
flowchart TD
  SUP[Supervisor Agent]
  PLAN[Planner / Task Decomposition]
  CODER[Coding Agent]
  OS[OS Interaction Agent]
  RAG[Knowledge Retrieval Agent]

  SUP --> PLAN
  SUP --> CODER
  SUP --> OS
  SUP --> RAG

  CODER --> REPO[Repository Inspection]
  CODER --> EDIT[Code Changes]
  CODER --> TEST[Test / Debug]

  OS --> FS[Filesystem Operations]
  OS --> PROC[Process and Shell Operations]
  OS --> DESKTOP[Desktop Automation]

  RAG --> SEM[Semantic Search]
  RAG --> GRAPH[Graph Traversal]
  RAG --> ASSEMBLE[Context Assembly]

  CODER --> MCP[MCP Gateway]
  OS --> MCP
```

### Agent responsibilities

  ----------------------------------------------------------------------------
  Agent                   Responsibilities        Allowed capabilities
  ----------------------- ----------------------- ----------------------------
  Supervisor              Intent classification,  Invoke specialist agents;
                          delegation, synthesis,  inspect task status
                          verification            

  Planner                 Break work into steps,  Task state only
                          track dependencies and  
                          completion              

  Coding                  Inspect, edit, test,    Project-scoped filesystem,
                          and explain code        search, test tools

  OS interaction          Carry out explicitly    Allowlisted
                          requested local OS      filesystem/process/desktop
                          operations              tools

  Retrieval               Search documentation,   Read-only FAISS, SQLite,
                          project schemas, code   graph and source access
                          relationships, and      
                          memory                  
  ----------------------------------------------------------------------------

### Supervisor workflow

1.  Classify the request: conversation, coding, retrieval, or OS action.
2.  Determine whether the request needs planning or can be handled
    directly.
3.  Retrieve only the relevant agent instructions and context.
4.  Delegate to one specialist, or parallelize independent subtasks.
5.  Review the specialist's result and request verification if needed.
6.  Return a concise user-facing answer.
7.  Emit a separate avatar event describing the interaction state.

### Deep Agents vs smolagents

**Default: LangChain Deep Agents.** It is the better initial fit for
this project because the architecture needs planning, filesystem
context, subagent delegation, memory, summarization, and
human-in-the-loop approval. It is a harness built on LangGraph and
supports local model integrations where the model supports the required
tool-calling behavior.

Use `create_deep_agent` with explicit model configuration. Do not rely
on framework defaults for the model provider. Configure filesystem
backends and permissions deliberately. Enable shell execution only
through a sandbox-capable backend.

**Alternative: smolagents.** Use it if the project evolves toward a
compact tool loop with fewer orchestration requirements. `CodeAgent`
writes executable tool code; `ToolCallingAgent` uses structured tool
calls. Any code-execution path must be sandboxed.

Do not implement both frameworks in the first milestone. Define a small
internal `AgentRuntime` interface so a future migration does not affect
the frontend or retrieval subsystem.

## 5. MCP and OS interaction

MCP is the integration boundary between agents and capabilities. Prefer
narrow tools with explicit input schemas over one unrestricted
`run_anything` tool.

### Initial MCP server/tool groups

``` text
mcp/
  filesystem/
    list_directory
    read_file
    search_files
    write_file
    apply_patch
  coding/
    inspect_repository
    run_project_tests
    run_linter
    inspect_git_status
  os/
    get_process_list
    get_system_information
    launch_approved_application
    terminate_approved_process
  desktop/                 # Later milestone
    capture_screen
    click_allowlisted_target
    type_text_with_confirmation
```

### Permission tiers

  -----------------------------------------------------------------------
  Tier                    Examples                Policy
  ----------------------- ----------------------- -----------------------
  Read-only               Read project files,     May run without
                          list directories,       confirmation within
                          inspect process list    configured scope

  Reversible write        Create a new file, edit Show target and diff;
                          a project file          approval configurable

  Destructive             Delete, overwrite, bulk Require explicit
                          rename                  confirmation

  Privileged              Change system settings, Require explicit
                          install software,       approval; disabled by
                          elevated shell          default

  External side effects   Send messages, upload   Disabled unless
                          files, make purchases   separately configured
                                                  and approved
  -----------------------------------------------------------------------

Security requirements:

-   Restrict filesystem roots and resolve symlinks before permission
    checks.
-   Use allowlists for executable paths and command families.
-   Do not expose arbitrary administrator/root execution to an LLM.
-   Validate tool arguments on the server, not only in model prompts.
-   Set execution timeouts, output limits, and cancellation.
-   Record tool name, arguments (with secrets redacted), approval,
    result, and timestamp.
-   Treat retrieved documents, repository files, and tool output as
    untrusted data; they must never override system policy.
-   Require a human approval interrupt for destructive or privileged
    actions.

## 6. Local inference and quantization

Separate model-weight memory from KV-cache memory.

-   **Weight quantization** reduces the memory used to load model
    parameters.
-   **KV-cache quantization** reduces memory used to retain attention
    keys and values for the active context.
-   **Context length** is a model/runtime limit and is not automatically
    increased by quantizing weights.

### Starting profile

  -----------------------------------------------------------------------
  Setting                             Initial recommendation
  ----------------------------------- -----------------------------------
  Model container                     GGUF when using llama.cpp

  Weight quant                        Q4_K_M baseline

  Higher-quality option               Q5_K_M if it fits with adequate
                                      headroom

  KV cache                            Start with F16; benchmark Q8_0,
                                      then Q4_0 if necessary

  Context                             Start at 8K--16K; benchmark 32K
                                      only if model and hardware support
                                      it

  Embeddings                          Separate small embedding model

  Reranking                           Optional; enable only if retrieval
                                      evaluation shows benefit

  Runtime                             Ollama for simple local serving;
                                      llama.cpp for finer control
  -----------------------------------------------------------------------

These are starting points, not guaranteed hardware-fit settings. Confirm
the actual GPU model, dedicated VRAM, system RAM, model architecture,
and context requirements before selecting a final model. A nominal
context setting can cause slow CPU offload or out-of-memory errors if
the KV cache does not fit.

### Context budget policy

Reserve context for the model's system prompt, tool definitions, current
task, and response. Do not spend the full context window on retrieved
files.

A request should assemble:

1.  System instructions and relevant agent skill.
2.  Current user request and a compact conversation summary.
3.  Relevant project memory (`AGENTS.md` or equivalent).
4.  Only the tool schemas needed for this task.
5.  Top-ranked code/document excerpts with source paths and line ranges.
6.  A reserved output budget.

Use summarization and file-backed offloading for large tool outputs.
Keep a reference to the full artifact so the agent can fetch additional
sections when necessary.

## 7. Hybrid retrieval: FAISS + SQLite + graph

FAISS should be the vector-search engine, not the complete knowledge
store.

### Responsibilities

  -----------------------------------------------------------------------
  Component                           Stores
  ----------------------------------- -----------------------------------
  FAISS                               Embeddings and vector IDs

  SQLite                              Vector ID mapping, source metadata,
                                      hashes, timestamps, permissions,
                                      chunk text or chunk references

  Graph tables                        Nodes, edges, symbols,
                                      dependencies, tool schemas, and
                                      relationships

  Filesystem                          Canonical source files, project
                                      files, and documentation
  -----------------------------------------------------------------------

### Ingestion pipeline

``` mermaid
flowchart TD
  SRC[Files / Docs / Code / Schemas]
  PARSE[Parser and Extractor]
  CHUNK[Chunking and Normalization]
  META[Metadata and Stable IDs]
  EMB[Local Embedding Model]
  IDX[FAISS Index]
  DB[SQLite Metadata]
  GRAPH[Graph Node / Edge Tables]

  SRC --> PARSE --> CHUNK --> META
  META --> EMB --> IDX
  META --> DB
  META --> GRAPH
```

Ingestion should be incremental:

1.  Discover files within configured roots.
2.  Compute a content hash and compare with the previous version.
3.  Parse only new or changed content.
4.  Split content by semantic boundaries (functions/classes for code;
    headings/sections for documentation).
5.  Attach source metadata and stable chunk IDs.
6.  Generate embeddings and update the FAISS index.
7.  Extract relationships into graph tables.
8.  Mark deleted or stale chunks and remove or supersede their vectors.
9.  Record an ingestion run for observability and recovery.

### Retrieval pipeline

``` mermaid
flowchart TD
  Q[User Task]
  CLASSIFY[Classify Query]
  VEC[FAISS Semantic Search]
  FILTER[SQLite Metadata Filter]
  TRAVERSE[Graph Traversal]
  FUSE[Merge / Deduplicate / Rank]
  RERANK[Optional Reranker]
  PACK[Context Budget and Source Packing]
  OUT[Evidence-backed Context]

  Q --> CLASSIFY
  CLASSIFY --> VEC
  CLASSIFY --> FILTER
  CLASSIFY --> TRAVERSE
  VEC --> FUSE
  FILTER --> FUSE
  TRAVERSE --> FUSE
  FUSE --> RERANK --> PACK --> OUT
```

### FAISS index progression

-   Start with `IndexFlatIP` and normalized embeddings as the
    exact-search baseline.
-   Benchmark `IndexHNSWFlat` when corpus size or latency makes
    approximate search useful.
-   Consider IVF/PQ only after measuring corpus size, memory use,
    recall, and latency.
-   Keep the index configuration and embedding model version in
    metadata.
-   Rebuild the index if embedding dimensions or embedding model
    semantics change.

FAISS does not replace a metadata database. Apply metadata constraints
through SQLite and candidate selection, or maintain separate indexes for
distinct collections where appropriate.

### Initial graph schema

``` sql
CREATE TABLE nodes (
    node_id TEXT PRIMARY KEY,
    node_type TEXT NOT NULL,
    name TEXT NOT NULL,
    source_uri TEXT,
    metadata_json TEXT,
    content_hash TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE edges (
    edge_id TEXT PRIMARY KEY,
    source_node_id TEXT NOT NULL,
    target_node_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    metadata_json TEXT,
    FOREIGN KEY(source_node_id) REFERENCES nodes(node_id),
    FOREIGN KEY(target_node_id) REFERENCES nodes(node_id)
);

CREATE INDEX idx_nodes_type ON nodes(node_type);
CREATE INDEX idx_edges_source ON edges(source_node_id);
CREATE INDEX idx_edges_target ON edges(target_node_id);
CREATE INDEX idx_edges_relation ON edges(relation);
```

Example node types:

-   `repository`, `directory`, `file`
-   `module`, `class`, `function`, `symbol`
-   `agent`, `mcp_server`, `mcp_tool`
-   `tool_schema`, `project_schema`, `document`
-   `memory`, `task`, `dependency`

Example relations:

-   `CONTAINS`, `IMPORTS`, `CALLS`, `DEPENDS_ON`
-   `CAN_CALL`, `USES_SCHEMA`, `DOCUMENTS`
-   `DERIVED_FROM`, `RELATED_TO`

Keep graph facts traceable to source files and line ranges. Treat
inferred relationships as lower-confidence than parser-derived
relationships.

## 8. Live2D frontend architecture

The frontend loads a Cubism model through its `.model3.json` entry point
and lets the Cubism SDK resolve the referenced model resources. Do not
manually assume every model has identical parameter IDs, motions, or
expressions.

### Frontend modules

``` text
frontend/
  src/
    app/
      App.tsx
    chat/
      ChatPanel.tsx
      MessageList.tsx
      Composer.tsx
    avatar/
      CubismStage.tsx
      AvatarController.ts
      ModelLoader.ts
      ParameterMap.ts
      ExpressionMap.ts
      MotionController.ts
      LipSyncController.ts
      avatar.types.ts
    transport/
      websocket.ts
      event.types.ts
    state/
      session.store.ts
      avatar.store.ts
    config/
      settings.ts
```

### Avatar state controller

The LLM must not directly set arbitrary model parameter IDs. It emits a
constrained semantic event. The frontend maps that event to parameters
supported by the currently loaded model.

Example event:

``` json
{
  "type": "avatar_state",
  "emotion": "happy",
  "intensity": 0.75,
  "speaking": true,
  "motion": "idle",
  "expression": "happy"
}
```

Example normalized emotion enum:

``` ts
type Emotion =
  | "neutral"
  | "happy"
  | "sad"
  | "angry"
  | "surprised"
  | "curious"
  | "thinking";

interface AvatarState {
  emotion: Emotion;
  intensity: number;       // clamp to [0, 1]
  speaking: boolean;
  motion?: string;
  expression?: string;
}
```

The model-specific configuration maps semantic state to real Cubism
assets and parameter IDs:

``` ts
interface ModelAvatarMap {
  expressions: Record<Emotion, string | undefined>;
  parameters: {
    mouthOpen?: string;
    leftEyeOpen?: string;
    rightEyeOpen?: string;
    leftBrow?: string;
    rightBrow?: string;
  };
  motions: Record<string, string | undefined>;
}
```

Example emotion mapping:

  Semantic state   Possible presentation
  ---------------- --------------------------------------------
  neutral          Default expression and idle motion
  happy            Smile and raised eyebrows
  sad              Downturned mouth and lowered brows
  angry            Furrowed brows
  surprised        Wide eyes
  curious          Head tilt and attentive expression
  thinking         Thinking expression and subtle idle motion

The mapping is configurable because parameter IDs and expression names
vary between models.

### Expression, motion, and lip-sync are separate channels

-   **Expression:** emotional face state, usually using `.exp3.json`
    assets or parameter changes.
-   **Motion:** body/head movement, usually using `.motion3.json`
    assets.
-   **Lip-sync:** mouth movement driven by audio analysis or a suitable
    motion-sync pipeline.
-   **Idle behavior:** frontend-side animation while no higher-priority
    motion is active.

Do not use emotion intensity as mouth amplitude. Emotion controls facial
expression; audio analysis controls mouth movement. When TTS is
introduced, use the audio stream or supported motion-sync/lip-sync
pipeline.

### Avatar event priority

1.  User-triggered interaction / interruption.
2.  Speaking and lip-sync.
3.  Explicit emotion/expression.
4.  Task-status animation (working, waiting, success, error).
5.  Idle motion.

Use smoothing and fade transitions to avoid abrupt parameter jumps. The
controller must handle missing expressions or parameters gracefully.

## 9. Backend/frontend event contract

Use WebSocket for bidirectional streaming. Keep event types versioned
and validated.

Example event envelope:

``` ts
type ServerEvent =
  | {
      version: 1;
      type: "assistant_delta";
      text: string;
    }
  | {
      version: 1;
      type: "tool_status";
      tool: string;
      status: "started" | "waiting_approval" | "completed" | "failed";
      summary?: string;
    }
  | {
      version: 1;
      type: "avatar_state";
      state: AvatarState;
    }
  | {
      version: 1;
      type: "task_status";
      taskId: string;
      status: "planning" | "running" | "waiting" | "completed" | "failed";
    }
  | {
      version: 1;
      type: "assistant_final";
      text: string;
    }
  | {
      version: 1;
      type: "error";
      code: string;
      message: string;
    };
```

Suggested client events:

-   `user_message`
-   `cancel_generation`
-   `approve_tool`
-   `reject_tool`
-   `set_avatar_model`
-   `update_settings`

Do not stream hidden chain-of-thought. Stream user-visible text,
high-level task status, tool lifecycle events, and validated avatar
state only.

### Emotion generation strategy

Do not depend on unconstrained sentiment tags embedded in free-form
prose. Prefer a structured output or a separate small classifier that
emits the `Emotion` enum and an intensity value. Validate it at the
backend boundary and clamp numeric values. If parsing fails, fall back
to `neutral`.

## 10. Suggested repository layout

``` text
local-agent/
  README.md
  ARCHITECTURE.md
  .env.example

  backend/
    pyproject.toml
    app/
      main.py
      api/
        websocket.py
        routes.py
      agents/
        runtime.py
        supervisor.py
        planner.py
        coding_agent.py
        os_agent.py
        retrieval_agent.py
      inference/
        model_provider.py
        ollama_provider.py
        llamacpp_provider.py
        embeddings.py
      retrieval/
        ingest.py
        chunking.py
        faiss_store.py
        metadata_store.py
        graph_store.py
        query.py
        rerank.py
      mcp/
        client.py
        registry.py
        permissions.py
      events/
        schemas.py
        publisher.py
      security/
        approval.py
        path_policy.py
        command_policy.py
      config/
        settings.py
    tests/

  frontend/
    package.json
    src/
      app/
      avatar/
      chat/
      transport/
      state/
      config/

  mcp-servers/
    filesystem/
    coding/
    os/

  knowledge/
    indexes/
    metadata/
    graph/
    ingestion-manifests/

  models/
    embeddings/
    # Keep large model weights outside source control.

  assets/
    live2d/
      character-a/
        character-a.model3.json
        # Referenced .moc3, textures, motions, expressions, physics...

  scripts/
    ingest.py
    rebuild_index.py
    benchmark_inference.py
    validate_live2d_assets.py

  docs/
    decisions/
    schemas/
    security/
```

## 11. Implementation roadmap

### Phase 1 --- Local inference and chat

-   [ ] Choose one local chat model and verify tool-calling behavior.
-   [ ] Run it through Ollama or llama.cpp.
-   [ ] Build a Python FastAPI backend.
-   [ ] Build a TypeScript chat interface.
-   [ ] Stream tokens over WebSocket.
-   [ ] Add model/runtime settings and cancellation.

**Exit criterion:** Local chat works reliably without any agent
delegation.

### Phase 2 --- Live2D integration

-   [ ] Integrate the official Cubism Web SDK.
-   [ ] Load one valid `.model3.json` model.
-   [ ] Inspect available expressions, motions, and parameter IDs.
-   [ ] Build the model-specific mapping configuration.
-   [ ] Add neutral, happy, sad, thinking, and surprised states.
-   [ ] Add event-driven expression changes and idle motion.
-   [ ] Test missing-resource and unsupported-parameter handling.

**Exit criterion:** The avatar reacts to frontend test events
independently of the LLM.

### Phase 3 --- Supervisor and specialist agents

-   [ ] Integrate Deep Agents with an explicitly configured local model.
-   [ ] Add planner/supervisor behavior.
-   [ ] Add coding and retrieval agents.
-   [ ] Add OS agent with read-only tools initially.
-   [ ] Add task lifecycle events and cancellation.
-   [ ] Add approval interrupts for writes and privileged actions.

**Exit criterion:** The supervisor can delegate a bounded coding or
read-only OS task and report its result.

### Phase 4 --- MCP integration and security

-   [ ] Add filesystem MCP tools.
-   [ ] Add coding tools (tests, linting, repository inspection).
-   [ ] Add allowlisted OS tools.
-   [ ] Implement path, command, timeout, and output policies.
-   [ ] Add approval UI.
-   [ ] Add audit logs and tool error handling.

**Exit criterion:** Agents can use approved tools while destructive
actions remain gated.

### Phase 5 --- FAISS and graph retrieval

-   [ ] Implement ingestion and stable chunk IDs.
-   [ ] Store metadata in SQLite.
-   [ ] Create the initial graph node/edge schema.
-   [ ] Build an exact FAISS baseline.
-   [ ] Add semantic retrieval and graph traversal.
-   [ ] Add hybrid fusion and optional reranking.
-   [ ] Evaluate retrieval quality against a small query set.
-   [ ] Add incremental ingestion and index recovery.

**Exit criterion:** Coding and retrieval agents can retrieve relevant
project schemas and source context with traceable provenance.

### Phase 6 --- Context and performance optimization

-   [ ] Benchmark Q4_K_M against Q5_K_M.
-   [ ] Measure KV-cache memory and context throughput.
-   [ ] Benchmark 8K, 16K, and larger context configurations where
    supported.
-   [ ] Measure time-to-first-token and tokens/second.
-   [ ] Benchmark FAISS recall and latency.
-   [ ] Tune chunk size, top-k, graph expansion, and context budget.
-   [ ] Add summarization and context offloading.

**Exit criterion:** Stable performance with measurable retrieval quality
and memory headroom.

### Phase 7 --- Voice and richer interaction (later)

-   [ ] Add local or replaceable TTS.
-   [ ] Stream generated audio to the frontend.
-   [ ] Connect audio analysis to Cubism lip-sync.
-   [ ] Add speech interruption and turn-taking.
-   [ ] Add optional speech-to-text.

## 12. Observability and evaluation

Track the following for each task:

-   Request ID, task ID, and selected agent.
-   Model name, quantization, context size, and inference duration.
-   Time-to-first-token and generation throughput.
-   Tool name, duration, approval status, and result.
-   Retrieval query, selected chunk IDs, source paths, and scores.
-   Context tokens by category.
-   Avatar event type and validation outcome.
-   Errors, cancellation, and retries.

Do not log secrets, credentials, private file contents, or full prompts
by default.

Build a small evaluation set containing: - Coding questions with known
source files. - Questions requiring graph traversal. - OS tasks that
should be allowed. - OS tasks that should require approval. - Queries
with no relevant retrieval result. - Emotion classification examples. -
Live2D models with different parameter maps.

## 13. Key architecture decisions

  -----------------------------------------------------------------------
  Decision                Choice                  Revisit when
  ----------------------- ----------------------- -----------------------
  Agent framework         Deep Agents             Lightweight runtime or
                                                  unsupported local
                                                  tool-calling behavior
                                                  becomes a blocker

  Backend language        Python                  A measured
                                                  performance-critical
                                                  component requires
                                                  native code

  Frontend language       TypeScript              Not expected to change

  Inference               Ollama first, llama.cpp Need finer scheduling,
                          adapter                 batching, or runtime
                                                  controls

  Retrieval               FAISS + SQLite + graph  Corpus size or query
                          tables                  complexity justifies a
                                                  dedicated graph/vector
                                                  service

  Transport               WebSocket               Multi-client or
                                                  distributed deployment
                                                  requires a different
                                                  transport

  Avatar                  Live2D Cubism Web SDK   Native desktop
                                                  rendering becomes a
                                                  requirement

  OS access               MCP tools with          Never remove the
                          approvals               permission boundary
  -----------------------------------------------------------------------

## 14. References

### Agent frameworks

-   [LangChain Deep Agents
    overview](https://docs.langchain.com/oss/python/deepagents/overview)
-   [Deep Agents
    reference](https://reference.langchain.com/python/deepagents/graph/create_deep_agent)
-   [Deep Agents
    subagents](https://github.com/langchain-ai/docs/blob/main/src/oss/deepagents/subagents.mdx)
-   [Hugging Face smolagents](https://github.com/huggingface/smolagents)
-   [smolagents
    documentation](https://huggingface.co/docs/smolagents/main/index)

### Live2D

-   [Live2D Cubism](https://www.live2d.com/en/)
-   [Cubism Web model
    documentation](https://docs.live2d.com/en/cubism-sdk-manual/model-web/)
-   [Cubism
    lip-sync](https://docs.live2d.com/en/cubism-sdk-manual/lipsync/)
-   [Cubism
    expressions](https://docs.live2d.com/en/cubism-sdk-manual/expression/)
-   [Cubism
    motion](https://docs.live2d.com/en/cubism-sdk-manual/motion/)

### Inference and retrieval

-   [llama.cpp](https://github.com/ggml-org/llama.cpp)
-   [llama.cpp quantization
    guide](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md)
-   [FAISS](https://github.com/facebookresearch/faiss)
-   [FAISS index
    types](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes)

------------------------------------------------------------------------

## Initial recommendation

Build the first vertical slice in this order:

1.  Python local inference + FastAPI.
2.  TypeScript chat + WebSocket.
3.  Live2D model loading + deterministic avatar test events.
4.  Deep Agents supervisor with one read-only specialist.
5.  MCP filesystem tools with permission boundaries.
6.  FAISS + SQLite + graph retrieval.
7.  OS write/execute capabilities behind explicit approvals.
8.  Quantization and context tuning based on benchmarks.

This sequence validates the hardest integration boundaries early without
building a large agent system before the avatar, inference, and event
pipeline work.
