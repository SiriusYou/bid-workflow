# Real-Time Collaboration Stack - Visual Architecture

**Companion Document**: `README-collaboration-stack.md`
**Purpose**: Visual reference for system architecture, data flow, and deployment topology

---

## System Architecture Diagram

### Layer 1: Client Architecture (React Frontend)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        REACT APPLICATION                                 │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    Document Viewer Component                      │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │   Rendered Document (PDF/HTML)                             │  │  │
│  │  │   • Highlights overlay (range-based CSS)                   │  │  │
│  │  │   • Inline comment markers (absolute positioned)           │  │  │
│  │  │   • User cursors (real-time presence from Awareness)       │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                Annotation Panel (Right Sidebar)                   │  │
│  │  • List of all annotations (sorted by position/timestamp)        │  │
│  │  • Filters: By reviewer, By status (open/resolved)              │  │
│  │  • Thread view for replies (Y.Array)                            │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                   Yjs Document (In-Memory)                        │  │
│  │                                                                    │  │
│  │  const ydoc = new Y.Doc();                                       │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Y.Map<annotationId, Annotation>                           │  │  │
│  │  │  {                                                          │  │  │
│  │  │    "ann-1696888800-abc123": {                              │  │  │
│  │  │      userId: "reviewer-legal-01",                          │  │  │
│  │  │      userName: "Zhang Wei (Legal)",                        │  │  │
│  │  │      type: "comment",                                      │  │  │
│  │  │      text: "此条款与招标文件第3.2节冲突",                      │  │  │
│  │  │      range: { start: 450, end: 520 },                      │  │  │
│  │  │      status: "open",                                        │  │  │
│  │  │      createdAt: 1696888800000,                             │  │  │
│  │  │      updatedAt: 1696888800000                              │  │  │
│  │  │    }                                                        │  │  │
│  │  │  }                                                          │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Y.Array<CommentThread>                                    │  │  │
│  │  │  [                                                          │  │  │
│  │  │    {                                                        │  │  │
│  │  │      annotationId: "ann-1696888800-abc123",                │  │  │
│  │  │      replyId: "reply-1696889000-xyz789",                   │  │  │
│  │  │      userId: "reviewer-tech-02",                           │  │  │
│  │  │      text: "已更新,请复审"                                    │  │  │
│  │  │    }                                                        │  │  │
│  │  │  ]                                                          │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Awareness (Ephemeral State)                               │  │  │
│  │  │  • User presence: [user1, user2, user3]                    │  │  │
│  │  │  • Cursor positions: { user1: {line: 12, col: 5}, ... }   │  │  │
│  │  │  • User colors: { user1: "#FF6B6B", ... }                  │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                Socket.io Provider (y-socket.io)                   │  │
│  │  • Auto-sync Y.Doc updates to server                             │  │
│  │  • Broadcast awareness (presence) to other clients               │  │
│  │  • Reconnection on network failure (exponential backoff)         │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│                              ↕ WebSocket (WSS)                          │
└──────────────────────────────────────────────────────────────────────────┘
```

---

### Layer 2: Backend Architecture (Node.js WebSocket Server)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    NODE.JS WEBSOCKET SERVER                              │
│                         (Port 3001)                                      │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    Socket.io Server                               │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Connection Manager                                        │  │  │
│  │  │  • Accept WebSocket connections (WSS over TLS 1.3)        │  │  │
│  │  │  • Fallback to HTTP long-polling if WS blocked            │  │  │
│  │  │  • Heartbeat: ping every 25s, timeout after 60s           │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Room Manager                                              │  │  │
│  │  │  • One room per document: "tender-123-v2"                 │  │  │
│  │  │  • Join/leave events tracked                              │  │  │
│  │  │  • Broadcast updates to all room members                  │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    Middleware Stack                               │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  1. Authentication (JWT Validation)                        │  │  │
│  │  │     • Verify token from socket.handshake.auth             │  │  │
│  │  │     • Attach user metadata to socket (id, name, role)     │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │                           ↓                                       │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  2. RBAC Authorization                                     │  │  │
│  │  │     • Check user assigned as reviewer for this tender     │  │  │
│  │  │     • Validate action: read/write/delete permissions      │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │                           ↓                                       │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  3. Rate Limiting                                          │  │  │
│  │  │     • Max 100 requests/minute per user                    │  │  │
│  │  │     • Track in Redis (production) or Map (dev)            │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │              y-socket.io Provider (CRDT Sync)                     │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Sync Protocol                                             │  │  │
│  │  │  1. Client connects → Send initial state (Y.Doc snapshot) │  │  │
│  │  │  2. Client applies local ops → Broadcast to room          │  │  │
│  │  │  3. Server merges ops (CRDT automatic convergence)        │  │  │
│  │  │  4. Debounced persist to PostgreSQL (5s / 100 ops)        │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Document Cache (In-Memory)                                │  │  │
│  │  │  Map<documentId, Y.Doc>                                    │  │  │
│  │  │  • TTL: 1 hour (LRU eviction)                             │  │  │
│  │  │  • Lazy load from PostgreSQL on cache miss                │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                   Audit Service                                   │  │
│  │  • Log every annotation create/edit/delete to PostgreSQL         │  │
│  │  • Include: actor, action, target, timestamp, metadata           │  │
│  │  • Async insert (non-blocking)                                   │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│                        ↕ PostgreSQL Driver (pg)                         │
└──────────────────────────────────────────────────────────────────────────┘
```

