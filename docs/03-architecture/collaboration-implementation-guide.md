# Real-Time Annotation System Implementation Guide

**Companion to**: `collaboration-backend-decision.md`
**Target Audience**: Developers implementing the Yjs + Socket.io + PostgreSQL stack
**Timeline**: 6 weeks (see decision doc for breakdown)

---

## Quick Start

### Prerequisites

```bash
# Backend dependencies
npm install yjs y-socket.io socket.io ws express pg

# Frontend dependencies
npm install yjs y-socket.io socket.io-client react
```

### Minimal Working Example (15 minutes)

#### Backend (server.js)

```javascript
const express = require('express');
const http = require('http');
const { Server } = require('socket.io');
const { YSocketIO } = require('y-socket.io/dist/server');
const Y = require('yjs');
const { Pool } = require('pg');

const app = express();
const server = http.createServer(app);
const io = new Server(server, {
  cors: { origin: '*' } // Configure properly for production
});

// PostgreSQL connection pool
const pool = new Pool({
  user: process.env.DB_USER,
  host: process.env.DB_HOST,
  database: process.env.DB_NAME,
  password: process.env.DB_PASSWORD,
  port: 5432
});

// In-memory document cache (for demo - use Redis in production)
const docs = new Map();

// Custom persistence layer
const persistencePlugin = {
  async loadDocument(docName) {
    console.log(`Loading document: ${docName}`);

    try {
      const result = await pool.query(
        'SELECT ydoc_state FROM annotation_documents WHERE document_id = $1',
        [docName]
      );

      if (result.rows.length > 0) {
        // Deserialize from base64-encoded JSONB
        const stateVector = Buffer.from(result.rows[0].ydoc_state, 'base64');
        return stateVector;
      }

      return null; // New document
    } catch (error) {
      console.error('Error loading document:', error);
      return null;
    }
  },

  async saveDocument(docName, ydoc) {
    console.log(`Saving document: ${docName}`);

    try {
      // Encode Y.Doc state as Uint8Array, then base64
      const stateVector = Y.encodeStateAsUpdate(ydoc);
      const base64State = Buffer.from(stateVector).toString('base64');

      await pool.query(
        `INSERT INTO annotation_documents (document_id, ydoc_state, updated_at)
         VALUES ($1, $2, now())
         ON CONFLICT (document_id)
         DO UPDATE SET ydoc_state = $2, updated_at = now(), version = annotation_documents.version + 1`,
        [docName, base64State]
      );

      console.log(`Document ${docName} saved successfully`);
    } catch (error) {
      console.error('Error saving document:', error);
    }
  }
};

// Initialize y-socket.io server
const ysocketio = new YSocketIO(io, {
  authenticate: async (auth) => {
    // Integrate with your authentication system
    // For demo, accept any token
    console.log('Auth request:', auth);
    return auth.token ? { userId: auth.userId, role: 'reviewer' } : null;
  },

  // Load document from PostgreSQL on first connection
  onLoadDocument: async (docName) => {
    const savedState = await persistencePlugin.loadDocument(docName);

    if (savedState) {
      const ydoc = new Y.Doc();
      Y.applyUpdate(ydoc, new Uint8Array(savedState));
      docs.set(docName, ydoc);
      return ydoc;
    }

    // New document
    const ydoc = new Y.Doc();
    docs.set(docName, ydoc);
    return ydoc;
  },

  // Debounced persistence: save every 5 seconds or 100 operations
  onStoreDocument: async (docName, ydoc) => {
    await persistencePlugin.saveDocument(docName, ydoc);
  }
});

// Audit logging middleware
io.use((socket, next) => {
  socket.on('annotation:create', async (data) => {
    await pool.query(
      `INSERT INTO audit_log (actor, action, target, at, metadata)
       VALUES ($1, $2, $3, now(), $4)`,
      [
        socket.auth.userId,
        'annotation.create',
        `${data.documentId}/${data.annotationId}`,
        JSON.stringify(data)
      ]
    );
  });

  next();
});

server.listen(3001, () => {
  console.log('Annotation server running on port 3001');
});
```

#### Frontend (AnnotationEditor.jsx)

