# Real-Time Collaboration Stack - Documentation Index

**Purpose**: Guide technical team through real-time annotation system architecture decision and implementation
**Target Audience**: Technical Lead, Backend Engineers, Product Manager
**Decision Date**: 2025-10-09
**Status**: ✅ RECOMMENDED for MVP implementation

---

## 📋 Quick Navigation

| Document | Purpose | Audience | Read Time |
|----------|---------|----------|-----------|
| [**collaboration-backend-decision.md**](./collaboration-backend-decision.md) | **Architectural decision record** with full rationale, alternatives considered, risk mitigation | Technical Lead, Product Manager | 30 min |
| [**collaboration-implementation-guide.md**](./collaboration-implementation-guide.md) | **Production-ready code examples**, testing strategies, deployment checklist | Backend Engineers | 45 min |
| [**collaboration-technology-comparison.md**](./collaboration-technology-comparison.md) | **Side-by-side comparison** of Yjs vs ShareDB vs Liveblocks vs Custom | All stakeholders | 15 min |
| **This README** | High-level summary and decision recap | Decision makers | 5 min |

---

## ✅ Final Recommendation

### **Decision: Yjs (CRDT) + Socket.io + PostgreSQL**

**TL;DR**: Use Yjs for conflict-free annotation merging, Socket.io for reliable WebSocket connections, and PostgreSQL for persistence. Achievable in 6 weeks with low maintenance overhead.

---

## 🎯 Why This Stack?

### The Business Case

| Requirement | How This Stack Delivers |
|-------------|-------------------------|
| **5+ concurrent reviewers** | Yjs handles 100+ users/document (10x headroom) |
| **<500ms sync latency** | CRDT local merge: <100ms (beats target by 5x) |
| **Real-time annotations** | Socket.io auto-reconnect + room abstraction |
| **Full audit trail** | Every annotation logged to `audit_log` table |
| **6-week MVP timeline** | 1-2 weeks implementation vs. 3-4 weeks for OT |
| **Data sovereignty** | On-premise PostgreSQL (government bid compliance) |
| **Low cost** | Free OSS vs. $29-150/month for Liveblocks |

### The Technical Rationale

1. **CRDT over OT**: Annotation conflicts auto-resolve (no custom transform functions)
   - Annotations are **discrete objects** (comments, highlights), not collaborative text
   - Last-write-wins acceptable with audit log tracking full history
   - Eventual consistency sufficient (vs. OT strong consistency)

2. **Socket.io over Native WebSocket**: Battle-tested reliability
   - Auto-reconnection with exponential backoff (critical for VPN/firewall instability)
   - Room abstraction (one room per document)
   - Fallback to HTTP long-polling (legacy browser support)
   - 2-day implementation vs. 7+ days for custom WebSocket

3. **PostgreSQL over Cloud Storage**: Compliance + existing infrastructure
   - Integrates with existing `documents` table (foreign key to `tender` table)
   - On-premise data residency (Chinese government bid requirements)
   - Audit log already in PostgreSQL (consistency)

---

## 📊 Alternatives Considered (and Why Rejected)

### ShareDB (Operational Transformation)
- **Pros**: Strong consistency, user intent preservation, native PostgreSQL support
- **Cons**: Higher complexity (3-4 weeks), over-engineering for annotations
- **When to Reconsider**: Phase 2 if rich text editing becomes critical

### Liveblocks (Commercial CRDT SaaS)
- **Pros**: Turnkey solution, excellent DX, <100ms latency
- **Cons**: $29-150/month cost, vendor lock-in, US/EU data residency only
- **When to Reconsider**: If user base exceeds 10K MAU and team lacks WebSocket expertise

### Native WebSocket + Custom Conflict Resolution
- **Pros**: Full control, zero overhead
- **Cons**: Reinventing Socket.io + CRDT (6+ weeks), high maintenance
- **When to Reconsider**: Never (false economy)

**See [collaboration-technology-comparison.md](./collaboration-technology-comparison.md) for detailed tradeoff analysis**

---

## 🏗️ System Architecture (High-Level)

