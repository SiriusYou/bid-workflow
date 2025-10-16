# Deadline Extraction Reference Implementation

**Companion to**: `deadline-extraction-decision.md`

This document provides code samples and integration patterns for implementing the hybrid deadline extraction approach.

---

## Quick Start

### Installation

```bash
pip install dateparser transformers torch PyPDF2 python-docx regex
```

### Basic Usage

```python
from deadline_extractor import DeadlineExtractor

extractor = DeadlineExtractor()

# Extract from PDF
deadlines = extractor.extract_from_file("tender_notice.pdf")
# Returns: {
#   'clarification': ExtractionResult(deadline_type='clarification', datetime=datetime(2025, 10, 9, 14, 0), confidence=0.95, method='regex', raw_text='...'),
#   'submission': ExtractionResult(deadline_type='submission', datetime=datetime(2025, 10, 15, 17, 0), confidence=1.0, method='regex', raw_text='...'),
#   'opening': ExtractionResult(deadline_type='opening', datetime=datetime(2025, 10, 16, 9, 0), confidence=0.88, method='ml', raw_text='...')
# }

# Check if manual review needed
if extractor.requires_manual_review(deadlines):
    # Show FR-010 manual review UI
    show_review_ui(deadlines)
```

---

## Core Implementation

### 1. DeadlineExtractor Class

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Tuple
import re
from dateparser import parse
from transformers import pipeline

@dataclass
class ExtractionResult:
    """Single deadline extraction result."""
    deadline_type: str  # 'clarification', 'submission', 'opening'
    datetime: Optional[datetime]
    confidence: float  # 0.0 to 1.0
    method: str  # 'regex', 'ml', 'manual'
    raw_text: str  # Original text excerpt for manual review