```javascript
import React, { useEffect, useState, useRef } from 'react';
import * as Y from 'yjs';
import { SocketIOProvider } from 'y-socket.io/dist/client';
import { io } from 'socket.io-client';

export function AnnotationEditor({ documentId, userId, userName }) {
  const [annotations, setAnnotations] = useState([]);
  const [selectedText, setSelectedText] = useState(null);
  const ydocRef = useRef(null);
  const providerRef = useRef(null);

  useEffect(() => {
    // Initialize Yjs document
    const ydoc = new Y.Doc();
    ydocRef.current = ydoc;

    // Connect to backend via Socket.io
    const socket = io('http://localhost:3001', {
      auth: { token: 'demo-token', userId }
    });

    const provider = new SocketIOProvider(
      socket,
      documentId,
      ydoc,
      { autoConnect: true }
    );
    providerRef.current = provider;

    // Subscribe to annotations map
    const annotationsMap = ydoc.getMap('annotations');

    const updateAnnotations = () => {
      const annotationsArray = Array.from(annotationsMap.entries()).map(([id, data]) => ({
        id,
        ...data
      }));
      setAnnotations(annotationsArray);
    };

    // Listen for changes
    annotationsMap.observe(updateAnnotations);
    updateAnnotations(); // Initial load

    // Cleanup
    return () => {
      provider.destroy();
      ydoc.destroy();
    };
  }, [documentId, userId]);

  const handleAddAnnotation = (text, range) => {
    const annotationsMap = ydocRef.current.getMap('annotations');
    const annotationId = `ann-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;

    ydocRef.current.transact(() => {
      annotationsMap.set(annotationId, {
        userId,
        userName,
        type: 'comment',
        text,
        range,
        status: 'open',
        createdAt: Date.now(),
        updatedAt: Date.now()
      });
    });

    // Audit log (send via Socket.io custom event)
    providerRef.current.socket.emit('annotation:create', {
      documentId,
      annotationId,
      type: 'comment',
      text,
      range
    });
  };

  const handleTextSelection = () => {
    const selection = window.getSelection();
    if (selection.rangeCount > 0 && !selection.isCollapsed) {
      const range = selection.getRangeAt(0);
      setSelectedText({
        text: selection.toString(),
        start: range.startOffset,
        end: range.endOffset
      });
    }
  };

  return (
    <div className="annotation-editor">
      <div
        className="document-content"
        onMouseUp={handleTextSelection}
      >
        {/* Your document content here */}
        <p>Lorem ipsum dolor sit amet...</p>
      </div>

      {selectedText && (
        <div className="annotation-toolbar">
          <button onClick={() => {
            const comment = prompt('Add comment:');
            if (comment) {
              handleAddAnnotation(comment, {
                start: selectedText.start,
                end: selectedText.end
              });
              setSelectedText(null);
            }
          }}>
            Add Comment
          </button>
        </div>
      )}

      <div className="annotations-panel">
        <h3>Annotations ({annotations.length})</h3>
        {annotations.map(ann => (
          <div key={ann.id} className="annotation-item">
            <div className="annotation-author">{ann.userName}</div>
            <div className="annotation-text">{ann.text}</div>
            <div className="annotation-meta">
              {new Date(ann.createdAt).toLocaleString()}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
```

---

## Production-Ready Implementation

### 1. Database Schema

```sql
-- Full schema with indexes and constraints
CREATE TABLE annotation_documents (
  id SERIAL PRIMARY KEY,
  document_id INT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  ydoc_state BYTEA NOT NULL, -- Binary format for efficiency
  version INT NOT NULL DEFAULT 1,
  created_at TIMESTAMP DEFAULT now(),
  updated_at TIMESTAMP DEFAULT now(),

  CONSTRAINT unique_document_annotation UNIQUE(document_id)
);

-- Indexes for performance
CREATE INDEX idx_annotation_documents_document_id ON annotation_documents(document_id);
CREATE INDEX idx_annotation_documents_updated_at ON annotation_documents(updated_at);

-- Materialized view for search/analytics
CREATE MATERIALIZED VIEW annotation_analytics AS
WITH parsed_annotations AS (
  SELECT
    ad.document_id,
    ad.version,
    ad.updated_at,
    encode(ad.ydoc_state, 'base64') AS state_encoded
  FROM annotation_documents ad
)
SELECT
  document_id,
  version,
  updated_at,
  octet_length(state_encoded) AS size_bytes
FROM parsed_annotations;

CREATE UNIQUE INDEX idx_annotation_analytics_document ON annotation_analytics(document_id);

-- Function to refresh analytics (call via cron or trigger)
CREATE OR REPLACE FUNCTION refresh_annotation_analytics()
RETURNS void AS $$
BEGIN
  REFRESH MATERIALIZED VIEW CONCURRENTLY annotation_analytics;
END;
$$ LANGUAGE plpgsql;

-- Audit log extensions (add to existing audit_log table)
ALTER TABLE audit_log
ADD COLUMN IF NOT EXISTS metadata JSONB;

CREATE INDEX idx_audit_log_metadata_gin ON audit_log USING gin(metadata);

-- Example audit log queries
-- 1. Get all annotations for a document
-- SELECT * FROM audit_log
-- WHERE action LIKE 'annotation.%'
-- AND target LIKE 'tender-123-%';

-- 2. Get annotation edit history
-- SELECT * FROM audit_log
-- WHERE action = 'annotation.edit'
-- AND metadata->>'annotationId' = 'ann-uuid-1'
-- ORDER BY at DESC;
```

### 2. Backend Service Architecture

#### File Structure

```
backend/
├── src/
│   ├── services/
│   │   ├── AnnotationService.js       # Business logic
│   │   ├── PersistenceService.js      # PostgreSQL persistence
│   │   ├── AuditService.js            # Audit logging
│   │   └── AuthService.js             # Authentication
│   ├── middleware/
│   │   ├── authMiddleware.js          # JWT validation
│   │   ├── rbacMiddleware.js          # Role-based access control
│   │   └── rateLimitMiddleware.js     # Prevent abuse
│   ├── websocket/
│   │   ├── AnnotationServer.js        # Main WebSocket server
│   │   └── presenceTracker.js         # User presence/cursors
│   ├── config/
│   │   ├── database.js                # PostgreSQL config
│   │   └── websocket.js               # Socket.io config
│   └── index.js                       # Entry point
├── tests/
│   ├── integration/
│   │   ├── annotation.test.js         # Multi-client tests
│   │   └── persistence.test.js        # DB persistence tests
│   └── unit/
│       └── AnnotationService.test.js
└── package.json
```

#### AnnotationService.js

```javascript
const Y = require('yjs');
const { Pool } = require('pg');
const logger = require('./logger');

class AnnotationService {
  constructor(dbPool, auditService) {
    this.pool = dbPool;
    this.auditService = auditService;
    this.docCache = new Map(); // In-memory cache (use Redis for multi-server)
    this.saveQueue = new Map(); // Debounce buffer
  }

  /**
   * Load Y.Doc from PostgreSQL
   * @param {string} documentId - Foreign key to documents table
   * @returns {Y.Doc}
   */
  async loadDocument(documentId) {
    // Check cache first
    if (this.docCache.has(documentId)) {
      logger.debug(`Cache hit for document ${documentId}`);
      return this.docCache.get(documentId);
    }

    try {
      const result = await this.pool.query(
        'SELECT ydoc_state FROM annotation_documents WHERE document_id = $1',
        [documentId]
      );

      const ydoc = new Y.Doc();

      if (result.rows.length > 0 && result.rows[0].ydoc_state) {
        // Apply saved state
        const stateVector = result.rows[0].ydoc_state; // Already BYTEA
        Y.applyUpdate(ydoc, stateVector);
        logger.info(`Loaded document ${documentId} from database`);
      } else {
        logger.info(`New document ${documentId} created`);
      }

      // Cache document
      this.docCache.set(documentId, ydoc);

      // Set up auto-save on changes (debounced)
      this.setupAutoSave(documentId, ydoc);

      return ydoc;
    } catch (error) {
      logger.error(`Error loading document ${documentId}:`, error);
      throw error;
    }
  }

  /**
   * Save Y.Doc to PostgreSQL (debounced)
   * @param {string} documentId
   * @param {Y.Doc} ydoc
   */
  setupAutoSave(documentId, ydoc) {
    let saveTimeout = null;
    let operationCount = 0;

    ydoc.on('update', (update, origin, doc) => {
      operationCount++;

      // Debounce: Save after 5 seconds OR 100 operations
      clearTimeout(saveTimeout);

      if (operationCount >= 100) {
        this.saveDocument(documentId, ydoc);
        operationCount = 0;
      } else {
        saveTimeout = setTimeout(() => {
          this.saveDocument(documentId, ydoc);
          operationCount = 0;
        }, 5000);
      }
    });
  }

  /**
   * Persist Y.Doc to PostgreSQL
   * @param {string} documentId
   * @param {Y.Doc} ydoc
   */
  async saveDocument(documentId, ydoc) {
    try {
      const stateVector = Y.encodeStateAsUpdate(ydoc);

      await this.pool.query(
        `INSERT INTO annotation_documents (document_id, ydoc_state, updated_at)
         VALUES ($1, $2, now())
         ON CONFLICT (document_id)
         DO UPDATE SET
           ydoc_state = $2,
           updated_at = now(),
           version = annotation_documents.version + 1`,
        [documentId, Buffer.from(stateVector)]
      );

      logger.info(`Document ${documentId} saved successfully`);
    } catch (error) {
      logger.error(`Error saving document ${documentId}:`, error);
      throw error;
    }
  }

  /**
   * Create annotation with audit logging
   * @param {string} documentId
   * @param {object} annotationData
   * @param {string} userId
   */
  async createAnnotation(documentId, annotationData, userId) {
    const ydoc = await this.loadDocument(documentId);
    const annotationsMap = ydoc.getMap('annotations');

    const annotationId = `ann-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;

    ydoc.transact(() => {
      annotationsMap.set(annotationId, {
        ...annotationData,
        userId,
        createdAt: Date.now(),
        updatedAt: Date.now()
      });
    });

    // Audit log
    await this.auditService.log({
      actor: userId,
      action: 'annotation.create',
      target: `${documentId}/${annotationId}`,
      metadata: annotationData
    });

    return annotationId;
  }

  /**
   * Validate RBAC permissions
   * @param {string} userId
   * @param {string} documentId
   * @param {string} action - 'read' | 'write' | 'delete'
   */
  async checkPermissions(userId, documentId, action) {
    // Integrate with your RBAC system (see docs/04-security-compliance/rbac.md)
    // Example: Check if user is assigned reviewer for this tender
    const result = await this.pool.query(
      `SELECT r.role FROM reviewers r
       JOIN documents d ON d.tender_id = r.tender_id
       WHERE r.user_id = $1 AND d.id = $2`,
      [userId, documentId]
    );

    if (result.rows.length === 0) {
      throw new Error(`User ${userId} not authorized for document ${documentId}`);
    }

    const role = result.rows[0].role;

    // Role-based permissions
    const permissions = {
      'TechReviewer': ['read', 'write'],
      'LegalReviewer': ['read', 'write'],
      'FinanceReviewer': ['read', 'write'],
      'BidManager': ['read', 'write', 'delete'],
      'Viewer': ['read']
    };

    if (!permissions[role] || !permissions[role].includes(action)) {
      throw new Error(`User ${userId} lacks '${action}' permission (role: ${role})`);
    }

    return true;
  }
}

module.exports = AnnotationService;
```

#### AnnotationServer.js

```javascript
const express = require('express');
const http = require('http');
const { Server } = require('socket.io');
const { YSocketIO } = require('y-socket.io/dist/server');
const AnnotationService = require('./services/AnnotationService');
const AuditService = require('./services/AuditService');
const AuthService = require('./services/AuthService');
const dbPool = require('./config/database');
const logger = require('./logger');

class AnnotationServer {
  constructor(port = 3001) {
    this.port = port;
    this.app = express();
    this.server = http.createServer(this.app);
    this.io = new Server(this.server, {
      cors: {
        origin: process.env.CORS_ORIGIN || 'http://localhost:3000',
        credentials: true
      },
      pingTimeout: 60000,
      pingInterval: 25000
    });

    this.auditService = new AuditService(dbPool);
    this.annotationService = new AnnotationService(dbPool, this.auditService);
    this.authService = new AuthService();

    this.setupMiddleware();
    this.setupYjsProvider();
    this.setupCustomEvents();
  }

  setupMiddleware() {
    // Socket.io authentication
    this.io.use(async (socket, next) => {
      try {
        const token = socket.handshake.auth.token;
        const user = await this.authService.verifyToken(token);

        socket.userId = user.id;
        socket.userName = user.name;
        socket.userRole = user.role;

        logger.info(`User ${user.id} authenticated`);
        next();
      } catch (error) {
        logger.error('Authentication failed:', error);
        next(new Error('Authentication failed'));
      }
    });

    // Rate limiting (prevent spam)
    const rateLimiter = new Map(); // Use Redis in production

    this.io.use((socket, next) => {
      const userId = socket.userId;
      const now = Date.now();

      if (!rateLimiter.has(userId)) {
        rateLimiter.set(userId, []);
      }

      const requests = rateLimiter.get(userId).filter(ts => now - ts < 60000);

      if (requests.length > 100) { // Max 100 requests/minute
        next(new Error('Rate limit exceeded'));
      } else {
        requests.push(now);
        rateLimiter.set(userId, requests);
        next();
      }
    });
  }

  setupYjsProvider() {
    const ysocketio = new YSocketIO(this.io, {
      // Load document with RBAC check
      onLoadDocument: async (documentName, socket) => {
        try {
          // Check permissions
          await this.annotationService.checkPermissions(
            socket.userId,
            documentName,
            'read'
          );

          const ydoc = await this.annotationService.loadDocument(documentName);

          logger.info(`Document ${documentName} loaded for user ${socket.userId}`);
          return ydoc;
        } catch (error) {
          logger.error(`Error loading document ${documentName}:`, error);
          throw error;
        }
      },

      // Debounced persistence
      onStoreDocument: async (documentName, ydoc) => {
        await this.annotationService.saveDocument(documentName, ydoc);
      },

      // Custom awareness data (presence)
      awarenessFilter: (awarenessUpdate, socket) => {
        // Add user metadata to awareness
        return {
          ...awarenessUpdate,
          userId: socket.userId,
          userName: socket.userName,
          userRole: socket.userRole
        };
      }
    });
  }

  setupCustomEvents() {
    this.io.on('connection', (socket) => {
      logger.info(`Socket ${socket.id} connected (user: ${socket.userId})`);

      // Custom event: Create annotation
      socket.on('annotation:create', async (data) => {
        try {
          await this.annotationService.checkPermissions(
            socket.userId,
            data.documentId,
            'write'
          );

          const annotationId = await this.annotationService.createAnnotation(
            data.documentId,
            data,
            socket.userId
          );

          socket.emit('annotation:created', { annotationId });
        } catch (error) {
          socket.emit('error', { message: error.message });
        }
      });

      // Custom event: Resolve annotation
      socket.on('annotation:resolve', async (data) => {
        try {
          await this.annotationService.checkPermissions(
            socket.userId,
            data.documentId,
            'write'
          );

          await this.auditService.log({
            actor: socket.userId,
            action: 'annotation.resolve',
            target: `${data.documentId}/${data.annotationId}`,
            metadata: {}
          });

          socket.emit('annotation:resolved', { annotationId: data.annotationId });
        } catch (error) {
          socket.emit('error', { message: error.message });
        }
      });

      socket.on('disconnect', () => {
        logger.info(`Socket ${socket.id} disconnected (user: ${socket.userId})`);
      });
    });
  }

  start() {
    this.server.listen(this.port, () => {
      logger.info(`Annotation server running on port ${this.port}`);
    });
  }
}

module.exports = AnnotationServer;

// Start server
if (require.main === module) {
  const server = new AnnotationServer(process.env.PORT || 3001);
  server.start();
}
```

---

### 3. Frontend React Component (Production)

```javascript
// hooks/useAnnotations.js
import { useEffect, useState, useRef, useCallback } from 'react';
import * as Y from 'yjs';
import { SocketIOProvider } from 'y-socket.io/dist/client';
import { io } from 'socket.io-client';

export function useAnnotations(documentId, authToken, userId) {
  const [annotations, setAnnotations] = useState([]);
  const [presence, setPresence] = useState([]);
  const [syncStatus, setSyncStatus] = useState('disconnected'); // disconnected | connecting | synced
  const ydocRef = useRef(null);
  const providerRef = useRef(null);

  useEffect(() => {
    if (!documentId || !authToken) return;

    // Initialize Yjs document
    const ydoc = new Y.Doc();
    ydocRef.current = ydoc;

    // Connect to backend
    const socket = io(process.env.REACT_APP_WS_URL, {
      auth: { token: authToken },
      reconnection: true,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 5000,
      reconnectionAttempts: Infinity
    });

    socket.on('connect', () => {
      console.log('Socket.io connected');
      setSyncStatus('connecting');
    });

    socket.on('disconnect', () => {
      console.log('Socket.io disconnected');
      setSyncStatus('disconnected');
    });

    const provider = new SocketIOProvider(
      socket,
      documentId,
      ydoc,
      { autoConnect: true }
    );
    providerRef.current = provider;

    provider.on('sync', (synced) => {
      console.log(`Sync status: ${synced}`);
      setSyncStatus(synced ? 'synced' : 'connecting');
    });

    // Subscribe to annotations
    const annotationsMap = ydoc.getMap('annotations');

    const updateAnnotations = () => {
      const annotationsArray = Array.from(annotationsMap.entries())
        .map(([id, data]) => ({ id, ...data }))
        .filter(ann => ann.status !== 'deleted') // Soft delete
        .sort((a, b) => a.createdAt - b.createdAt);

      setAnnotations(annotationsArray);
    };

    annotationsMap.observe(updateAnnotations);
    updateAnnotations();

    // Subscribe to presence (awareness)
    const awareness = provider.awareness;

    const updatePresence = () => {
      const states = Array.from(awareness.getStates().entries())
        .map(([clientId, state]) => ({
          clientId,
          userId: state.userId,
          userName: state.userName,
          cursor: state.cursor,
          color: state.color
        }))
        .filter(state => state.userId !== userId); // Exclude self

      setPresence(states);
    };

    awareness.on('change', updatePresence);
    updatePresence();

    // Set local presence
    awareness.setLocalStateField('userId', userId);
    awareness.setLocalStateField('color', generateColor(userId));

    // Cleanup
    return () => {
      provider.destroy();
      ydoc.destroy();
      socket.close();
    };
  }, [documentId, authToken, userId]);

  // Create annotation
  const createAnnotation = useCallback((text, range, type = 'comment') => {
    if (!ydocRef.current) return;

    const annotationsMap = ydocRef.current.getMap('annotations');
    const annotationId = `ann-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;

    ydocRef.current.transact(() => {
      annotationsMap.set(annotationId, {
        userId,
        type,
        text,
        range,
        status: 'open',
        createdAt: Date.now(),
        updatedAt: Date.now()
      });
    });

    // Audit log via custom event
    providerRef.current?.socket.emit('annotation:create', {
      documentId,
      annotationId,
      type,
      text,
      range
    });

    return annotationId;
  }, [documentId, userId]);

  // Update annotation
  const updateAnnotation = useCallback((annotationId, updates) => {
    if (!ydocRef.current) return;

    const annotationsMap = ydocRef.current.getMap('annotations');
    const existing = annotationsMap.get(annotationId);

    if (!existing) {
      console.warn(`Annotation ${annotationId} not found`);
      return;
    }

    ydocRef.current.transact(() => {
      annotationsMap.set(annotationId, {
        ...existing,
        ...updates,
        updatedAt: Date.now()
      });
    });
  }, []);

  // Delete annotation (soft delete)
  const deleteAnnotation = useCallback((annotationId) => {
    updateAnnotation(annotationId, { status: 'deleted' });
  }, [updateAnnotation]);

  // Update cursor position
  const updateCursor = useCallback((position) => {
    if (!providerRef.current) return;

    providerRef.current.awareness.setLocalStateField('cursor', position);
  }, []);

  return {
    annotations,
    presence,
    syncStatus,
    createAnnotation,
    updateAnnotation,
    deleteAnnotation,
    updateCursor
  };
}

// Utility: Generate consistent color per user
function generateColor(userId) {
  const hash = userId.split('').reduce((acc, char) => acc + char.charCodeAt(0), 0);
  const hue = hash % 360;
  return `hsl(${hue}, 70%, 60%)`;
}
```

---

## Testing Strategy

### Integration Test Example

```javascript
// tests/integration/annotation.test.js
const { describe, it, beforeAll, afterAll, expect } = require('@jest/globals');
const AnnotationServer = require('../../src/websocket/AnnotationServer');
const io = require('socket.io-client');
const Y = require('yjs');
const { SocketIOProvider } = require('y-socket.io/dist/client');

describe('Annotation Collaboration', () => {
  let server;
  let client1, client2;
  let ydoc1, ydoc2;

  beforeAll((done) => {
    server = new AnnotationServer(3002);
    server.start();

    setTimeout(() => {
      // Connect two clients
      const socket1 = io('http://localhost:3002', {
        auth: { token: 'test-token-user1' }
      });

      const socket2 = io('http://localhost:3002', {
        auth: { token: 'test-token-user2' }
      });

      ydoc1 = new Y.Doc();
      ydoc2 = new Y.Doc();

      client1 = new SocketIOProvider(socket1, 'test-doc-1', ydoc1);
      client2 = new SocketIOProvider(socket2, 'test-doc-1', ydoc2);

      // Wait for sync
      Promise.all([
        new Promise(resolve => client1.on('sync', resolve)),
        new Promise(resolve => client2.on('sync', resolve))
      ]).then(() => done());
    }, 1000);
  });

  afterAll(() => {
    client1.destroy();
    client2.destroy();
    ydoc1.destroy();
    ydoc2.destroy();
    server.server.close();
  });

  it('should sync annotations between clients', (done) => {
    const annotations1 = ydoc1.getMap('annotations');
    const annotations2 = ydoc2.getMap('annotations');

    // Client 2 observes changes
    annotations2.observe(() => {
      if (annotations2.size === 1) {
        const annotation = Array.from(annotations2.values())[0];
        expect(annotation.text).toBe('Test comment from client 1');
        done();
      }
    });

    // Client 1 creates annotation
    ydoc1.transact(() => {
      annotations1.set('ann-test-1', {
        userId: 'user-1',
        text: 'Test comment from client 1',
        range: { start: 10, end: 20 },
        status: 'open',
        createdAt: Date.now()
      });
    });
  });

  it('should handle concurrent edits without data loss', (done) => {
    const annotations1 = ydoc1.getMap('annotations');
    const annotations2 = ydoc2.getMap('annotations');

    // Both clients create annotations simultaneously
    ydoc1.transact(() => {
      annotations1.set('ann-test-2', {
        userId: 'user-1',
        text: 'Client 1 annotation',
        createdAt: Date.now()
      });
    });

    ydoc2.transact(() => {
      annotations2.set('ann-test-3', {
        userId: 'user-2',
        text: 'Client 2 annotation',
        createdAt: Date.now()
      });
    });

    // Wait for convergence
    setTimeout(() => {
      expect(annotations1.size).toBe(annotations2.size);
      expect(annotations1.size).toBeGreaterThanOrEqual(2);
      done();
    }, 2000);
  });

  it('should sync within <500ms', (done) => {
    const annotations1 = ydoc1.getMap('annotations');
    const annotations2 = ydoc2.getMap('annotations');

    const startTime = Date.now();

    annotations2.observe(() => {
      if (annotations2.has('ann-latency-test')) {
        const latency = Date.now() - startTime;
        expect(latency).toBeLessThan(500);
        done();
      }
    });

    annotations1.set('ann-latency-test', {
      userId: 'user-1',
      text: 'Latency test',
      createdAt: Date.now()
    });
  });
});
```

---

## Deployment Checklist

### Environment Variables

```bash
# .env.production
DB_HOST=postgres.example.com
DB_NAME=bid_workflow
DB_USER=annotations_service
DB_PASSWORD=<secure-password>
DB_POOL_SIZE=20

WS_PORT=3001
WS_CORS_ORIGIN=https://app.example.com

AUTH_JWT_SECRET=<secure-secret>
AUTH_JWT_EXPIRY=1h

LOG_LEVEL=info
NODE_ENV=production
```

### Docker Compose

```yaml
version: '3.8'

services:
  annotation-server:
    build: ./backend
    ports:
      - "3001:3001"
    environment:
      - DB_HOST=postgres
      - DB_NAME=bid_workflow
      - DB_USER=${DB_USER}
      - DB_PASSWORD=${DB_PASSWORD}
      - WS_PORT=3001
    depends_on:
      - postgres
    restart: unless-stopped

  postgres:
    image: postgres:15
    volumes:
      - postgres-data:/var/lib/postgresql/data
      - ./docs/03-architecture/data-model/schema.sql:/docker-entrypoint-initdb.d/init.sql
    environment:
      - POSTGRES_DB=bid_workflow
      - POSTGRES_USER=${DB_USER}
      - POSTGRES_PASSWORD=${DB_PASSWORD}
    ports:
      - "5432:5432"

volumes:
  postgres-data:
```

### Monitoring (Prometheus Metrics)

```javascript
// Add to AnnotationServer.js
const promClient = require('prom-client');

// Metrics
const syncLatency = new promClient.Histogram({
  name: 'annotation_sync_latency_ms',
  help: 'Latency of annotation sync between clients',
  buckets: [50, 100, 200, 500, 1000, 2000]
});

const activeConnections = new promClient.Gauge({
  name: 'annotation_active_connections',
  help: 'Number of active WebSocket connections'
});

const annotationOperations = new promClient.Counter({
  name: 'annotation_operations_total',
  help: 'Total annotation operations',
  labelNames: ['operation'] // create, update, delete
});

// Expose metrics endpoint
this.app.get('/metrics', async (req, res) => {
  res.set('Content-Type', promClient.register.contentType);
  res.end(await promClient.register.metrics());
});
```

---

## Troubleshooting

### Common Issues

#### 1. "Document not syncing between clients"

**Symptoms**: Annotations created by one user don't appear for others

**Diagnosis**:
```javascript
// Check provider sync status
provider.on('sync', (synced) => {
  console.log('Synced:', synced);
});

// Check WebSocket connection
provider.socket.on('connect', () => console.log('Connected'));
provider.socket.on('disconnect', (reason) => console.log('Disconnected:', reason));
```

**Solutions**:
- Verify `document_id` is identical across clients
- Check CORS configuration on backend
- Inspect network tab for WebSocket errors (401 auth, 403 RBAC)
- Ensure y-socket.io versions match on client and server

---

#### 2. "High latency (>1s) on annotation sync"

**Symptoms**: Noticeable delay before annotations appear for other users

**Diagnosis**:
```javascript
// Measure round-trip time
const startTime = Date.now();
annotationsMap.set('ping-test', { timestamp: startTime });

// On other client:
annotationsMap.observe(() => {
  if (annotationsMap.has('ping-test')) {
    const latency = Date.now() - annotationsMap.get('ping-test').timestamp;
    console.log('Latency:', latency, 'ms');
  }
});
```

**Solutions**:
- **Network**: Check VPN/firewall latency (ping WebSocket server)
- **Database**: Slow PostgreSQL writes (disable synchronous persistence during testing)
- **Payload size**: Large Y.Doc state (compress with `Y.encodeStateVector()`)
- **Server CPU**: Profile Node.js process (use `clinic.js` or `0x`)

---

#### 3. "Memory leak on backend"

**Symptoms**: Node.js process memory grows over time

**Diagnosis**:
```bash
# Enable Node.js heap profiling
node --inspect --max-old-space-size=4096 src/index.js

# Use Chrome DevTools or clinic.js
npx clinic doctor -- node src/index.js
```

**Solutions**:
- **Y.Doc cache**: Implement TTL eviction (LRU cache with `lru-cache` package)
- **Event listeners**: Ensure `ydoc.destroy()` called on disconnect
- **Debounce buffer**: Clear `saveQueue` after persistence

---

## Performance Optimization

### 1. Use Binary Encoding for Persistence

```javascript
// More efficient than base64
const stateVector = Y.encodeStateAsUpdate(ydoc);
await pool.query(
  'UPDATE annotation_documents SET ydoc_state = $1 WHERE document_id = $2',
  [stateVector, documentId] // PostgreSQL BYTEA
);
```

### 2. Implement Redis Pub/Sub for Horizontal Scaling

```javascript
// Share Y.Doc updates across multiple servers
const Redis = require('ioredis');
const subscriber = new Redis();
const publisher = new Redis();

subscriber.subscribe(`ydoc-updates:${documentId}`);

subscriber.on('message', (channel, message) => {
  const update = Buffer.from(message, 'base64');
  Y.applyUpdate(ydoc, update);
});

ydoc.on('update', (update) => {
  publisher.publish(
    `ydoc-updates:${documentId}`,
    Buffer.from(update).toString('base64')
  );
});
```

### 3. Compress Large Documents

```javascript
const pako = require('pako');

// Compress before saving
const stateVector = Y.encodeStateAsUpdate(ydoc);
const compressed = pako.deflate(stateVector);

await pool.query(
  'UPDATE annotation_documents SET ydoc_state = $1',
  [compressed]
);

// Decompress on load
const result = await pool.query('SELECT ydoc_state FROM ...');
const decompressed = pako.inflate(result.rows[0].ydoc_state);
Y.applyUpdate(ydoc, decompressed);
```

---

## Next Steps

1. **Week 1**: Implement basic Socket.io + Yjs integration (follow "Minimal Working Example")
2. **Week 2**: Add PostgreSQL persistence and RBAC middleware
3. **Week 3**: Build React annotation UI component
4. **Week 4**: Integration testing (multi-client scenarios)
5. **Week 5**: Load testing and performance tuning
6. **Week 6**: Production deployment and monitoring setup

**Reference Decision Document**: `/Users/youjia/dev/bid-workflow/docs/03-architecture/collaboration-backend-decision.md`

---

**Document Version**: 1.0
**Last Updated**: 2025-10-09
**Maintained By**: Backend Team
