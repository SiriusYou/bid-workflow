# Deadline Extraction Implementation Decision

## Executive Summary

**Decision**: **Hybrid approach (Rule-based regex + ML fallback)**
**Primary Method**: dateparser library with custom Chinese regex patterns
**Fallback Method**: HuggingFace Chinese NER model (shibing624/bert4ner-base-chinese) for ambiguous cases
**Confidence Scoring**: Pattern-based heuristics trigger manual review UI

---

## Context

The bid workflow system must extract critical deadlines from uploaded tender documents (PDF/DOCX):

1. **Clarification deadline** (澄清截止)
2. **Submission deadline** (投标截止/提交截止)
3. **Bid opening date** (开标时间)

### Requirements (from FR-010)
- Extract dates from Chinese tender documents
- Handle ambiguous formats (multiple date mentions)
- Support manual confirmation UI for uncertain extractions
- Process within 24h SLA (screening workflow)
- Support multiple Chinese date formats:
  - `2025年10月9日 14:00`
  - `2025-10-09`
  - `截止时间：2025年10月9日下午14:00`
  - Partial dates like `十月九日`

---

## Decision: Hybrid Approach

### Architecture

```
┌─────────────────────────────────────────────────────────────┐
│ Document Upload (PDF/DOCX)                                  │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│ Text Extraction (PyPDF2/python-docx)                        │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│ STAGE 1: Rule-Based Extraction (dateparser + custom regex)  │
│ ┌─────────────────────────────────────────────────────────┐ │
│ │ - Pattern matching for 年月日 formats                     │ │
│ │ - Keyword proximity detection (澄清/投标/开标)              │ │
│ │ - dateparser with Chinese locale                         │ │
│ └─────────────────────────────────────────────────────────┘ │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ├─── High Confidence (single match, clear context)
                 │    └──> Store extracted dates
                 │
                 └─── Low Confidence (multiple matches/ambiguous)
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│ STAGE 2: ML Fallback (HuggingFace Chinese NER)             │
│ ┌─────────────────────────────────────────────────────────┐ │
│ │ - shibing624/bert4ner-base-chinese (TIME entity)        │ │
│ │ - Context window analysis                                │ │
│ │ - Entity relationship scoring                            │ │
│ └─────────────────────────────────────────────────────────┘ │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ├─── Confidence Score ≥ 0.85
                 │    └──> Store extracted dates
                 │
                 └─── Confidence Score < 0.85
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│ Manual Review UI (per FR-010)                               │
│ - Show document excerpt with highlighted dates              │
│ - Present top 3 candidate dates with context                │
│ - Allow manual selection/correction                         │
└─────────────────────────────────────────────────────────────┘
```

---

## Rationale

### Why Hybrid Over Pure Approaches?

#### ❌ Pure Regex Approach
**Pros**:
- Fast execution (~10ms per document)
- Deterministic, easy to debug
- No model dependencies

**Cons**:
- Brittle to format variations
- Cannot handle ambiguous cases (e.g., "本项目于10月9日澄清，10月15日截止投标")
- High false positive rate for documents with multiple dates
- Requires constant pattern updates

**Verdict**: Too rigid for real-world tender documents with diverse formats.

---

#### ❌ Pure ML/NER Approach
**Pros**:
- Handles format variations well
- Can disambiguate using context
- Generalizes to unseen patterns

**Cons**:
- Slower inference (~200-500ms per document with transformer models)
- Requires GPU for acceptable performance at scale
- Model maintenance overhead (retraining, versioning)
- Overkill for straightforward date patterns

**Verdict**: Unnecessary complexity and cost for 80% of cases with clear formats.

---

#### ✅ Hybrid Approach (Chosen)
**Pros**:
- **Fast path for common cases**: 80%+ documents processed with regex (~10ms)
- **Accurate fallback**: ML handles edge cases and ambiguity
- **Cost-efficient**: ML inference only for ~20% uncertain cases
- **Maintainable**: Update regex patterns for new formats, retrain model for context understanding
- **Meets SLA**: 24h screening workflow satisfied (<1s processing time)

**Cons**:
- Slightly more complex architecture
- Two codepaths to maintain

**Verdict**: Best balance of accuracy, speed, and maintainability.

---