class DeadlineExtractor:
    """Hybrid deadline extractor using regex + ML fallback."""

    # Confidence thresholds
    THRESHOLD_AUTO_ACCEPT = 0.85
    THRESHOLD_ML_FALLBACK = 0.75

    # Chinese date regex patterns
    PATTERNS = {
        'full_chinese': r'(\d{4})年(\d{1,2})月(\d{1,2})日[\s\u4e00-\u9fff]*(\d{1,2})[:\：](\d{2})',
        'date_only': r'(\d{4})年(\d{1,2})月(\d{1,2})日',
        'iso_format': r'(\d{4})[-\.\/](\d{1,2})[-\.\/](\d{1,2})',
        'month_day': r'(\d{1,2})月(\d{1,2})日',
    }

    # Deadline type keywords
    KEYWORDS = {
        'clarification': r'澄清|答疑|质疑|解答',
        'submission': r'投标截止|提交截止|递交截止|投递截止',
        'opening': r'开标|开启|唱标',
    }

    def __init__(self, use_ml: bool = True):
        """
        Initialize extractor.

        Args:
            use_ml: Enable ML fallback (requires GPU for best performance)
        """
        self.use_ml = use_ml
        if use_ml:
            self._load_ml_model()

    def _load_ml_model(self):
        """Load HuggingFace NER model for fallback."""
        try:
            # Check for GPU availability with optional torch import
            try:
                import torch
                device = 0 if torch.cuda.is_available() else -1  # GPU if available
            except ImportError:
                device = -1  # Fallback to CPU if torch not installed
                logger.warning("torch not available, using CPU for NER model")

            self.ner_pipeline = pipeline(
                "ner",
                model="shibing624/bert4ner-base-chinese",
                aggregation_strategy="simple",
                device=device
            )
        except Exception as e:
            print(f"Warning: ML model loading failed, falling back to regex-only mode: {e}")
            self.use_ml = False

    def extract_from_file(self, filepath: str) -> dict[str, ExtractionResult]:
        """
        Extract deadlines from PDF or DOCX file.

        Returns:
            {
                'clarification': ExtractionResult(...),
                'submission': ExtractionResult(...),
                'opening': ExtractionResult(...)
            }
        """
        # Extract text from document
        text = self._extract_text(filepath)

        # Stage 1: Regex extraction
        results = self._regex_extract(text)

        # Stage 2: ML fallback for low-confidence results
        if self.use_ml:
            for dl_type, result in results.items():
                if result.confidence < self.THRESHOLD_ML_FALLBACK:
                    ml_result = self._ml_extract(text, dl_type)
                    if ml_result.confidence > result.confidence:
                        results[dl_type] = ml_result

        return results

    def _extract_text(self, filepath: str) -> str:
        """Extract text from PDF or DOCX."""
        if filepath.endswith('.pdf'):
            return self._extract_from_pdf(filepath)
        elif filepath.endswith('.docx'):
            return self._extract_from_docx(filepath)
        else:
            raise ValueError(f"Unsupported file format: {filepath}")

    def _extract_from_pdf(self, filepath: str) -> str:
        """Extract text from PDF."""
        import PyPDF2
        with open(filepath, 'rb') as f:
            reader = PyPDF2.PdfReader(f)
            text = ""
            for page in reader.pages:
                text += page.extract_text()
        return text

    def _extract_from_docx(self, filepath: str) -> str:
        """Extract text from DOCX."""
        from docx import Document
        doc = Document(filepath)
        return "\n".join([para.text for para in doc.paragraphs])

    def _regex_extract(self, text: str) -> dict[str, ExtractionResult]:
        """Stage 1: Rule-based extraction with keyword proximity."""
        results = {}

        for dl_type, keyword_pattern in self.KEYWORDS.items():
            # Find keyword occurrences
            keyword_matches = list(re.finditer(keyword_pattern, text))

            if not keyword_matches:
                # No keyword found, return null result
                results[dl_type] = ExtractionResult(
                    deadline_type=dl_type,
                    datetime=None,
                    confidence=0.0,
                    method='regex',
                    raw_text=""
                )
                continue

            # Extract dates near keywords (within 50 chars)
            candidates = []
            for kw_match in keyword_matches:
                window_start = max(0, kw_match.start() - 50)
                window_end = min(len(text), kw_match.end() + 100)
                window_text = text[window_start:window_end]

                # Try dateparser first (handles multiple formats)
                date = parse(window_text, languages=['zh'])
                if date:
                    candidates.append((date, 0.9, window_text))
                else:
                    # Fallback to manual regex patterns
                    for pattern_name, pattern in self.PATTERNS.items():
                        match = re.search(pattern, window_text)
                        if match:
                            date = self._parse_regex_match(match, pattern_name)
                            if date:
                                candidates.append((date, 0.8, window_text))
                                break

            # Confidence scoring based on number of matches
            if len(candidates) == 1:
                # Single match = high confidence
                results[dl_type] = ExtractionResult(
                    deadline_type=dl_type,
                    datetime=candidates[0][0],
                    confidence=0.95,
                    method='regex',
                    raw_text=candidates[0][2]
                )
            elif len(candidates) > 1:
                # Multiple matches = medium confidence (use first, trigger ML)
                results[dl_type] = ExtractionResult(
                    deadline_type=dl_type,
                    datetime=candidates[0][0],
                    confidence=0.60,  # Below ML fallback threshold
                    method='regex',
                    raw_text=candidates[0][2]
                )
            else:
                # No dates found near keyword
                results[dl_type] = ExtractionResult(
                    deadline_type=dl_type,
                    datetime=None,
                    confidence=0.0,
                    method='regex',
                    raw_text=""
                )

        return results

    def _parse_regex_match(self, match: re.Match, pattern_name: str) -> Optional[datetime]:
        """Convert regex match to datetime object."""
        try:
            if pattern_name == 'full_chinese':
                year, month, day, hour, minute = match.groups()
                return datetime(int(year), int(month), int(day), int(hour), int(minute))
            elif pattern_name == 'date_only':
                year, month, day = match.groups()
                return datetime(int(year), int(month), int(day))
            elif pattern_name == 'iso_format':
                year, month, day = match.groups()
                return datetime(int(year), int(month), int(day))
            elif pattern_name == 'month_day':
                # Infer year from current year or document context
                month, day = match.groups()
                year = datetime.now().year  # Simple heuristic
                return datetime(int(year), int(month), int(day))
        except (ValueError, TypeError):
            return None

    def _ml_extract(self, text: str, dl_type: str) -> ExtractionResult:
        """Stage 2: ML-based extraction for ambiguous cases."""
        if not self.use_ml:
            return ExtractionResult(
                deadline_type=dl_type,
                datetime=None,
                confidence=0.0,
                method='ml',
                raw_text=""
            )

        # Run NER on full document
        entities = self.ner_pipeline(text)

        # Filter TIME entities
        time_entities = [e for e in entities if e['entity_group'] == 'TIME']

        # Find TIME entities near deadline keywords
        keyword_pattern = self.KEYWORDS[dl_type]
        keyword_matches = list(re.finditer(keyword_pattern, text))

        best_match = None
        best_score = 0.0

        for entity in time_entities:
            # Get entity position in text
            entity_start = entity['start']

            # Check proximity to keywords
            for kw_match in keyword_matches:
                distance = abs(entity_start - kw_match.start())
                if distance < 100:  # Within 100 characters
                    # Higher score for closer matches
                    proximity_score = max(0, 1.0 - distance / 100.0)
                    combined_score = entity['score'] * 0.7 + proximity_score * 0.3

                    if combined_score > best_score:
                        best_match = entity
                        best_score = combined_score

        if best_match:
            # Parse the extracted time entity
            date_text = best_match['word']
            parsed_date = parse(date_text, languages=['zh'])

            return ExtractionResult(
                deadline_type=dl_type,
                datetime=parsed_date,
                confidence=best_score,
                method='ml',
                raw_text=text[max(0, best_match['start']-50):best_match['end']+50]
            )
        else:
            return ExtractionResult(
                deadline_type=dl_type,
                datetime=None,
                confidence=0.0,
                method='ml',
                raw_text=""
            )

    def requires_manual_review(self, results: dict[str, ExtractionResult]) -> bool:
        """
        Check if any results require manual review (FR-010 UI).

        Criteria:
        - Any deadline with confidence < 0.85
        - Submission deadline missing (required field)
        """
        # Submission deadline is required
        if results['submission'].datetime is None:
            return True

        # Any low-confidence result triggers review
        for result in results.values():
            if result.confidence < self.THRESHOLD_AUTO_ACCEPT:
                return True

        return False
```

---

## 2. Database Storage

### SQL Schema Integration

```python
from sqlalchemy import Column, String, DateTime, Float, Boolean, JSON
from sqlalchemy.dialects.postgresql import UUID
import uuid

class Tender(Base):
    __tablename__ = 'tender'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False)

    # Extracted deadlines
    clarification_deadline = Column(DateTime, nullable=True)
    submission_deadline = Column(DateTime, nullable=False)
    opening_date = Column(DateTime, nullable=True)

    # Extraction metadata
    deadline_extraction_confidence = Column(JSON)  # {'clarification': 0.95, ...}
    deadline_extraction_method = Column(String(20))  # 'regex', 'ml', 'manual'
    requires_manual_review = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.now)


