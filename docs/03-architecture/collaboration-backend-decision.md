# Real-Time Collaboration Backend Decision

**Date**: 2025-10-09
**Status**: Recommended
**Decision Owner**: Architecture Team
**Context**: Parallel review workflow (审核) requiring 5+ concurrent reviewers with real-time annotation synchronization

---

## Executive Summary

**DECISION**: **Yjs (CRDT) + Socket.io + PostgreSQL persistence**

**Rationale**:
- Yjs provides proven CRDT-based conflict resolution with <500ms latency for 5-10 concurrent users
- Socket.io offers battle-tested connection management with automatic reconnection and fallback
- PostgreSQL integration aligns with existing architecture (see `docs/03-architecture/data-model/schema.sql`)
- Achievable within 6-week MVP timeline with minimal complexity

**Key Tradeoffs**:
- CRDT eventual consistency acceptable for annotation use case (vs. OT strong consistency)
- Slightly higher memory overhead vs. plain WebSocket, but negligible at 5-10 user scale
- Commercial alternative (Liveblocks) evaluated but rejected due to cost ($29/month minimum) and vendor lock-in

---

## Requirements Summary

From `docs/01-product/vision.md` and `docs/02-process/sla_raci.md`:

| Requirement | Specification | Source |
|-------------|---------------|--------|
| Concurrent reviewers | 5+ simultaneous users | Parallel review workflow (审核 SLA 48h) |
| Annotation types | Inline comments, highlights, section notes | Technical/Legal/Finance reviewer roles |
| Sync latency | <500ms for good UX | Industry standard for collaborative editing |
| Conflict detection | When multiple reviewers edit same section | Gate rules and blocking issues (vision.md) |
| Audit trail | Who added/modified which annotation + timestamp | audit_log table (schema.sql) |
| Timeline | 6-week MVP delivery | mvp-scope.md |

---

## Decision Analysis

### 1. WebSocket Protocol: Socket.io vs Native WebSocket

#### Comparison

| Factor | Socket.io | Native WebSocket | Winner |
|--------|-----------|------------------|--------|
| Auto-reconnection | ✓ Built-in (exponential backoff) | ✗ Manual implementation | Socket.io |
| Fallback support | ✓ HTTP long-polling | ✗ WebSocket only | Socket.io |
| Heartbeat/health | ✓ Built-in dead connection detection | ✗ Manual ping/pong | Socket.io |
| Room abstraction | ✓ Native rooms for document channels | ✗ Manual routing | Socket.io |
| Development time | ~2-3 days | ~5-7 days (with reconnection logic) | Socket.io |
| Performance overhead | +5-10% metadata per message | 0% (raw protocol) | Native WS |
| Production maturity | Battle-tested (Netflix, Microsoft) | Requires extensive QA | Socket.io |

**Decision**: **Socket.io**

**Rationale**:
- 2024 consensus: "You will eventually implement most Socket.io features anyway" (Stack Overflow, Ably comparison)
- For 5-10 concurrent users, 5-10% overhead is negligible (<50ms added latency)
- Auto-reconnection critical for Chinese enterprise networks (VPN, firewall instability)
- Reduces development risk for 6-week timeline

---

### 2. Conflict Resolution: Operational Transformation (OT) vs CRDT

#### Technical Comparison

| Dimension | OT (ShareDB) | CRDT (Yjs) | Winner |
|-----------|--------------|------------|--------|
| **Architecture** | Centralized server required | Decentralized/P2P capable | CRDT |
| **Consistency** | Strong (server authoritative) | Eventual (automatic convergence) | OT* |
| **Complexity** | High (transform functions per op type) | Low (commutative merge) | CRDT |
| **Offline support** | Limited (requires server sync) | Native (sync on reconnect) | CRDT |
| **User intent preservation** | ✓ (critical for text editing) | ✗ (may lose semantic meaning) | OT* |
| **Performance (5 users)** | <200ms server round-trip | <100ms local merge + sync | CRDT |
| **Memory overhead** | Low (server-side state) | Medium (full op history) | OT |
| **Implementation time** | 3-4 weeks (ShareDB integration) | 1-2 weeks (Yjs + y-websocket) | CRDT |

*For annotation use case specifically

#### Use Case Fit: Annotation vs Full Text Editing

**Key Insight**: Annotations are **discrete objects** (comments, highlights), not collaborative text editing

