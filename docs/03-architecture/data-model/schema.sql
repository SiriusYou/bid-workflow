-- 初版表结构（MVP）
CREATE TABLE tender (
  id SERIAL PRIMARY KEY,
  source TEXT,
  title TEXT NOT NULL,
  budget_estimate NUMERIC,
  deadline TIMESTAMP,
  status TEXT
);
CREATE TABLE requirement (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  type TEXT,
  score_point TEXT
);
CREATE TABLE decision (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  verdict TEXT,
  score NUMERIC,
  risks TEXT
);
CREATE TABLE budget (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  version TEXT,
  total NUMERIC,
  margin NUMERIC
);
CREATE TABLE document (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  type TEXT,
  path TEXT,
  version TEXT
);
CREATE TABLE submission (
  id SERIAL PRIMARY KEY,
  tender_id INT REFERENCES tender(id),
  channel TEXT,
  receipt_no TEXT,
  status TEXT
);
CREATE TABLE audit_log (
  id SERIAL PRIMARY KEY,
  actor TEXT,
  action TEXT,
  target TEXT,
  at TIMESTAMP DEFAULT now()
);