def store_extraction_results(tender_id: UUID, results: dict[str, ExtractionResult]):
    """Store extraction results in database."""
    session = get_db_session()

    tender = session.query(Tender).filter(Tender.id == tender_id).first()

    # Update deadline fields
    tender.clarification_deadline = results['clarification'].datetime
    tender.submission_deadline = results['submission'].datetime
    tender.opening_date = results['opening'].datetime

    # Store confidence scores
    tender.deadline_extraction_confidence = {
        'clarification': results['clarification'].confidence,
        'submission': results['submission'].confidence,
        'opening': results['opening'].confidence,
    }

    # Determine primary method (highest confidence result)
    methods = [r.method for r in results.values()]
    tender.deadline_extraction_method = max(set(methods), key=methods.count)

    # Check if manual review needed
    extractor = DeadlineExtractor()
    tender.requires_manual_review = extractor.requires_manual_review(results)

    session.commit()
```

---

## 3. Manual Review UI (FR-010)

### API Endpoint

```python
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

class DeadlineReviewRequest(BaseModel):
    tender_id: str
    clarification_deadline: Optional[datetime]
    submission_deadline: datetime  # Required
    opening_date: Optional[datetime]

@router.get("/api/v1/tenders/{tender_id}/deadline-review")
def get_deadline_review_data(tender_id: str):
    """
    Get deadline extraction results for manual review.

    Returns extraction candidates with context excerpts.
    """
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    # Load extraction results from database or re-extract
    extractor = DeadlineExtractor()
    results = extractor.extract_from_file(tender.document_path)

    return {
        "tender_id": str(tender.id),
        "title": tender.title,
        "deadlines": {
            "clarification": {
                "datetime": results['clarification'].datetime,
                "confidence": results['clarification'].confidence,
                "context": results['clarification'].raw_text,
                "method": results['clarification'].method
            },
            "submission": {
                "datetime": results['submission'].datetime,
                "confidence": results['submission'].confidence,
                "context": results['submission'].raw_text,
                "method": results['submission'].method
            },
            "opening": {
                "datetime": results['opening'].datetime,
                "confidence": results['opening'].confidence,
                "context": results['opening'].raw_text,
                "method": results['opening'].method
            }
        },
        "requires_review": extractor.requires_manual_review(results)
    }

@router.post("/api/v1/tenders/{tender_id}/deadline-review")
def submit_deadline_review(tender_id: str, request: DeadlineReviewRequest):
    """
    Submit manual corrections for deadline extraction.

    Logs correction in audit_log for model retraining.
    """
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    # Store old values for audit
    old_values = {
        "clarification_deadline": tender.clarification_deadline,
        "submission_deadline": tender.submission_deadline,
        "opening_date": tender.opening_date,
    }

    # Update with manual corrections
    tender.clarification_deadline = request.clarification_deadline
    tender.submission_deadline = request.submission_deadline
    tender.opening_date = request.opening_date
    tender.deadline_extraction_method = 'manual'
    tender.requires_manual_review = False

    # Log correction for future model training
    audit_log = AuditLog(
        tender_id=tender_id,
        action='deadline_corrected',
        actor_id=get_current_user().id,
        old_value=old_values,
        new_value=request.dict(),
        timestamp=datetime.now()
    )
    db.add(audit_log)

    db.commit()

    return {"status": "success", "message": "Deadlines updated"}
```

### Frontend Component (React/Vue)

```typescript
// DeadlineReviewModal.tsx
import { useState, useEffect } from 'react';

interface DeadlineCandidate {
  datetime: string;
  confidence: number;
  context: string;
  method: string;
}

interface ReviewData {
  tender_id: string;
  title: string;
  deadlines: {
    clarification: DeadlineCandidate;
    submission: DeadlineCandidate;
    opening: DeadlineCandidate;
  };
  requires_review: boolean;
}

export function DeadlineReviewModal({ tenderId }: { tenderId: string }) {
  const [reviewData, setReviewData] = useState<ReviewData | null>(null);

  useEffect(() => {
    fetch(`/api/v1/tenders/${tenderId}/deadline-review`)
      .then(res => res.json())
      .then(data => setReviewData(data));
  }, [tenderId]);

  if (!reviewData || !reviewData.requires_review) {
    return null; // No review needed
  }

  return (
    <div className="modal">
      <h2>Confirm Deadlines - {reviewData.title}</h2>

      {/* Clarification Deadline */}
      <DeadlineField
        label="Clarification Deadline (澄清截止)"
        candidate={reviewData.deadlines.clarification}
      />

      {/* Submission Deadline */}
      <DeadlineField
        label="Submission Deadline (投标截止) *"
        candidate={reviewData.deadlines.submission}
        required
      />

      {/* Opening Date */}
      <DeadlineField
        label="Bid Opening Date (开标时间)"
        candidate={reviewData.deadlines.opening}
      />

      <button onClick={handleSubmit}>Confirm & Save</button>
    </div>
  );
}

function DeadlineField({
  label,
  candidate,
  required = false
}: {
  label: string;
  candidate: DeadlineCandidate;
  required?: boolean;
}) {
  const [value, setValue] = useState(candidate.datetime);

  return (
    <div className="deadline-field">
      <label>{label}</label>

      {/* Show extracted value with confidence */}
      <div className="extracted-value">
        <input
          type="datetime-local"
          value={value}
          onChange={e => setValue(e.target.value)}
          required={required}
        />
        <ConfidenceBadge confidence={candidate.confidence} method={candidate.method} />
      </div>

      {/* Show context excerpt */}
      {candidate.context && (
        <div className="context-excerpt">
          <strong>Context:</strong>
          <pre>{candidate.context}</pre>
        </div>
      )}
    </div>
  );
}