## Implementation Details

### Stage 1: Rule-Based Extraction (Primary)

#### Libraries
1. **dateparser** (v1.2.2+): Multilingual date parser with Chinese support
2. **regex** (custom patterns): Chinese-specific date formats

#### Regex Patterns

```python
import re
from dateparser import parse

# Chinese date patterns (年月日 format)
CHINESE_DATE_PATTERNS = [
    # 2025年10月9日 14:00 / 2025年10月9日下午2点
    r'(\d{4})年(\d{1,2})月(\d{1,2})日[\s\u4e00-\u9fff]*(\d{1,2})[:\：]?(\d{2})?',

    # 2025-10-09 / 2025.10.09
    r'(\d{4})[-\.\/](\d{1,2})[-\.\/](\d{1,2})',

    # 10月9日 (year inferred from document context)
    r'(\d{1,2})月(\d{1,2})日',
]

# Keyword patterns for deadline types
DEADLINE_KEYWORDS = {
    'clarification': r'澄清|答疑|质疑',
    'submission': r'投标截止|提交截止|递交截止',
    'opening': r'开标|开启|唱标',
}
```

#### Keyword Proximity Detection

```python
def extract_deadline_with_context(text: str, deadline_type: str) -> tuple[datetime, float]:
    """
    Extract deadline with confidence score based on keyword proximity.

    Returns:
        (extracted_date, confidence_score)
    """
    keyword_pattern = DEADLINE_KEYWORDS[deadline_type]

    # Find keyword positions
    keyword_matches = list(re.finditer(keyword_pattern, text))
    if not keyword_matches:
        return None, 0.0

    # Extract dates near keywords (within 50 characters)
    candidates = []
    for kw_match in keyword_matches:
        window_start = max(0, kw_match.start() - 50)
        window_end = min(len(text), kw_match.end() + 50)
        window_text = text[window_start:window_end]

        # Try dateparser first
        date = parse(window_text, languages=['zh'])
        if date:
            candidates.append((date, 1.0))  # High confidence
        else:
            # Fallback to regex patterns
            for pattern in CHINESE_DATE_PATTERNS:
                match = re.search(pattern, window_text)
                if match:
                    date = parse_chinese_date(match)
                    candidates.append((date, 0.8))  # Medium confidence

    # Confidence scoring
    if len(candidates) == 1:
        return candidates[0]  # Single match = high confidence
    elif len(candidates) > 1:
        # Multiple matches = low confidence (trigger ML fallback)
        return candidates[0][0], 0.5
    else:
        return None, 0.0
```

---

### Stage 2: ML Fallback (For Ambiguous Cases)

#### Model Selection

**Chosen Model**: `shibing624/bert4ner-base-chinese`
- **Entity Types**: PER, LOC, ORG, **TIME**
- **Architecture**: BERT-base (12 layers, 110M parameters)
- **Performance**: ~300ms inference on CPU, ~50ms on GPU
- **Dataset**: Fine-tuned on Chinese NER corpus with temporal entity annotations

**Alternative Considered**: `ckiplab/bert-base-chinese-ner`
- Supports DATE, TIME, CARDINAL entities
- Traditional Chinese focus (less relevant for mainland tender documents)

#### Implementation

```python
from transformers import AutoTokenizer, AutoModelForTokenClassification, pipeline

# Load model (once at startup)
tokenizer = AutoTokenizer.from_pretrained("shibing624/bert4ner-base-chinese")
model = AutoModelForTokenClassification.from_pretrained("shibing624/bert4ner-base-chinese")
ner_pipeline = pipeline("ner", model=model, tokenizer=tokenizer, aggregation_strategy="simple")

def ml_extract_deadlines(text: str) -> dict:
    """
    Extract deadlines using NER model when regex fails.

    Returns:
        {
            'clarification': (datetime, confidence),
            'submission': (datetime, confidence),
            'opening': (datetime, confidence),
        }
    """
    # Run NER on full document
    entities = ner_pipeline(text)

    # Filter TIME entities
    time_entities = [e for e in entities if e['entity_group'] == 'TIME']

    # Match time entities to deadline types using keyword context
    deadlines = {}
    for entity in time_entities:
        # Get context window around entity
        start_idx = entity['start']
        end_idx = entity['end']
        context = text[max(0, start_idx-100):min(len(text), end_idx+100)]

        # Check which deadline type keywords appear in context
        for dl_type, keyword_pattern in DEADLINE_KEYWORDS.items():
            if re.search(keyword_pattern, context):
                date_text = entity['word']
                parsed_date = parse(date_text, languages=['zh'])
                if parsed_date:
                    deadlines[dl_type] = (parsed_date, entity['score'])

    return deadlines
```