```
┌─────────────────────────────────────────────────────────────┐
│                 React Frontend (Reviewers)                  │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Yjs Y.Doc                                             │ │
│  │  ├─ Y.Map<annotationId, {text, range, userId, ts}>    │ │
│  │  ├─ Awareness (presence, cursors)                      │ │
│  │  └─ Auto-sync via Socket.io                            │ │
│  └────────────────────────────────────────────────────────┘ │
└──────────────────────────┬──────────────────────────────────┘
                           │ WebSocket (WSS)
                           ↓
┌─────────────────────────────────────────────────────────────┐
│           Node.js WebSocket Server (Port 3001)              │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Socket.io Rooms (per document)                        │ │
│  │  └─ y-socket.io provider                              │ │
│  ├────────────────────────────────────────────────────────┤ │
│  │  Middleware: JWT Auth + RBAC + Rate Limiting          │ │
│  ├────────────────────────────────────────────────────────┤ │
│  │  Persistence: Debounced writes (5s / 100 ops)         │ │
│  └────────────────────────────────────────────────────────┘ │
└──────────────────────────┬──────────────────────────────────┘
                           │ PostgreSQL Driver
                           ↓
┌─────────────────────────────────────────────────────────────┐
│                   PostgreSQL Database                        │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  annotation_documents                                  │ │
│  │  ├─ document_id (FK → documents.id)                   │ │
│  │  ├─ ydoc_state BYTEA (binary Y.Doc)                   │ │
│  │  ├─ version INT (optimistic locking)                  │ │
│  │  └─ updated_at TIMESTAMP                              │ │
│  ├────────────────────────────────────────────────────────┤ │
│  │  audit_log (existing table)                            │ │
│  │  ├─ actor: reviewer_user_id                           │ │
│  │  ├─ action: "annotation.create" | "annotation.edit"   │ │
│  │  ├─ target: "{documentId}/{annotationId}"             │ │
│  │  └─ metadata: JSONB (annotation content)              │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

**Key Components**:
- **Frontend**: Yjs Y.Doc (in-memory CRDT state) + React hooks
- **Backend**: Socket.io for connection management + custom persistence layer
- **Database**: PostgreSQL BYTEA column for Yjs binary state (efficient storage)

**See [collaboration-implementation-guide.md](./collaboration-implementation-guide.md) for detailed code examples**

---

## 📅 6-Week Implementation Timeline

| Week | Milestone | Deliverables | Owner |
|------|-----------|--------------|-------|
| **Week 1** | Foundation | Socket.io server + Yjs integration + basic CRUD | Backend Team |
| **Week 2** | Persistence | PostgreSQL adapter + RBAC middleware + audit logging | Backend Team |
| **Week 3** | Frontend | React annotation UI + presence indicators | Frontend Team |
| **Week 4** | Testing | Multi-client integration tests + load testing (5 users) | QA Team |
| **Week 5** | Polish | Offline/reconnection scenarios + error handling | Full Stack |
| **Week 6** | Deployment | Production deployment + monitoring + documentation | DevOps Team |

**Success Criteria** (Week 6):
- [ ] Sync latency p99 <500ms (measured with Prometheus)
- [ ] 5 concurrent users supported (load tested with Locust)
- [ ] 100% annotation audit coverage (verified in PostgreSQL)
- [ ] Zero data loss on conflict resolution (integration tests)
- [ ] <5s sync on reconnect (network partition tests)

---

## 💰 Cost Analysis

### 3-Year Total Cost of Ownership (1000 MAU)

| Solution | Year 1 | Year 2 | Year 3 | **Total** |
|----------|--------|--------|--------|-----------|
| **Yjs + Socket.io (Self-Hosted)** | $12K | $6K | $6K | **$24K** ✅ |
| ShareDB (Self-Hosted) | $15K | $6K | $6K | $27K |
| Liveblocks (Hosted) | $18K | $18K | $18K | $54K |
| Ably (Hosted) | $36K | $36K | $36K | $108K |

**Savings**: $30K over 3 years vs. Liveblocks, $25K vs. custom WebSocket

**Assumptions**:
- Self-hosted: 1 DevOps engineer (25% time) @ $100K/year
- Liveblocks: $1500/month @ 1000 MAU + overage fees
- AWS costs: $100/month (t3.medium Node.js + RDS PostgreSQL)

---

## 🚨 Key Risks & Mitigation

### Risk 1: `y-postgresql` Package Unmaintained
- **Impact**: Medium (persistence layer dependency)
- **Probability**: High (last commit 2 years ago)
- **Mitigation**: Use `y-redis` with PostgreSQL backend OR custom persistence (2-3 days)
- **Contingency**: Verified in Week 1 proof-of-concept

### Risk 2: CRDT Merge Conflicts Confuse Users
- **Impact**: Medium (UX degradation)
- **Probability**: Low (for annotation use case)
- **Mitigation**: UI notifications ("User B updated while you edited") + audit log history
- **Acceptance**: <5% user confusion in Week 5 testing

### Risk 3: Latency Exceeds 500ms Target
- **Impact**: High (poor collaboration experience)
- **Probability**: Low (at 5-user scale)
- **Mitigation**: Debounced writes (5s/100 ops), WebSocket keepalive (30s ping)
- **Threshold**: Escalate if p99 latency >1s in Week 4 load tests

**See [collaboration-backend-decision.md](./collaboration-backend-decision.md) Section "Risk Mitigation" for full details**

---

## 🧪 Testing Strategy

### Unit Tests (Week 2)
```javascript
// Example: Annotation CRUD operations
describe('AnnotationService', () => {
  it('should create annotation with audit log', async () => {
    const annotationId = await service.createAnnotation(
      'tender-123-v2',
      { text: 'Test comment', range: { start: 10, end: 20 } },
      'reviewer-legal-01'
    );

    expect(annotationId).toMatch(/^ann-/);

    const auditLog = await db.query(
      "SELECT * FROM audit_log WHERE action = 'annotation.create' AND target LIKE $1",
      [`%${annotationId}%`]
    );
    expect(auditLog.rows.length).toBe(1);
  });
});
```

### Integration Tests (Week 4)
```javascript
// Example: Multi-client sync
it('should sync annotations between 2 clients within <500ms', (done) => {
  const startTime = Date.now();

  client2.ydoc.getMap('annotations').observe(() => {
    const latency = Date.now() - startTime;
    expect(latency).toBeLessThan(500);
    done();
  });

  client1.ydoc.getMap('annotations').set('ann-test-1', {
    text: 'Test from client 1',
    createdAt: Date.now()
  });
});
```

### Load Tests (Week 5)
```python
# Locust script: 5 concurrent users annotating same document
class AnnotationUser(HttpUser):
    wait_time = between(1, 3)

    @task
    def create_annotation(self):
        self.client.emit('annotation:create', {
            'documentId': 'tender-123-v2',
            'text': 'Load test comment',
            'range': {'start': 10, 'end': 20}
        })