function ConfidenceBadge({ confidence, method }: { confidence: number; method: string }) {
  const color = confidence >= 0.85 ? 'green' : confidence >= 0.5 ? 'orange' : 'red';

  return (
    <span className={`badge badge-${color}`}>
      {(confidence * 100).toFixed(0)}% ({method})
    </span>
  );
}
```

---

## 4. Testing

### Unit Tests

```python
import pytest
from datetime import datetime
from deadline_extractor import DeadlineExtractor

def test_regex_extraction_clear_format():
    """Test regex extraction with clear Chinese date format."""
    extractor = DeadlineExtractor(use_ml=False)  # Regex only

    text = "投标截止时间：2025年10月9日 14:00"
    results = extractor._regex_extract(text)

    assert results['submission'].datetime == datetime(2025, 10, 9, 14, 0)
    assert results['submission'].confidence >= 0.90
    assert results['submission'].method == 'regex'

def test_multiple_dates_low_confidence():
    """Test that multiple date matches reduce confidence."""
    extractor = DeadlineExtractor(use_ml=False)

    text = """
    本项目澄清会议于2025年10月5日举行。
    投标截止时间为2025年10月9日14:00。
    另，投标保证金需在2025年10月8日前到账。
    """
    results = extractor._regex_extract(text)

    # Multiple dates near '投标' keyword should reduce confidence
    assert results['submission'].confidence < 0.75  # Triggers ML fallback

def test_iso_format_parsing():
    """Test ISO date format (YYYY-MM-DD)."""
    extractor = DeadlineExtractor(use_ml=False)

    text = "提交截止日期：2025-10-09"
    results = extractor._regex_extract(text)

    assert results['submission'].datetime.date() == datetime(2025, 10, 9).date()

def test_ml_fallback_disambiguation():
    """Test ML model disambiguates multiple dates."""
    extractor = DeadlineExtractor(use_ml=True)

    text = """
    澄清会议：2025年10月5日
    投标截止：2025年10月9日
    开标时间：2025年10月10日
    """

    # Force ML extraction
    clarification = extractor._ml_extract(text, 'clarification')
    submission = extractor._ml_extract(text, 'submission')
    opening = extractor._ml_extract(text, 'opening')

    # Check correct dates matched to types
    assert clarification.datetime.date() == datetime(2025, 10, 5).date()
    assert submission.datetime.date() == datetime(2025, 10, 9).date()
    assert opening.datetime.date() == datetime(2025, 10, 10).date()

def test_requires_manual_review():
    """Test manual review detection."""
    extractor = DeadlineExtractor()

    # High confidence - no review needed
    results_high = {
        'clarification': ExtractionResult('clarification', datetime(2025, 10, 5), 0.95, 'regex', ''),
        'submission': ExtractionResult('submission', datetime(2025, 10, 9), 0.98, 'regex', ''),
        'opening': ExtractionResult('opening', datetime(2025, 10, 10), 0.92, 'regex', ''),
    }
    assert not extractor.requires_manual_review(results_high)

    # Low confidence - review needed
    results_low = {
        'clarification': ExtractionResult('clarification', datetime(2025, 10, 5), 0.60, 'ml', ''),
        'submission': ExtractionResult('submission', datetime(2025, 10, 9), 0.98, 'regex', ''),
        'opening': ExtractionResult('opening', None, 0.0, 'regex', ''),
    }
    assert extractor.requires_manual_review(results_low)

    # Missing required submission - review needed
    results_missing = {
        'clarification': ExtractionResult('clarification', datetime(2025, 10, 5), 0.95, 'regex', ''),
        'submission': ExtractionResult('submission', None, 0.0, 'regex', ''),
        'opening': ExtractionResult('opening', datetime(2025, 10, 10), 0.92, 'regex', ''),
    }
    assert extractor.requires_manual_review(results_missing)
```

### Integration Test with Real Documents

```python
def test_extract_from_real_pdf():
    """Test extraction from real tender PDF."""
    extractor = DeadlineExtractor()

    # Use anonymized test document
    results = extractor.extract_from_file("tests/fixtures/tender_ccgp_sample.pdf")

    # Validate structure
    assert 'clarification' in results
    assert 'submission' in results
    assert 'opening' in results

    # Submission deadline must be present (required field)
    assert results['submission'].datetime is not None

    # Check confidence thresholds
    for result in results.values():
        assert 0.0 <= result.confidence <= 1.0
```

---

## 5. Monitoring & Observability

### Metrics to Track

```python
from prometheus_client import Counter, Histogram, Gauge

# Extraction metrics
extraction_total = Counter(
    'deadline_extraction_total',
    'Total deadline extractions',
    ['method', 'deadline_type']
)

extraction_confidence = Histogram(
    'deadline_extraction_confidence',
    'Extraction confidence scores',
    ['method', 'deadline_type']
)

manual_review_rate = Gauge(
    'deadline_manual_review_rate',
    'Percentage of extractions requiring manual review'
)

extraction_duration = Histogram(
    'deadline_extraction_duration_seconds',
    'Extraction processing time',
    ['method']
)