---

### Confidence Scoring Rules

Trigger manual review (FR-010 UI) when:

| Condition | Confidence Score | Action |
|-----------|------------------|--------|
| Single regex match + keyword proximity | 0.95 | Auto-accept |
| Single regex match + no keyword | 0.75 | Auto-accept (log for review) |
| Multiple regex matches (same type) | 0.50 | Trigger ML fallback |
| ML NER score ≥ 0.85 | 0.85 | Auto-accept |
| ML NER score < 0.85 | 0.40 | **Manual review required** |
| No matches found | 0.00 | **Manual entry required** |

---

## Performance Benchmarks

### Expected Performance (Estimated)

| Scenario | Stage 1 (Regex) | Stage 2 (ML) | Total |
|----------|-----------------|--------------|-------|
| Clear format (80% of docs) | 10ms | - | 10ms |
| Ambiguous (15% of docs) | 10ms | 300ms (CPU) | 310ms |
| Manual review (5% of docs) | 10ms | 300ms | 310ms + human time |

**SLA Compliance**: 24h screening workflow easily satisfied (<1s automated processing)

### Scalability

- **Without GPU**: 200 documents/minute (ML fallback cases)
- **With GPU**: 1000+ documents/minute (ML fallback cases)
- **Typical throughput**: 800+ documents/minute (80% regex fast path)

---

## Maintenance Overhead

### Regex Patterns (Stage 1)
**Update Frequency**: Quarterly (as new format variations discovered)
**Effort**: 1-2 hours per update (add pattern, write test case)
**Trigger**: User reports or audit log analysis

### ML Model (Stage 2)
**Retraining Frequency**: Annually or when accuracy drops below 85%
**Effort**: 2-3 days (data labeling, fine-tuning, validation)
**Dataset**: Accumulate manual review corrections as training data

---

## Integration with System Architecture

### Data Flow (from `/docs/03-architecture/data-model/schema.sql`)

```sql
-- Store extracted deadlines in tender table
CREATE TABLE tender (
    id UUID PRIMARY KEY,
    title TEXT NOT NULL,

    -- Extracted deadlines
    clarification_deadline TIMESTAMP,
    submission_deadline TIMESTAMP NOT NULL,  -- Required
    opening_date TIMESTAMP,

    -- Confidence tracking
    deadline_extraction_confidence JSONB,  -- {clarification: 0.95, submission: 1.0, opening: 0.82}
    deadline_extraction_method VARCHAR(20),  -- 'regex' | 'ml' | 'manual'

    -- Manual review flag
    requires_manual_review BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW()
);

-- Audit log for deadline corrections
CREATE TABLE audit_log (
    id UUID PRIMARY KEY,
    tender_id UUID REFERENCES tender(id),
    action VARCHAR(50),  -- 'deadline_corrected'
    actor_id UUID,
    old_value JSONB,
    new_value JSONB,
    timestamp TIMESTAMP DEFAULT NOW()
);
```

### Workflow Integration (from `/docs/02-process/sla_raci.md`)

```
Document Upload → Deadline Extraction (this component)
                        ↓
                 [High Confidence]
                        ↓
           Calendar Milestone Creation (per /docs/02-process/calendar_milestones.md)
                        ↓
              Screening Task Assignment (24h SLA)


                 [Low Confidence]
                        ↓
            Manual Review Queue (FR-010 UI)
                        ↓
           Bid Manager Confirmation (tracked in audit_log)
                        ↓
           Calendar Milestone Creation
```

---

## Testing Strategy (per `/docs/06-delivery/testing/strategy.md`)