| Scenario | OT Required? | CRDT Sufficient? | Rationale |
|----------|--------------|------------------|-----------|
| User A adds comment at line 45 | ✗ | ✓ | Insertion order irrelevant (timestamp sorts) |
| User B highlights lines 40-50 | ✗ | ✓ | Range overlap detected, not merged |
| Both edit User A's comment | ✗ | ✓ | Last-write-wins acceptable (audit log tracks) |
| Deleting same comment | ✗ | ✓ | Tombstone approach (soft delete) |
| Rich text editing within comment | ✓* | ✗* | **Out of scope for MVP** (plain text only) |

*If rich text editing added later, can integrate Prosemirror-collab (OT) for comment bodies while keeping CRDT for annotation positions

**Decision**: **CRDT (Yjs)**

**Rationale**:
1. **Simplicity**: Annotation conflicts auto-resolve (last-write-wins + tombstones) vs. OT transform functions
2. **Performance**: <100ms local merge beats OT's server round-trip for 5-user scale
3. **Timeline**: 1-2 week implementation vs. 3-4 weeks for ShareDB
4. **Future-proof**: Offline annotation support for field teams (out of scope for MVP but architectural benefit)

**Acknowledged Limitation**: If users expect Google Docs-style "preserve both edits" on comment text conflicts, CRDT may frustrate. Mitigation: UI shows "User B overwrote your edit" notification + audit log tracks full history.

---

### 3. Library Selection: Yjs vs Automerge vs ShareDB

#### Evaluation Matrix

| Library | Algorithm | Maturity | Performance (5 users) | PostgreSQL Support | Ecosystem | License |
|---------|-----------|----------|----------------------|-------------------|-----------|---------|
| **Yjs** | YATA CRDT | Production (v13+) | Fastest CRDT (benchmark) | y-postgresql (community) | Rich (Tiptap, ProseMirror) | MIT |
| **Automerge** | CRDT | Mature (v2.0) | 2-3x slower than Yjs | Custom adapter needed | Research-focused | MIT |
| **ShareDB** | OT | Very mature | <200ms (server-dependent) | Native (JSON0/JSONDoc) | DerbyJS, CodeMirror | MIT |
| **Liveblocks** | CRDT (proprietary) | Commercial SaaS | <100ms (hosted) | Webhook sync only | Turnkey UI components | Proprietary ($29+/mo) |

#### Yjs Deep Dive

**Strengths**:
- **Performance**: Benchmarked as fastest CRDT (even for 100K+ ops documents)
- **Memory efficiency**: Compact binary encoding (Uint8Array)
- **Active development**: 500+ commits/year, 11K+ GitHub stars
- **Production users**: Affine, Jupyter, Linear (collaboration features)
- **Annotation fit**: `Y.Map` for annotation metadata + `Y.Array` for comment threads

**Weaknesses**:
- **PostgreSQL persistence**: `y-postgresql` package unmaintained (last update 2 years ago)
- **Learning curve**: CRDT mental model vs. traditional REST CRUD
- **Debugging**: Opaque binary format (requires Yjs devtools)

**Mitigation**:
- PostgreSQL: Use `y-redis` (database-agnostic) with Postgres backend OR implement custom persistence (store updates as JSONB blobs)
- Learning: 1-day training session for team
- Debugging: Add structured logging layer (actor, annotation ID, operation type)

**Decision**: **Yjs**

**Rationale**:
- Performance headroom: Handles 100K ops, MVP only needs ~1K annotations/document
- Ecosystem: `y-socket.io` connector available (though 2 years old, still functional with Socket.io v4)
- Cost: Free vs. Liveblocks $29/month (adds up for multi-tenant SaaS future)

---

## Recommended Architecture

### High-Level Design