# Log metrics
def log_extraction_metrics(results: dict[str, ExtractionResult], duration: float):
    """Log extraction metrics for monitoring."""
    for dl_type, result in results.items():
        extraction_total.labels(method=result.method, deadline_type=dl_type).inc()
        extraction_confidence.labels(method=result.method, deadline_type=dl_type).observe(result.confidence)

    extraction_duration.labels(method='hybrid').observe(duration)

    # Calculate manual review rate
    requires_review = any(r.confidence < 0.85 for r in results.values())
    manual_review_rate.set(1.0 if requires_review else 0.0)
```

### Alerting Rules (Prometheus)

```yaml
# prometheus/alerts.yml
groups:
  - name: deadline_extraction
    rules:
      # Alert if manual review rate exceeds 20%
      - alert: HighManualReviewRate
        expr: avg_over_time(deadline_manual_review_rate[1h]) > 0.20
        for: 1h
        labels:
          severity: warning
        annotations:
          summary: "High manual review rate for deadline extraction"
          description: "{{ $value | humanizePercentage }} of extractions require manual review (target: <10%)"

      # Alert if extraction errors spike
      - alert: ExtractionFailureRate
        expr: rate(deadline_extraction_total{method="manual"}[5m]) > 0.05
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "High extraction failure rate"
          description: "Extraction errors exceeding 5% - check ML model health"
```

---

## 6. Model Retraining Workflow

### Collect Training Data from Manual Reviews

```python
def export_training_data():
    """Export manual review corrections for model retraining."""
    corrections = db.query(AuditLog).filter(
        AuditLog.action == 'deadline_corrected'
    ).all()

    training_samples = []
    for correction in corrections:
        tender = db.query(Tender).filter(Tender.id == correction.tender_id).first()

        # Load original document text
        text = extract_text(tender.document_path)

        # Create training sample
        sample = {
            "text": text,
            "entities": [
                {
                    "type": "TIME",
                    "label": "clarification",
                    "value": str(correction.new_value['clarification_deadline']),
                },
                {
                    "type": "TIME",
                    "label": "submission",
                    "value": str(correction.new_value['submission_deadline']),
                },
                {
                    "type": "TIME",
                    "label": "opening",
                    "value": str(correction.new_value['opening_date']),
                }
            ]
        }
        training_samples.append(sample)

    # Export to JSONL for fine-tuning
    with open("training_data/deadline_corrections.jsonl", "w") as f:
        for sample in training_samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")

    print(f"Exported {len(training_samples)} training samples")
```

### Fine-Tuning Script (Quarterly)

```bash
# fine_tune_model.sh
#!/bin/bash

# Export training data from production database
python export_training_data.py

# Fine-tune model on HuggingFace
python -m transformers.trainer \
  --model_name_or_path shibing624/bert4ner-base-chinese \
  --train_file training_data/deadline_corrections.jsonl \
  --output_dir models/deadline-extractor-v2 \
  --num_train_epochs 3 \
  --per_device_train_batch_size 16 \
  --save_steps 500 \
  --evaluation_strategy epoch

# Validate model performance
python validate_model.py --model_path models/deadline-extractor-v2

# Deploy if performance improves
if [ $? -eq 0 ]; then
  echo "Model validation passed, deploying..."
  cp -r models/deadline-extractor-v2 /opt/app/models/deadline-extractor
  systemctl restart bid-workflow-api
fi
```

---

## Performance Optimization Tips

### 1. Batch Processing

```python
def extract_batch(filepaths: list[str]) -> dict[str, dict]:
    """Process multiple documents in batch for efficiency."""
    extractor = DeadlineExtractor()

    # Extract text in parallel
    with ThreadPoolExecutor(max_workers=4) as executor:
        texts = list(executor.map(extractor._extract_text, filepaths))

    # Batch NER inference (more efficient than one-by-one)
    all_results = {}
    for filepath, text in zip(filepaths, texts):
        results = extractor._regex_extract(text)

        # Collect low-confidence cases for batch ML inference
        low_conf = [dl for dl, res in results.items() if res.confidence < 0.75]

        if low_conf and extractor.use_ml:
            # Batch ML inference (TODO: optimize with batched NER pipeline)
            for dl_type in low_conf:
                ml_result = extractor._ml_extract(text, dl_type)
                if ml_result.confidence > results[dl_type].confidence:
                    results[dl_type] = ml_result

        all_results[filepath] = results

    return all_results
```

### 2. Caching

```python
from functools import lru_cache

@lru_cache(maxsize=1000)
def parse_date_cached(date_str: str) -> Optional[datetime]:
    """Cache parsed dates to avoid redundant dateparser calls."""
    return parse(date_str, languages=['zh'])
```

### 3. GPU Optimization

```python
# Use GPU batching for ML model
ner_pipeline = pipeline(
    "ner",
    model="shibing624/bert4ner-base-chinese",
    batch_size=8,  # Process 8 documents at once
    device=0  # GPU device
)
```

---

## Troubleshooting

### Common Issues

**Issue 1: ML model too slow**
- **Solution**: Enable GPU, or reduce batch size, or disable ML fallback for non-critical deadlines

**Issue 2: dateparser fails on unusual formats**
- **Solution**: Add custom regex pattern to `PATTERNS` dict, update unit tests

**Issue 3: High manual review rate (>20%)**
- **Solution**: Analyze audit logs for common error patterns, add regex patterns or retrain ML model

**Issue 4: Incorrect year extraction for "10月9日" format**
- **Solution**: Implement year inference from document metadata (publish date, tender opening date)

---

## Appendix: Full Example

```python
# main.py - Complete usage example

from deadline_extractor import DeadlineExtractor
import sys