---

### Layer 3: Data Layer (PostgreSQL Database)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                       POSTGRESQL DATABASE                                │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                   annotation_documents                            │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Columns:                                                  │  │  │
│  │  │  • id: SERIAL PRIMARY KEY                                 │  │  │
│  │  │  • document_id: INT (FK → documents.id)                   │  │  │
│  │  │  • ydoc_state: BYTEA (binary Y.Doc updates)               │  │  │
│  │  │  • version: INT (optimistic locking)                      │  │  │
│  │  │  • updated_at: TIMESTAMP                                  │  │  │
│  │  │                                                            │  │  │
│  │  │  Indexes:                                                  │  │  │
│  │  │  • idx_document_id (UNIQUE)                               │  │  │
│  │  │  • idx_updated_at (for cleanup queries)                   │  │  │
│  │  │                                                            │  │  │
│  │  │  Example Row:                                              │  │  │
│  │  │  {                                                         │  │  │
│  │  │    id: 1,                                                  │  │  │
│  │  │    document_id: 123,                                       │  │  │
│  │  │    ydoc_state: <binary Yjs state>,                        │  │  │
│  │  │    version: 42,                                            │  │  │
│  │  │    updated_at: "2025-10-09 08:30:00"                      │  │  │
│  │  │  }                                                         │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                   audit_log (Existing Table)                      │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Columns:                                                  │  │  │
│  │  │  • id: SERIAL PRIMARY KEY                                 │  │  │
│  │  │  • actor: TEXT (reviewer user ID)                         │  │  │
│  │  │  • action: TEXT (e.g., "annotation.create")               │  │  │
│  │  │  • target: TEXT (e.g., "tender-123-v2/ann-abc123")        │  │  │
│  │  │  • at: TIMESTAMP                                           │  │  │
│  │  │  • metadata: JSONB (annotation content)                   │  │  │
│  │  │                                                            │  │  │
│  │  │  Indexes:                                                  │  │  │
│  │  │  • idx_actor                                               │  │  │
│  │  │  • idx_action                                              │  │  │
│  │  │  • idx_metadata_gin (JSONB search)                        │  │  │
│  │  │                                                            │  │  │
│  │  │  Example Row:                                              │  │  │
│  │  │  {                                                         │  │  │
│  │  │    id: 1001,                                               │  │  │
│  │  │    actor: "reviewer-legal-01",                            │  │  │
│  │  │    action: "annotation.create",                           │  │  │
│  │  │    target: "tender-123-v2/ann-1696888800-abc123",         │  │  │
│  │  │    at: "2025-10-09 08:30:15",                             │  │  │
│  │  │    metadata: {                                             │  │  │
│  │  │      "type": "comment",                                    │  │  │
│  │  │      "text": "此条款冲突",                                   │  │  │
│  │  │      "range": {"start": 450, "end": 520}                  │  │  │
│  │  │    }                                                       │  │  │
│  │  │  }                                                         │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │             Related Tables (Existing Schema)                      │  │
│  │  • tender: Source bid opportunities                              │  │
│  │  • document: Files under review (FK to tender)                   │  │
│  │  • reviewers: User assignments (FK to tender)                    │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## Data Flow Sequence Diagrams