```
┌─────────────────────────────────────────────────────────────┐
│                      Frontend (React)                        │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Yjs Document (Y.Doc)                                  │ │
│  │  ├─ Y.Map<annotationId, {userId, text, range, ts}>    │ │
│  │  ├─ Y.Array<comment threads>                          │ │
│  │  └─ Awareness (cursor positions, presence)            │ │
│  └────────────────────────────────────────────────────────┘ │
│                          ↕ Socket.io                         │
└─────────────────────────────────────────────────────────────┘
                            ↕
┌─────────────────────────────────────────────────────────────┐
│              Node.js WebSocket Server                        │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Socket.io Rooms (per document)                        │ │
│  │  └─ y-socket.io provider                              │ │
│  └────────────────────────────────────────────────────────┘ │
│                          ↕                                   │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Persistence Layer                                     │ │
│  │  ├─ Store Y.Doc updates as JSONB blobs                │ │
│  │  ├─ Debounced writes (every 5s or 100 ops)            │ │
│  │  └─ Load Y.Doc from DB on room creation               │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                            ↕
┌─────────────────────────────────────────────────────────────┐
│                   PostgreSQL Database                        │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  annotation_documents                                  │ │
│  │  ├─ document_id (FK to documents table)               │ │
│  │  ├─ ydoc_state JSONB (binary Y.Doc updates)           │ │
│  │  ├─ updated_at TIMESTAMP                              │ │
│  │  └─ version INT                                        │ │
│  └────────────────────────────────────────────────────────┘ │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  audit_log (existing table)                            │ │
│  │  ├─ actor: reviewer user ID                           │ │
│  │  ├─ action: "annotation.create", "annotation.edit"    │ │
│  │  ├─ target: annotation ID + document ID               │ │
│  │  ├─ metadata: JSONB (annotation text, range, etc.)    │ │
│  │  └─ at: TIMESTAMP                                      │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

### Data Model

#### Yjs Document Structure (In-Memory)

```javascript
// Y.Doc for document ID "tender-123-v2"
const ydoc = new Y.Doc();

// Annotations stored as Y.Map
const annotations = ydoc.getMap('annotations');
annotations.set('ann-uuid-1', {
  userId: 'reviewer-legal-01',
  userName: 'Zhang Wei (Legal)',
  type: 'comment',
  text: '此条款与招标文件第3.2节冲突，建议修改',
  range: { start: 450, end: 520 }, // Character offsets
  status: 'open', // open | resolved | deleted
  createdAt: 1696888800000,
  updatedAt: 1696888800000
});

// Comment threads as Y.Array
const threads = ydoc.getArray('threads');
threads.push([{
  annotationId: 'ann-uuid-1',
  replyId: 'reply-uuid-1',
  userId: 'reviewer-tech-02',
  text: '已更新，请复审',
  createdAt: 1696889000000
}]);

// Presence/awareness (ephemeral, not persisted)
const awareness = new Awareness(ydoc);
awareness.setLocalStateField('user', {
  id: 'reviewer-finance-03',
  name: 'Li Ming (Finance)',
  color: '#FF6B6B',
  cursor: { line: 12, column: 5 }
});
```

#### PostgreSQL Schema Extension

```sql
-- New table for Yjs document persistence
CREATE TABLE annotation_documents (
  id SERIAL PRIMARY KEY,
  document_id INT NOT NULL REFERENCES document(id),
  ydoc_state JSONB NOT NULL, -- Serialized Y.Doc updates (binary as base64)
  version INT NOT NULL DEFAULT 1,
  updated_at TIMESTAMP DEFAULT now(),
  UNIQUE(document_id)
);

-- Index for quick lookups
CREATE INDEX idx_annotation_documents_document_id ON annotation_documents(document_id);

-- Materialized view for search/reporting (optional, can build in Phase 2)
CREATE MATERIALIZED VIEW annotation_search AS
SELECT
  ad.document_id,
  jsonb_array_elements(ad.ydoc_state->'annotations') AS annotation,
  (jsonb_array_elements(ad.ydoc_state->'annotations')->>'userId')::text AS user_id,
  (jsonb_array_elements(ad.ydoc_state->'annotations')->>'text')::text AS text_content,
  (jsonb_array_elements(ad.ydoc_state->'annotations')->>'createdAt')::bigint AS created_at
FROM annotation_documents ad;