def main(filepath: str):
    # Initialize extractor
    extractor = DeadlineExtractor(use_ml=True)

    # Extract deadlines
    print(f"Processing: {filepath}")
    results = extractor.extract_from_file(filepath)

    # Display results
    print("\n=== Extraction Results ===")
    for dl_type, result in results.items():
        print(f"\n{dl_type.upper()}:")
        print(f"  Date: {result.datetime}")
        print(f"  Confidence: {result.confidence:.2%}")
        print(f"  Method: {result.method}")
        if result.raw_text:
            print(f"  Context: {result.raw_text[:100]}...")

    # Check if manual review needed
    if extractor.requires_manual_review(results):
        print("\n⚠️  Manual review required (low confidence or missing submission deadline)")
        return 1
    else:
        print("\n✓ Extraction completed successfully")
        return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python main.py <tender_document.pdf>")
        sys.exit(1)

    sys.exit(main(sys.argv[1]))
```

**Run**:
```bash
python main.py tender_notice.pdf
```

---

## 7. Workflow Integration with Orchestration Architecture

### 7.1 Celery Task Integration

The `DeadlineExtractor` is invoked within the Celery async task `extract_deadlines`, which is part of the complete orchestration workflow.

**Task Definition** (see `docs/03-architecture/orchestration-architecture.md`):

```python
# In tasks/extraction.py

from celery import shared_task
from deadline_extractor import DeadlineExtractor
from models import TenderState

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def extract_deadlines(self, tender_id: int):
    """
    Phase 1: Extract deadlines from tender notice using hybrid approach.

    Triggers:
    - APScheduler 30-min cron job: aggregate_opportunities() → extract_deadlines.delay(tender_id)
    - Manual upload: User uploads PDF → extract_deadlines.delay(tender_id)

    Workflow Integration:
    1. Fetch tender PDF/HTML from MinIO/S3
    2. Run DeadlineExtractor (dateparser + regex + ML fallback)
    3. If confidence >= 0.85: Update state = DEADLINES_CONFIRMED
    4. If confidence < 0.85: Update state = AWAITING_MANUAL_REVIEW + trigger notification
    5. Log audit trail with confidence scores

    Downstream Jobs:
    - If auto-confirmed: queue_registration_task.apply_async(eta=submission_deadline - 24h)
    - If manual review: send_review_notification.delay(tender_id, 'deadline_extraction')
    """
    try:
        # Fetch tender from database
        tender = get_tender(tender_id)

        # Initialize extractor
        extractor = DeadlineExtractor(use_ml=True)

        # Extract deadlines from document
        results = extractor.extract_from_file(tender.document_path)

        # Store results in database
        store_extraction_results(tender_id, results)

        # Decision point: Auto-confirm vs Manual Review
        if extractor.requires_manual_review(results):
            # Gap 2 fix: Explicit state transition
            update_tender_state(tender_id, TenderState.AWAITING_MANUAL_REVIEW)

            # Gap 1 fix: Trigger reviewer assignment + notification
            send_review_notification.delay(tender_id, review_type='deadline_extraction')

            log_audit_event(tender_id, 'deadline_extraction_manual_required', {
                'confidence_scores': {
                    'clarification': results['clarification'].confidence,
                    'submission': results['submission'].confidence,
                    'opening': results['opening'].confidence
                },
                'method': results['submission'].method
            })

        else:
            # Auto-confirm: High confidence extraction
            update_tender_state(tender_id, TenderState.DEADLINES_CONFIRMED)

            # Schedule next phase: Registration task 24h before submission deadline
            submission_deadline = results['submission'].datetime
            queue_registration_task.apply_async(
                args=[tender_id],
                eta=submission_deadline - timedelta(hours=24)
            )

            log_audit_event(tender_id, 'deadline_extraction_auto', {
                'confidence_scores': {
                    'clarification': results['clarification'].confidence,
                    'submission': results['submission'].confidence,
                    'opening': results['opening'].confidence
                },
                'method': results['submission'].method,
                'next_phase_scheduled': submission_deadline - timedelta(hours=24)
            })

        # Log metrics for monitoring
        log_extraction_metrics(results, duration=time.time() - start_time)

    except Exception as exc:
        logger.error(f"Deadline extraction failed for tender {tender_id}: {exc}")
        self.retry(exc=exc, countdown=exponential_backoff(self.request.retries))
```

### 7.2 Upstream Triggers

**APScheduler Cron Job**:
```python
# In apscheduler_jobs.py

def aggregate_all_platforms():
    """
    Aggregation cron job (every 30 min) → triggers deadline extraction.

    For each new opportunity discovered:
    1. Create tender record (state=OPPORTUNITY_DISCOVERED)
    2. Trigger extract_deadlines.delay(tender_id)
    """
    platforms = ['ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy']

    for platform in platforms:
        new_tenders = aggregate_platform_opportunities(platform)

        for tender_id in new_tenders:
            # Trigger async extraction
            extract_deadlines.delay(tender_id)
            logger.info(f"[Aggregation] Triggered extraction for tender {tender_id}")
```

**Manual Upload API**:
```python
# In api/routes/tender.py

@router.post('/tender/upload')
async def upload_tender_notice(file: UploadFile):
    """
    Manual upload endpoint → triggers deadline extraction.

    Workflow:
    1. Validate file type (PDF/HTML/DOCX)
    2. Upload to MinIO/S3
    3. Create tender record (state=OPPORTUNITY_DISCOVERED)
    4. Trigger extract_deadlines.delay(tender_id)
    """
    file_path = await upload_to_minio(file, f'tender-notices/{file.filename}')

    tender = Tender(
        title=file.filename,
        source_platform='manual_upload',
        document_path=file_path,
        state=TenderState.OPPORTUNITY_DISCOVERED
    )
    db.session.add(tender)
    db.session.commit()

    # Trigger async extraction
    task = extract_deadlines.delay(tender.id)

    return {
        'tender_id': tender.id,
        'task_id': task.id,
        'status': 'processing'
    }