### Scenario 1: User Creates Annotation

```
┌─────────┐         ┌─────────┐         ┌──────────┐         ┌──────────┐
│ Client A│         │ Socket.io│         │  Backend │         │PostgreSQL│
│ (Yjs)   │         │  Server  │         │  Service │         │          │
└────┬────┘         └────┬────┘         └────┬─────┘         └────┬─────┘
     │                   │                    │                     │
     │ 1. User selects   │                    │                     │
     │    text and adds  │                    │                     │
     │    comment        │                    │                     │
     │                   │                    │                     │
     │ 2. Y.Doc local    │                    │                     │
     │    transaction:   │                    │                     │
     │    annotationsMap │                    │                     │
     │    .set(id, data) │                    │                     │
     │                   │                    │                     │
     │ 3. Yjs generates  │                    │                     │
     │    update binary  │                    │                     │
     │                   │                    │                     │
     │ 4. Socket.io      │                    │                     │
     │    broadcast ────────>                 │                     │
     │    update         │                    │                     │
     │                   │                    │                     │
     │                   │ 5. Merge update    │                     │
     │                   │    into server     │                     │
     │                   │    Y.Doc (CRDT) ──────>                  │
     │                   │                    │                     │
     │                   │                    │ 6. Debounced write  │
     │                   │                    │    (5s / 100 ops)   │
     │                   │                    │ ───────────────────>│
     │                   │                    │    UPDATE           │
     │                   │                    │    annotation_docs  │
     │                   │                    │                     │
     │                   │                    │ 7. Audit log insert │
     │                   │                    │ ───────────────────>│
     │                   │                    │    INSERT audit_log │
     │                   │                    │    (actor, action)  │
     │                   │                    │                     │
     │                   │ 8. Broadcast to    │                     │
     │                   │    other clients ──┐                     │
     │                   │    in room         │                     │
┌────▼────┐         ┌────▼────┐              │                     │
│ Client B│         │ Client C│              │                     │
│ (Yjs)   │         │ (Yjs)   │              │                     │
└────┬────┘         └────┬────┘              │                     │
     │                   │    <───────────────┘                     │
     │                   │                                          │
     │ 9. Apply update   │                                          │
     │    to local Y.Doc │                                          │
     │                   │                                          │
     │ 10. UI re-renders │                                          │
     │     with new      │                                          │
     │     annotation    │                                          │
     │                   │                                          │
```

**Timeline**: Total <500ms from Client A action to Client B/C UI update

**Key Steps**:
1. User interaction (0ms)
2. Local CRDT merge (1-5ms)
3. WebSocket broadcast (50-200ms network latency)
4. Server CRDT merge (1-5ms)
5. Broadcast to other clients (50-200ms network latency)
6. Client CRDT merge (1-5ms)
7. React re-render (10-50ms)

**Critical Path**: Steps 3 + 5 (network latency dominates)

---

### Scenario 2: Concurrent Conflict Resolution

```
┌─────────┐         ┌─────────┐         ┌──────────┐
│ Client A│         │ Client B│         │  Server  │
│ (Legal) │         │ (Tech)  │         │  Y.Doc   │
└────┬────┘         └────┬────┘         └────┬─────┘
     │                   │                    │
     │ T0: Both clients edit same annotation  │
     │     (e.g., "ann-123")                  │
     │                   │                    │
     │ T1: Client A sets│                     │
     │     text = "法务意见"│                   │
     │     updatedAt =   │                    │
     │     1696888800000 │                    │
     │                   │                    │
     │                   │ T2: Client B sets  │
     │                   │     text = "技术意见"│
     │                   │     updatedAt =    │
     │                   │     1696888800100  │
     │                   │                    │
     │ T3: Broadcast ───────────────────────>│
     │     update A      │                    │
     │                   │                    │
     │                   │ T4: Broadcast ────>│
     │                   │     update B       │
     │                   │                    │
     │                   │                    │ T5: CRDT merge
     │                   │                    │     (automatic)
     │                   │                    │
     │                   │                    │ Resolution:
     │                   │                    │ Last-write-wins
     │                   │                    │ (updatedAt B > A)
     │                   │                    │
     │                   │                    │ Final state:
     │                   │                    │ text = "技术意见"
     │                   │                    │ updatedAt =
     │                   │                    │ 1696888800100
     │                   │                    │
     │ T6: Receive ─────────────────────────<│
     │     convergent    │                    │
     │     state         │                    │
     │                   │                    │
     │                   │ T7: Receive <──────│
     │                   │     convergent     │
     │                   │     state          │
     │                   │                    │
     │ T8: UI notification:                   │
     │     "Client B overwrote your edit"     │
     │                   │                    │
     │                   │ T9: UI shows       │
     │                   │     their own edit │
     │                   │     (no conflict   │
     │                   │     notification)  │
     │                   │                    │
```