### Unit Tests
```python
def test_regex_extraction_clear_format():
    text = "投标截止时间：2025年10月9日 14:00"
    date, confidence = extract_deadline_with_context(text, 'submission')
    assert date == datetime(2025, 10, 9, 14, 0)
    assert confidence >= 0.95

def test_multiple_dates_triggers_ml():
    text = "本项目于10月9日澄清，10月15日截止投标，10月16日开标"
    date, confidence = extract_deadline_with_context(text, 'submission')
    assert confidence < 0.85  # Should trigger ML fallback
```

### Integration Tests
```python
def test_ml_fallback_disambiguation():
    text = "澄清会议将于2025年10月9日举行。投标文件请于2025年10月15日前提交。"
    deadlines = ml_extract_deadlines(text)
    assert deadlines['clarification'][0] == datetime(2025, 10, 9)
    assert deadlines['submission'][0] == datetime(2025, 10, 15)
    assert deadlines['submission'][1] >= 0.85  # Confidence score
```

### E2E Tests
- Upload real tender documents (anonymized samples from 3 platforms)
- Verify extraction accuracy ≥95% per KPI (from `/docs/01-product/vision.md`)
- Test manual review UI workflow

---

## Alternatives Considered

### Alternative 1: Pure Rule-Based (dateparser only)
**Rejected**: Cannot handle ambiguous cases (e.g., multiple dates for different deadline types in same paragraph). Would require extensive keyword engineering that becomes brittle.

### Alternative 2: Pure ML (HuggingFace NER for all documents)
**Rejected**: Unnecessary cost and latency for 80% of documents with clear formats. GPU infrastructure required for acceptable performance. Overkill for deterministic patterns.

### Alternative 3: LLM-based extraction (GPT-4/Claude with prompts)
**Rejected**:
- Cost: ~$0.01-0.05 per document (vs. $0.0001 for NER model)
- Latency: 2-5 seconds per document (vs. 300ms for local NER)
- Compliance concerns: Sending tender documents to external APIs (privacy risk per `/docs/04-security-compliance/privacy.md`)
- Dependency risk: Rate limits, API availability

**When to reconsider**: If extraction accuracy falls below 90% and requires complex reasoning (e.g., "投标截止时间为公告发布后15个工作日" requires date arithmetic).

---

## Implementation Notes

### Libraries & Dependencies

```toml
# pyproject.toml
[tool.poetry.dependencies]
python = "^3.11"
dateparser = "^1.2.2"  # Multilingual date parsing
transformers = "^4.36.0"  # HuggingFace NER models
torch = "^2.1.0"  # PyTorch backend
PyPDF2 = "^3.0.0"  # PDF text extraction
python-docx = "^1.1.0"  # DOCX text extraction
regex = "^2023.10.3"  # Unicode-aware regex
```

### Deployment Considerations

1. **Model Caching**: Pre-load `shibing624/bert4ner-base-chinese` at service startup (avoid cold start latency)
2. **GPU Optional**: CPU inference acceptable for <100 docs/hour workload; GPU recommended for >500 docs/hour
3. **Fallback Strategy**: If ML model unavailable, degrade gracefully to regex-only + manual review
4. **Monitoring**: Track extraction confidence distribution, manual review rate (target <10%)

---

## Success Metrics (First 3 Months)

From `/docs/01-product/vision.md` KPIs:

- **Clause Coverage**: ≥95% deadline extraction accuracy (validated against manual review corrections)
- **Fatal Defect Rate**: <1% incorrect deadline extractions that bypass manual review
- **Automation Success Rate**: ≥80% documents auto-extracted without manual review
- **SLA Compliance**: 100% of extractions complete within 24h screening SLA

**Measurement**:
- Weekly audit log analysis for correction patterns
- Monthly model performance reports (precision/recall on manual review dataset)
- Quarterly regex pattern updates based on new format discoveries

---

## Recommendation

**Proceed with hybrid approach** using:
1. **dateparser + custom regex** as primary extraction method (fast path)
2. **shibing624/bert4ner-base-chinese** as ML fallback for ambiguous cases
3. **Confidence-based routing** to manual review UI (FR-010)

This approach balances accuracy (≥95%), speed (<1s processing), and maintainability for the MVP scope.

---

**Document Version**: 1.0
**Last Updated**: 2025-10-09
**Owner**: Architecture Team
**Reviewers**: Bid Manager (stakeholder), Dev Team, QA Team