```

### 7.3 Downstream Jobs

**Auto-Confirmation Path** (≥0.85 confidence):
```python
# Celery task chain: extract_deadlines → queue_registration_task
# No human intervention required

1. extract_deadlines completes with high confidence
2. Tender state: OPPORTUNITY_DISCOVERED → DEADLINES_CONFIRMED
3. queue_registration_task.apply_async(eta=submission_deadline - 24h)
4. At T-24h: RPA registration task starts automatically
```

**Manual Review Path** (<0.85 confidence):
```python
# Celery task chain: extract_deadlines → send_review_notification → (human) → queue_registration_task

1. extract_deadlines completes with low confidence
2. Tender state: OPPORTUNITY_DISCOVERED → AWAITING_MANUAL_REVIEW
3. send_review_notification.delay(tender_id, 'deadline_extraction')
4. DingTalk + Email alert sent to assigned reviewer (within 5min)
5. Reviewer confirms/edits via API: POST /review/{tender_id}/confirm
6. Tender state: AWAITING_MANUAL_REVIEW → DEADLINES_CONFIRMED
7. queue_registration_task.delay(tender_id) triggered by API endpoint
8. Workflow resumes automatically
```

### 7.4 State Machine Integration

The `DeadlineExtractor.requires_manual_review()` function is the key decision point in the screening phase state machine:

```mermaid
stateDiagram-v2
    [*] --> OPPORTUNITY_DISCOVERED: APScheduler aggregates

    OPPORTUNITY_DISCOVERED --> DEADLINES_CONFIRMED: extract_deadlines<br/>confidence ≥0.85
    OPPORTUNITY_DISCOVERED --> AWAITING_MANUAL_REVIEW: extract_deadlines<br/>confidence <0.85

    AWAITING_MANUAL_REVIEW --> DEADLINES_CONFIRMED: Reviewer confirms
    AWAITING_MANUAL_REVIEW --> REJECTED: Reviewer rejects
    AWAITING_MANUAL_REVIEW --> ESCALATED: SLA breach (T+4h)

    DEADLINES_CONFIRMED --> REGISTERED: RPA registration (T-24h)
    REJECTED --> [*]: Workflow terminates
    ESCALATED --> [*]: Manual intervention
```

---

## 8. SLA Compliance & Performance

### 8.1 Screening Phase SLA: 24 Hours

**Target**: Complete screening (opportunity discovery → deadlines confirmed) within 24 hours.

**Performance Breakdown**:

| Step | Duration | Cumulative | SLA Impact |
|------|----------|------------|------------|
| **APScheduler aggregation** | 30-min intervals | 0-30min | Polling latency |
| **Celery task queue** | <5s (p95) | 0-30min | Negligible |
| **extract_deadlines execution** | 10-15s avg (p95 30s) | 0-30min | Negligible |
| **Auto-confirmation** (80% of docs) | Instant | **0-30min** | ✅ <24h |
| **Manual review** (20% of docs) | 0-2h (SLA: 2h) | **0-2.5h** | ✅ <24h |

**Auto-Bypass Rate**: 80% of opportunities (confidence ≥0.85) bypass manual review entirely, completing screening in **<30 minutes** (vs. 24h SLA).

**Manual Review SLA**:
- **T+0min**: DingTalk + Email notification sent (gap 3 fix)
- **T+2h**: Escalation alert if no response (gap 4 fix)
- **T+3h**: Auto-reassign to backup reviewer
- **T+4h**: Critical escalation to admin

**SLA Compliance Rate**: Target ≥95% of opportunities complete screening within 24h.

### 8.2 Performance Benchmarks

**Hardware Assumptions**:
- CPU: 4-core Intel Xeon or equivalent
- RAM: 16GB
- GPU: Optional (NVIDIA T4 or better for ML fallback)
- Storage: SSD (MinIO/S3 with <50ms read latency)

**Extraction Performance** (single document):

| Method | Duration (p50) | Duration (p95) | Success Rate | Notes |
|--------|---------------|---------------|--------------|-------|
| **Regex-only** | 8ms | 15ms | 80% | Fast path, no ML overhead |
| **Regex + ML fallback** | 310ms | 450ms | 95% | GPU-accelerated NER |
| **Manual review** | 45min avg | 2h | 100% | Human-in-loop |

**Batch Processing** (100 documents):

| Configuration | Total Duration | Throughput | Notes |
|---------------|---------------|------------|-------|
| **Sequential (CPU only)** | 90 seconds | 1.1 docs/sec | Baseline |
| **Parallel (4 workers, CPU)** | 30 seconds | 3.3 docs/sec | ThreadPoolExecutor |
| **Batch ML (GPU, batch_size=8)** | 45 seconds | 2.2 docs/sec | GPU batching |

**Optimization Recommendations**:
1. **Enable GPU** for ML fallback (3x speedup on batch inference)
2. **Increase Celery workers** to 8-16 for parallel processing
3. **Cache dateparser** results (50% reduction in redundant parsing)
4. **Pre-warm ML model** on worker startup (avoid cold start penalty)

### 8.3 Manual Review Rate Tracking

**Target**: <10% manual review rate (stretch goal), <20% acceptable.

**Prometheus Query**:
```promql
# Manual review rate over 7 days
sum(increase(deadline_extraction_manual_required_total[7d]))
/
sum(increase(deadline_extraction_total[7d])) * 100
```

**Grafana Alert**:
```yaml
- alert: HighManualReviewRate
  expr: avg_over_time(deadline_manual_review_rate[1h]) > 0.20
  for: 1h
  labels:
    severity: warning
  annotations:
    summary: "Manual review rate exceeds 20% threshold"
    description: "Current rate: {{ $value | humanizePercentage }}. Investigate common failure patterns in audit logs."