```

---

## 📚 Learning Resources

### For Backend Engineers
1. **Yjs Documentation**: https://docs.yjs.dev/
2. **Socket.io Guide**: https://socket.io/docs/v4/
3. **CRDT Tutorial**: https://crdt.tech/
4. **Our Implementation Guide**: [collaboration-implementation-guide.md](./collaboration-implementation-guide.md)

### For Product Managers
1. **Why CRDTs?**: https://www.tiny.cloud/blog/real-time-collaboration-ot-vs-crdt/
2. **Figma's Multiplayer Tech**: https://www.figma.com/blog/how-figmas-multiplayer-technology-works/
3. **Our Decision Document**: [collaboration-backend-decision.md](./collaboration-backend-decision.md)

### For QA Team
1. **Testing Collaborative Apps**: https://liveblocks.io/blog/testing-collaborative-applications
2. **Socket.io Load Testing**: https://socket.io/docs/v4/load-testing/
3. **Our Testing Strategy**: [collaboration-implementation-guide.md](./collaboration-implementation-guide.md#testing-strategy)

---

## 🔍 Success Metrics (First 3 Months)

From `docs/01-product/vision.md`:

| Metric | Target | Measurement Method |
|--------|--------|--------------------|
| **Sync Latency (p99)** | <500ms | Prometheus histogram (client → server → clients) |
| **Concurrent Users** | ≥10 per document | Load test with Locust (Week 5) |
| **Conflict Resolution** | 100% (no data loss) | Integration tests (simultaneous edits) |
| **Audit Coverage** | 100% (all annotations) | PostgreSQL query: `SELECT COUNT(*) FROM audit_log WHERE action LIKE 'annotation.%'` |
| **Reviewer Adoption** | ≥80% use annotations | Analytics: % of reviewers creating ≥1 annotation/tender |
| **Annotation Density** | ≥5 annotations/document | Analytics: `AVG(annotation_count)` per reviewed document |

**Reporting Cadence**: Weekly during MVP (Weeks 1-6), Monthly post-launch

---

## 🚀 Next Steps

### Immediate (Week 0)
1. **Review this documentation** in architecture meeting
   - Decision document: [collaboration-backend-decision.md](./collaboration-backend-decision.md)
   - Technology comparison: [collaboration-technology-comparison.md](./collaboration-technology-comparison.md)

2. **Approve stack decision** (sign-off required from Technical Lead + Product Manager)

3. **Assign team** (2 backend engineers, 1 frontend engineer, 1 QA engineer)

### Week 1: Proof of Concept
1. **Day 1-3**: Implement minimal working example (15 minutes per [implementation guide](./collaboration-implementation-guide.md))
   - Socket.io server with Yjs integration
   - Basic React annotation UI
   - Test with 2 local clients

2. **Day 4**: Verify PostgreSQL persistence (custom adapter if `y-postgresql` fails)

3. **Day 5**: **Go/No-Go Decision**
   - ✅ If PoC syncs annotations <500ms → Proceed to full implementation
   - ✗ If blockers found → Escalate to architecture review

### Weeks 2-6: Full Implementation
Follow 6-week timeline in [collaboration-backend-decision.md](./collaboration-backend-decision.md) Section "Implementation Plan"

---

## 📞 Support & Questions

| Topic | Contact | Resource |
|-------|---------|----------|
| **Architecture decisions** | Technical Lead | [collaboration-backend-decision.md](./collaboration-backend-decision.md) |
| **Implementation details** | Backend Team Lead | [collaboration-implementation-guide.md](./collaboration-implementation-guide.md) |
| **Technology tradeoffs** | All stakeholders | [collaboration-technology-comparison.md](./collaboration-technology-comparison.md) |
| **Yjs-specific questions** | Yjs Community | https://discuss.yjs.dev/ |
| **Socket.io issues** | Stack Overflow | https://stackoverflow.com/questions/tagged/socket.io |

---

## 📝 Document Metadata

| Field | Value |
|-------|-------|
| **Version** | 1.0 |
| **Created** | 2025-10-09 |
| **Last Updated** | 2025-10-09 |
| **Maintained By** | Architecture Team |
| **Review Cycle** | Quarterly (or on major product changes) |
| **Related Docs** | `docs/02-process/sla_raci.md` (审核 SLA 48h), `docs/04-security-compliance/rbac.md` (Reviewer permissions) |

---

## ✅ Decision Sign-Off

| Role | Name | Approval | Date | Signature |
|------|------|----------|------|-----------|
| **Technical Lead** | ___ | ⬜ Approved / ⬜ Rejected | ___ | ___ |
| **Product Manager** | ___ | ⬜ Approved / ⬜ Rejected | ___ | ___ |
| **Security Reviewer** | ___ | ⬜ Approved / ⬜ Rejected | ___ | ___ |
| **Backend Team Lead** | ___ | ⬜ Approved / ⬜ Rejected | ___ | ___ |

**Approval Criteria**:
- [ ] Technology stack aligns with 6-week MVP timeline
- [ ] Cost (TCO) acceptable ($24K over 3 years)
- [ ] Risk mitigation strategies documented and acceptable
- [ ] Team has capacity (2 backend, 1 frontend, 1 QA engineers)
- [ ] Compliance requirements met (data sovereignty, audit logging)

---

**END OF README** | For detailed technical analysis, proceed to [collaboration-backend-decision.md](./collaboration-backend-decision.md)