-- Audit log integration (use existing audit_log table)
-- Example insert on annotation create:
-- INSERT INTO audit_log (actor, action, target, at, metadata)
-- VALUES ('reviewer-legal-01', 'annotation.create', 'tender-123-v2/ann-uuid-1', now(),
--         '{"type": "comment", "text": "此条款冲突", "range": {"start": 450, "end": 520}}'::jsonb);
```

---

## Implementation Plan (6-Week Timeline)

### Week 1-2: Foundation
- [ ] Set up Socket.io server with room management
- [ ] Integrate Yjs on frontend and backend
- [ ] Implement basic annotation CRUD (add/edit/delete comments)
- [ ] PostgreSQL persistence layer (store/load Y.Doc state)

### Week 3-4: Collaboration Features
- [ ] Real-time sync between 2+ clients
- [ ] Presence indicators (who's viewing, cursor positions)
- [ ] Conflict resolution testing (simultaneous edits)
- [ ] Audit logging integration

### Week 5: Polish & Testing
- [ ] Offline/reconnection scenarios
- [ ] Load testing (5 concurrent users, 1000 annotations)
- [ ] Latency measurement (<500ms sync target)
- [ ] Error handling (network failures, server restarts)

### Week 6: Integration & Documentation
- [ ] Integrate with existing document viewer UI
- [ ] RBAC enforcement (reviewers can only annotate assigned sections)
- [ ] API documentation for annotation queries
- [ ] Runbook for operations team

---

## Alternatives Considered

### Option 1: ShareDB (OT-based)

**Pros**:
- Strong consistency (server-authoritative)
- Native PostgreSQL support (JSON0 type)
- Proven in production (used by many co-editors)

**Cons**:
- Higher implementation complexity (3-4 weeks vs. 1-2 weeks)
- Centralized architecture (single point of failure)
- Overkill for annotation use case (OT designed for text editing)

**Rejection Reason**: Complexity-to-benefit ratio poor for MVP timeline. OT's user intent preservation unnecessary for discrete annotations.

---

### Option 2: Liveblocks (Commercial CRDT SaaS)

**Pros**:
- Turnkey solution (authentication, presence, storage included)
- Excellent developer experience (React hooks, TypeScript support)
- <100ms latency (globally distributed)
- Pre-built UI components (comments, cursors, notifications)

**Cons**:
- **Cost**: $29/month minimum (Free tier: 200 MAU, insufficient for multi-tenant)
- **Vendor lock-in**: Proprietary protocol, difficult migration
- **Data residency**: Hosted in US/EU (compliance risk for Chinese government bids)
- **Customization limits**: Cannot modify conflict resolution logic

**Rejection Reason**:
1. Cost scales poorly (at 1000 MAU: ~$150/month + overage fees)
2. Data sovereignty concerns (government bid documents must stay on-premise per `docs/04-security-compliance/`)
3. Philosophical mismatch: MVP should own core infrastructure

**When to Reconsider**: If user base exceeds 10K MAU and team lacks WebSocket expertise, Liveblocks becomes competitive vs. hiring devops engineer.

---

### Option 3: Native WebSocket + Manual Conflict Resolution

**Pros**:
- Full control over protocol
- Zero framework overhead
- Simplest possible implementation

**Cons**:
- **Conflict resolution**: Manual "last-write-wins" requires complex timestamp-based merging
- **Reconnection logic**: 200+ lines of boilerplate (exponential backoff, queue management)
- **Scalability**: No built-in room/namespace abstraction
- **Debugging**: No existing devtools

**Rejection Reason**: False economy. "Simple" solution becomes complex at scale. Would need to build custom conflict resolution (effectively reinventing CRDT or OT).

---

## Risk Mitigation

### Risk 1: y-postgresql Package Unmaintained

**Impact**: Medium
**Probability**: High (last commit 2 years ago)

**Mitigation**:
- **Primary**: Use `y-redis` with PostgreSQL backend (database-agnostic adapter)
- **Fallback**: Custom persistence (serialize `Y.encodeStateAsUpdate(ydoc)` to JSONB column)
- **Test**: Verify compatibility with Yjs v13.6+ in Week 1

**Contingency**: If y-redis incompatible, implement custom persistence (estimated 2-3 days based on `y-websocket/persistence.js` reference implementation).

---

### Risk 2: CRDT Merge Conflicts Confuse Users

**Impact**: Medium
**Probability**: Low (for annotation use case)

**Scenario**: Two reviewers edit same comment simultaneously, one edit "disappears"

**Mitigation**:
1. **UI feedback**: Show notification "User B updated this comment while you were editing"
2. **Audit log**: Full history preserved in `audit_log` table (users can view diff)
3. **Conflict visualization**: Highlight conflicting annotations with yellow border
4. **Documentation**: Reviewer training includes "collaboration best practices"

**Acceptance Criteria**: <5% of reviewers report confusion in user testing (Week 5)

---

### Risk 3: Latency Exceeds 500ms Target

**Impact**: High (UX degradation)
**Probability**: Low (at 5-user scale)

**Causes**:
- Network latency (VPN, cross-region)
- Large document size (>10MB)
- Database write blocking (synchronous persistence)

**Mitigation**:
- **Debounced writes**: Persist to PostgreSQL every 5s or 100 ops (not on every keystroke)
- **WebSocket keepalive**: 30s ping/pong to maintain hot connections
- **CDN for static assets**: Reduce initial load time
- **Monitoring**: Prometheus metrics for sync latency (p50, p99)

**Threshold**: If p99 latency >1s, escalate to architecture review.

---

### Risk 4: Horizontal Scaling Challenges

**Impact**: Low (out of scope for MVP)
**Probability**: Medium (if tenant count >100)

**Scenario**: Single Node.js WebSocket server becomes bottleneck

**Mitigation** (Future Phase):
- **Redis pub/sub**: Share Y.Doc updates across server instances
- **Sticky sessions**: Route all connections for same document to same server (via load balancer)
- **Vertical scaling first**: Single server handles 1000+ concurrent connections (Socket.io benchmarks)

**Decision Point**: Implement horizontal scaling only if single server CPU >80% sustained.

---

## Success Metrics (MVP)

| Metric | Target | Measurement Method |
|--------|--------|--------------------|
| Sync latency (p99) | <500ms | Prometheus histogram (client → server → other clients) |
| Concurrent users supported | ≥10 per document | Load test with Locust/k6 |
| Conflict resolution success | 100% (no data loss) | Integration tests (simultaneous edits) |
| Annotation audit trail | 100% coverage | Verify every create/edit/delete in `audit_log` |
| Offline resilience | Sync on reconnect <5s | Network partition tests (disconnect → reconnect) |
| Development velocity | 6 weeks to production | Sprint burndown chart |

---

## Open Questions

1. **Rich text in comments**: Should MVP support bold/italic/links in annotation text?
   - **Recommendation**: Plain text only for MVP. Add Prosemirror-collab (OT) in Phase 2 if demanded.

2. **Annotation permissions**: Can reviewers edit others' annotations?
   - **Recommendation**: View-only for others' annotations. Only author can edit/delete (enforced in backend).

3. **Comment threading depth**: Nested replies or flat threads?
   - **Recommendation**: Flat threads (1 level) for MVP. Nesting adds UI complexity.

4. **Real-time notifications**: Should users get desktop notifications for new comments?
   - **Recommendation**: Yes, via Socket.io events → browser Notification API. Low effort, high value.

---

## References

### Research Sources

1. **OT vs CRDT Comparison**: https://www.tiny.cloud/blog/real-time-collaboration-ot-vs-crdt/ (2024)
2. **Yjs Benchmarks**: https://github.com/dmonad/crdt-benchmarks
3. **Socket.io vs WebSocket**: https://ably.com/topic/socketio-vs-websocket (2024)
4. **ShareDB Documentation**: https://share.github.io/sharedb/
5. **Liveblocks Pricing**: https://liveblocks.io/pricing

### Implementation Guides

- **Yjs + Socket.io**: https://github.com/ivan-topp/y-socket.io
- **Yjs + PostgreSQL**: https://discuss.yjs.dev/t/persist-data-in-postgres/1176
- **Custom y-websocket persistence**: https://gist.github.com/bumi/c7ead5db27cc6c48ba1869f8696ed278

### Project Documentation

- `docs/01-product/vision.md` - MVP scope and success criteria
- `docs/02-process/sla_raci.md` - Review workflow SLA (48h)
- `docs/03-architecture/data-model/schema.sql` - Existing database schema
- `docs/04-security-compliance/rbac.md` - Reviewer permissions model
- `docs/07-project/mvp-scope.md` - 6-week timeline constraint

---

## Approval

| Role | Name | Date | Signature |
|------|------|------|-----------|
| Technical Lead | ___ | ___ | ___ |
| Product Manager | ___ | ___ | ___ |
| Security Reviewer | ___ | ___ | ___ |

**Next Steps**:
1. Review this document in architecture meeting (Week 0)
2. Proof-of-concept implementation (Week 1, Days 1-3)
3. Go/no-go decision based on PoC results (Week 1, Day 5)

---

**Document Version**: 1.0
**Last Updated**: 2025-10-09
**Maintained By**: Architecture Team