```

**Root Cause Analysis**:
- Query `audit_log` for `action='deadline_extraction_manual_required'`
- Group by `metadata->>'method'` to identify regex vs. ML failures
- Analyze `metadata->>'raw_text'` for common ambiguous patterns
- Add new regex patterns or retrain ML model quarterly

---

## 9. Acceptance Checkpoints (Before 2025-10-31)

### 9.1 Functional Checkpoints

- [ ] **Checkpoint 1**: Regex extraction correctly parses ≥5 standard Chinese date formats (full_chinese, date_only, ISO, month_day)
- [ ] **Checkpoint 2**: ML fallback triggers for confidence <0.75 and improves confidence score by ≥0.1
- [ ] **Checkpoint 3**: `requires_manual_review()` correctly identifies low-confidence (<0.85) or missing submission deadline
- [ ] **Checkpoint 4**: Celery task `extract_deadlines` successfully updates tender state (DEADLINES_CONFIRMED or AWAITING_MANUAL_REVIEW)
- [ ] **Checkpoint 5**: Auto-confirmation path (<30min) completes for 80% of test documents (standard formats)
- [ ] **Checkpoint 6**: Manual review path (<2h) triggers DingTalk + Email notification within 5min
- [ ] **Checkpoint 7**: Downstream job `queue_registration_task` is scheduled at T-24h before submission deadline

### 9.2 Integration Checkpoints

- [ ] **Checkpoint 8**: APScheduler 30-min cron successfully triggers `extract_deadlines` for new opportunities
- [ ] **Checkpoint 9**: Manual upload API `/tender/upload` triggers extraction and returns `task_id` for status polling
- [ ] **Checkpoint 10**: Manual review API endpoints (`GET` and `POST /api/v1/tenders/{tender_id}/deadline-review`) correctly store corrections and transition state to DEADLINES_CONFIRMED
- [ ] **Checkpoint 11**: Audit log captures all extraction events (auto-confirmation, manual review, corrections) with confidence scores and methods

### 9.3 Performance Checkpoints

- [ ] **Checkpoint 12**: Extraction duration p95 <30s for single document (CPU-only mode)
- [ ] **Checkpoint 13**: Batch processing throughput ≥3 docs/sec with 4 parallel workers
- [ ] **Checkpoint 14**: ML model loading time <5s on worker startup (pre-warmed cache)
- [ ] **Checkpoint 15**: Screening phase SLA compliance ≥95% (24h from discovery to confirmed)

### 9.4 Observability Checkpoints

- [ ] **Checkpoint 16**: Prometheus metrics instrumented (`deadline_extraction_total`, `deadline_extraction_confidence`, `deadline_manual_review_rate`, `deadline_extraction_duration_seconds`)
- [ ] **Checkpoint 17**: Grafana dashboard displays extraction metrics (manual review rate, confidence distribution, method breakdown)
- [ ] **Checkpoint 18**: Alert rule `HighManualReviewRate` triggers when manual review rate exceeds 20% for 1 hour
- [ ] **Checkpoint 19**: Audit log query returns complete extraction workflow trace for any tender_id

### 9.5 Test Coverage Checkpoints

- [ ] **Checkpoint 20**: Unit tests achieve ≥90% code coverage for `DeadlineExtractor` class
- [ ] **Checkpoint 21**: Integration tests validate extraction from real PDF/DOCX samples (≥10 anonymized documents)
- [ ] **Checkpoint 22**: Edge case tests cover: missing submission deadline, multiple dates near keyword, year inference for "月日" format
- [ ] **Checkpoint 23**: Manual review UI tests (E2E) validate: confidence badge display, context excerpt rendering, confirm/edit/reject actions

### 9.6 Acceptance Criteria Summary

**Before MVP launch (2025-10-31), the following must be true**:

1. ✅ **Functional**: All 7 functional checkpoints pass
2. ✅ **Integration**: All 4 integration checkpoints pass
3. ✅ **Performance**: Screening SLA compliance ≥95% (Checkpoint 15)
4. ✅ **Observability**: All 4 observability checkpoints pass
5. ✅ **Testing**: Unit test coverage ≥90%, integration tests ≥10 documents

**Validation Method**:
- Run test suite: `pytest tests/deadline_extraction/ --cov=deadline_extractor --cov-report=html`
- Load test: Process 100 real documents from staging environment, measure SLA compliance
- Integration test: Trigger full workflow from APScheduler cron → extraction → manual review (if needed) → registration queue
- Monitor Grafana dashboard for 48h: Verify manual review rate <20%, p95 extraction duration <30s

---

**Last Updated**: 2025-10-16 (Added workflow integration, SLA compliance, and acceptance checkpoints)
**See Also**:
- `deadline-extraction-decision.md` (architecture decision record)
- `docs/03-architecture/orchestration-architecture.md` (complete Celery/APScheduler workflow)
- `docs/02-process/swimlane-workflow-diagram.md` (visual process flow with async job triggers)