**Conflict Resolution**: CRDT last-write-wins (timestamp-based)

**User Experience**:
- **Client A**: Sees notification "Tech reviewer updated this annotation"
- **Client B**: No notification (their edit won)
- **Audit Log**: Both edits logged → can view full history

**Alternative**: If both timestamps identical (rare), tie-break by `userId` lexicographic order (deterministic)

---

## Deployment Architecture

### Production Topology (Single Server - MVP)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         AWS / On-Premise Datacenter                      │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                       Application Load Balancer                   │  │
│  │  • TLS termination (certificate from Let's Encrypt)              │  │
│  │  • Health check: /health endpoint (HTTP 200)                     │  │
│  │  • Sticky sessions: OFF (WebSocket stateless)                    │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                  │                                      │
│                                  ↓                                      │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │              EC2 Instance (t3.medium) or Docker Container         │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Node.js WebSocket Server (Port 3001)                      │  │  │
│  │  │  • PM2 process manager (4 workers, cluster mode)           │  │  │
│  │  │  • Auto-restart on crash                                   │  │  │
│  │  │  • CPU: 2 vCPU, RAM: 4 GB                                  │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │                                                                    │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Prometheus Exporter (Port 9090)                           │  │  │
│  │  │  • Metrics: sync_latency, active_connections, op_count    │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                  │                                      │
│                                  ↓                                      │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │              RDS PostgreSQL (db.t3.medium)                        │  │
│  │  • Version: PostgreSQL 15                                        │  │
│  │  • Storage: 100 GB SSD (auto-scaling)                            │  │
│  │  • Backups: Daily snapshots (7-day retention)                    │  │
│  │  • Connection pool: Max 20 connections                           │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                      Monitoring Stack                             │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Prometheus (metrics aggregation)                          │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  │  ┌────────────────────────────────────────────────────────────┐  │  │
│  │  │  Grafana (dashboards)                                      │  │  │
│  │  │  • Sync latency (p50, p99)                                 │  │  │
│  │  │  • Active connections (real-time)                          │  │  │
│  │  │  • Error rate (failed sync operations)                     │  │  │
│  │  └────────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────┘
```

**Capacity**: 1000 concurrent connections, ~200 documents with active collaboration

**Cost** (AWS us-east-1):
- t3.medium EC2: $30/month
- db.t3.medium RDS: $50/month
- ALB: $15/month
- **Total**: ~$100/month

---

### Horizontal Scaling (Phase 2 - Redis Pub/Sub)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                       Load Balancer (Sticky Sessions)                    │
│  • Route by document_id hash (consistent hashing)                       │
└────────────┬────────────────────────────────┬───────────────────────────┘
             │                                │
             ↓                                ↓
┌────────────────────────┐       ┌────────────────────────┐
│  Node.js Server 1      │       │  Node.js Server 2      │
│  (Port 3001)           │       │  (Port 3001)           │
│  • Handles documents   │       │  • Handles documents   │
│    with hash % 2 == 0  │       │    with hash % 2 == 1  │
└────────────┬───────────┘       └────────────┬───────────┘
             │                                │
             └────────────┬───────────────────┘
                          │
                          ↓
             ┌────────────────────────┐
             │   Redis Pub/Sub        │
             │  • Channel per document│
             │  • Broadcast Y.Doc     │
             │    updates across      │
             │    servers             │
             └────────────┬───────────┘
                          │
                          ↓
             ┌────────────────────────┐
             │   PostgreSQL           │
             │  (Shared persistence)  │
             └────────────────────────┘
```

**When to Scale**: When single server CPU >80% sustained OR >1000 concurrent connections

**Additional Cost**: Redis ElastiCache (cache.t3.medium) ~$40/month

---

## Monitoring Dashboard (Grafana)

### Key Metrics Panel

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    Annotation System Health Dashboard                    │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  Sync Latency (Last 1 Hour)                                      │  │
│  │                                                                    │  │
│  │  500ms ┼─────────────────────────────────────────────────────   │  │
│  │        │                                                 ╱╲      │  │
│  │  400ms ┼────────────────────────────────────────────────┼─╲─── │  │
│  │        │                                          ╱╲    ╱  │    │  │
│  │  300ms ┼──────────────────────────────────────────┼────┼───┼── │  │
│  │        │                                  ╱╲     ╱ ╲  ╱    │    │  │
│  │  200ms ┼──────────────────────────────────┼─────┼──┼─┼─────┼── │  │
│  │        │          ╱╲      ╱╲     ╱╲      ╱  ╲  ╱   ╲╱      │    │  │
│  │  100ms ┼──────────┼─╲────┼─╲───┼─╲─────┼───╲─┼────────────┼── │  │
│  │        └──────────┴──────┴──────┴───────┴────┴─────────────┴── │  │
│  │        08:00     08:15    08:30   08:45    09:00              │  │
│  │                                                                    │  │
│  │  p50: 120ms  |  p99: 380ms  |  Max: 450ms  ✅ Target: <500ms    │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  Active Connections                                               │  │
│  │  Current: 45 users across 12 documents                           │  │
│  │  ████████████████████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░  45/1000    │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  Annotation Operations (Last 1 Hour)                              │  │
│  │  • Creates: 127                                                  │  │
│  │  • Updates: 43                                                   │  │
│  │  • Deletes: 8                                                    │  │
│  │  • Sync Errors: 0 ✅                                              │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  Database Performance                                             │  │
│  │  • Query Time (avg): 12ms                                        │  │
│  │  • Connection Pool: 8/20 used                                    │  │
│  │  • Disk I/O: 45 IOPS                                             │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────┘
```

**Alerts**:
- ⚠️ Warning: Sync latency p99 >500ms (notify on-call engineer)
- 🚨 Critical: Sync latency p99 >1000ms (escalate to technical lead)
- 🚨 Critical: Active connections >900 (approaching capacity limit)

---

## Network Topology (Firewall Rules)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           Public Internet                                │
└────────────────────────────────┬─────────────────────────────────────────┘
                                 │
                                 │ HTTPS (443)
                                 │ WSS (443)
                                 ↓
┌─────────────────────────────────────────────────────────────────────────┐
│                          DMZ (Demilitarized Zone)                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  Load Balancer                                                    │  │
│  │  • TLS termination                                               │  │
│  │  • DDoS protection (CloudFlare / AWS Shield)                     │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────┬─────────────────────────────────────────┘
                                 │
                                 │ HTTP (3001) - Internal only
                                 ↓
┌─────────────────────────────────────────────────────────────────────────┐
│                      Application Tier (Private Subnet)                   │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  Node.js WebSocket Server                                        │  │
│  │  • Inbound: HTTP 3001 (from LB only)                             │  │
│  │  • Outbound: PostgreSQL 5432 (to DB tier)                        │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────┬─────────────────────────────────────────┘
                                 │
                                 │ PostgreSQL (5432) - Internal only
                                 ↓
┌─────────────────────────────────────────────────────────────────────────┐
│                       Database Tier (Private Subnet)                     │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  PostgreSQL RDS                                                   │  │
│  │  • Inbound: 5432 (from App tier only)                            │  │
│  │  • Encryption: TLS 1.3 in transit, AES-256 at rest              │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────┘
```

**Security Groups**:
- **ALB**: Allow 443 from 0.0.0.0/0 (public internet)
- **App Server**: Allow 3001 from ALB security group only
- **Database**: Allow 5432 from App Server security group only

---

## Document Version

| Field | Value |
|-------|-------|
| **Version** | 1.0 |
| **Created** | 2025-10-09 |
| **Last Updated** | 2025-10-09 |
| **Maintained By** | Architecture Team |

---

**Related Documents**:
- [README-collaboration-stack.md](./README-collaboration-stack.md) - Executive summary
- [collaboration-backend-decision.md](./collaboration-backend-decision.md) - Architectural decision record
- [collaboration-implementation-guide.md](./collaboration-implementation-guide.md) - Code examples
- [collaboration-technology-comparison.md](./collaboration-technology-comparison.md) - Technology comparison matrix
