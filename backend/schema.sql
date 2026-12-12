-- 2KO persistence. Every write runs inside BEGIN IMMEDIATE (see db.write_txn).
-- Keys mirror HACKATHON_PLAN.md §3 "Minimal persisted records" and "Keys and constraints".

CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- One row per distinct imported source content. The active snapshot is named in app_meta.
CREATE TABLE IF NOT EXISTS snapshots (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    digest         TEXT NOT NULL UNIQUE,
    source         TEXT NOT NULL CHECK (source IN ('local', 'portal', 'replay')),
    imported_at    TEXT NOT NULL,
    as_of          TEXT NOT NULL,
    stock_cut      TEXT NOT NULL,
    inputs_json    TEXT NOT NULL,
    manifest_json  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refresh_attempts (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    source             TEXT NOT NULL,
    result             TEXT NOT NULL CHECK (result IN ('updated', 'unchanged', 'failed')),
    attempted_at       TEXT NOT NULL,
    snapshot_id        INTEGER,
    changed_case_ids   TEXT NOT NULL,
    error_code         TEXT
);

CREATE TABLE IF NOT EXISTS cases (
    id              TEXT PRIMARY KEY,               -- site:material:week
    material_id     TEXT NOT NULL,
    plant           TEXT NOT NULL,
    revision        INTEGER NOT NULL,
    projection_rev  INTEGER NOT NULL,
    detail_json     TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

-- Immutable projection history: working and comparison forecasts per projection revision.
CREATE TABLE IF NOT EXISTS projections (
    case_id       TEXT NOT NULL REFERENCES cases(id),
    revision      INTEGER NOT NULL,
    working_json  TEXT,
    comparison_json TEXT,
    created_at    TEXT NOT NULL,
    PRIMARY KEY (case_id, revision)
);

CREATE TABLE IF NOT EXISTS evidence (
    id           TEXT PRIMARY KEY,                -- derived from locator + content
    case_id      TEXT,
    source_type  TEXT NOT NULL,
    locator      TEXT NOT NULL,
    excerpt      TEXT NOT NULL,
    observed_at  TEXT,
    origin       TEXT NOT NULL,
    captured_at  TEXT NOT NULL,
    document_id  TEXT,                        -- documents.id; NULL for Omar's string-only rows
    locator_json TEXT                         -- contracts/core locator object; locator keeps the string form
);

-- Planner decisions. One row per (case, target) for the lifetime of the case.
-- Claim conflicts (backend/conflicts.py) are not tied to a case: their rows have case_id NULL,
-- so UNIQUE does not apply and every decision on a conflict is kept as history.
CREATE TABLE IF NOT EXISTS decisions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id             TEXT REFERENCES cases(id),
    target_type         TEXT NOT NULL CHECK (target_type IN ('proposal', 'conflict')),
    target_id           TEXT NOT NULL,
    decision            TEXT NOT NULL CHECK (decision IN ('accept', 'reject', 'select_status')),
    allocation_id       TEXT,
    installments_json   TEXT,
    selected_claim_id   TEXT,
    preview_id          TEXT,
    actor               TEXT NOT NULL,
    reason              TEXT NOT NULL,
    created_at          TEXT NOT NULL,
    UNIQUE (case_id, target_type, target_id)
);

CREATE TABLE IF NOT EXISTS previews (
    id              TEXT PRIMARY KEY,
    case_id         TEXT NOT NULL REFERENCES cases(id),
    case_revision   INTEGER NOT NULL,
    proposal_id     TEXT NOT NULL,
    allocations_json TEXT NOT NULL,
    manual_json     TEXT,
    forecast_json   TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id                        TEXT PRIMARY KEY,
    case_id                   TEXT NOT NULL REFERENCES cases(id),
    type                      TEXT NOT NULL,
    actor                     TEXT NOT NULL,
    at                        TEXT NOT NULL,
    reason                    TEXT,
    target_id                 TEXT,
    before_projection_revision INTEGER,
    after_projection_revision  INTEGER,
    evidence_ids_json         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS drafts (
    id              TEXT PRIMARY KEY,
    case_id         TEXT NOT NULL REFERENCES cases(id),
    allocation_id   TEXT NOT NULL,
    po_line_id      TEXT NOT NULL,
    recipient       TEXT NOT NULL,
    subject         TEXT NOT NULL,
    body            TEXT NOT NULL,
    chase_reference TEXT NOT NULL UNIQUE,
    revision        INTEGER NOT NULL,
    state           TEXT NOT NULL CHECK (state IN ('draft', 'frozen', 'rejected')),
    origin          TEXT NOT NULL,
    fingerprint     TEXT NOT NULL,
    evidence_ids_json TEXT NOT NULL,
    reject_reason   TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

-- At most one recorded send per approved draft (UNIQUE draft_id).
CREATE TABLE IF NOT EXISTS sends (
    id                  TEXT PRIMARY KEY,
    case_id             TEXT NOT NULL REFERENCES cases(id),
    allocation_id       TEXT NOT NULL,
    po_line_id          TEXT NOT NULL,
    draft_id            TEXT NOT NULL UNIQUE REFERENCES drafts(id),
    draft_revision      INTEGER NOT NULL,
    sender_mailbox      TEXT,
    google_account_id   TEXT,
    recipient           TEXT NOT NULL,
    subject             TEXT NOT NULL,
    body                TEXT NOT NULL,
    chase_reference     TEXT NOT NULL,
    approved_at         TEXT NOT NULL,
    sent_at             TEXT,
    actor               TEXT NOT NULL,
    status              TEXT NOT NULL CHECK (status IN ('sending', 'sent', 'failed', 'delivery_unknown', 'simulated')),
    provider_message_id TEXT,
    thread_id           TEXT,
    failure_reason      TEXT
);

-- Human-initiated supplier correspondence is independent of case drafts and forecasting.
CREATE TABLE IF NOT EXISTS contact_sends (
    request_id          TEXT PRIMARY KEY,
    supplier_id         TEXT NOT NULL,
    sender_mailbox      TEXT NOT NULL,
    recipient           TEXT NOT NULL,
    subject             TEXT NOT NULL,
    body                TEXT NOT NULL,
    reply_to            TEXT,
    actor               TEXT NOT NULL,
    approved_at         TEXT NOT NULL,
    sent_at             TEXT,
    status              TEXT NOT NULL CHECK (status IN ('sending', 'sent', 'failed', 'delivery_unknown')),
    provider_message_id TEXT,
    thread_id           TEXT,
    failure_reason      TEXT
);

CREATE INDEX IF NOT EXISTS contact_sends_history ON contact_sends(supplier_id, sender_mailbox, status, sent_at);

CREATE TABLE IF NOT EXISTS proposals (
    id                  TEXT PRIMARY KEY,
    case_id             TEXT NOT NULL REFERENCES cases(id),
    send_id             TEXT REFERENCES sends(id),
    fingerprint         TEXT NOT NULL,
    allocation_id       TEXT,
    po_line_id          TEXT,
    shipment_id         TEXT,
    milestone           TEXT,
    commitment          TEXT,
    source              TEXT NOT NULL CHECK (source IN ('gmail_metadata', 'user_attested', 'replay_fixture')),
    sender              TEXT,
    received_at         TEXT NOT NULL,
    state               TEXT NOT NULL CHECK (state IN ('ready', 'needs_review', 'accepted', 'rejected')),
    allocations_json    TEXT,
    quote               TEXT,
    body                TEXT,
    evidence_ids_json   TEXT NOT NULL,
    preview_id          TEXT,
    manual_json         TEXT,
    reason              TEXT,
    base_revision       INTEGER NOT NULL,
    UNIQUE (case_id, fingerprint)
);

CREATE TABLE IF NOT EXISTS spend_ledger (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    at              TEXT NOT NULL,
    purpose         TEXT NOT NULL,
    model           TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('reserved', 'settled', 'released')),
    reserved_usd    REAL NOT NULL,
    actual_usd      REAL,
    input_tokens    INTEGER,
    output_tokens   INTEGER
);

-- Checkpoint A: documents, claims and their evidence (contracts/core shapes).
-- One row per distinct file content. id = 'doc:' + first 12 hex of sha256.
-- path is relative to ACME_DATA_DIR, or 'gmail:<id>' / 'paste:<evidence id>' for messages.
CREATE TABLE IF NOT EXISTS documents (
    id         TEXT PRIMARY KEY,
    path       TEXT NOT NULL,
    kind       TEXT NOT NULL CHECK (kind IN ('pdf', 'image', 'csv', 'xlsx', 'email')),
    sha256     TEXT NOT NULL,             -- 64 hex, no prefix
    pages      INTEGER,                   -- pdf pages; 1 for image, csv and email; sheet count for xlsx
    size       INTEGER,
    loaded_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_path ON documents(path);

-- One fact a source states (contracts/core Claim). Evidence links live in claim_evidence.
CREATE TABLE IF NOT EXISTS claims (
    id                 TEXT PRIMARY KEY,   -- clm:<subject type>:<subject id>:<field>:<source tag>
    subject_type       TEXT NOT NULL,
    subject_id         TEXT NOT NULL,
    field              TEXT NOT NULL,
    value_json         TEXT NOT NULL,
    value_type         TEXT NOT NULL,
    unit               TEXT,
    milestone          TEXT,
    quote              TEXT,
    extracted_by_json  TEXT NOT NULL,
    verification       TEXT NOT NULL CHECK (verification IN ('verified', 'unverified', 'superseded', 'disputed')),
    meaning            TEXT,
    document_id        TEXT,
    loaded_at          TEXT NOT NULL,
    source_column      TEXT                -- table claims: the header of the cell the value came from
);
CREATE INDEX IF NOT EXISTS claims_subject ON claims(subject_type, subject_id);

CREATE TABLE IF NOT EXISTS claim_evidence (
    claim_id     TEXT NOT NULL REFERENCES claims(id),
    evidence_id  TEXT NOT NULL,
    position     INTEGER NOT NULL,
    PRIMARY KEY (claim_id, evidence_id)
);
CREATE INDEX IF NOT EXISTS claim_evidence_evidence ON claim_evidence(evidence_id);

-- Every Gmail (or pasted / replayed) message the reply path read, copied when it was read.
CREATE TABLE IF NOT EXISTS messages (
    id           TEXT PRIMARY KEY,         -- Gmail message id, or 'paste:<evidence id>' / 'replay:<evidence id>'
    thread_id    TEXT,
    source       TEXT NOT NULL CHECK (source IN ('gmail', 'paste', 'replay')),
    from_addr    TEXT NOT NULL,
    to_addr      TEXT,
    date         TEXT,
    subject      TEXT,
    body         TEXT NOT NULL,
    document_id  TEXT,
    captured_at  TEXT NOT NULL
);

-- Conflicts over claims (checkpoint C, backend/conflicts.py): claims with the same subject and field
-- whose normalised values differ. id = cnf:<subject type>:<subject id>:<field>. Rebuilt after every
-- claims load; a conflict that is no longer detected keeps its row with active = 0.
CREATE TABLE IF NOT EXISTS claim_conflicts (
    id                 TEXT PRIMARY KEY,
    kind               TEXT NOT NULL,        -- contracts/core Conflict.kind: date | status | quantity | ...
    rule               TEXT NOT NULL,        -- oc_vs_sap | tracker_vs_erp | scan_vs_gr
    subject_type       TEXT NOT NULL,
    subject_id         TEXT NOT NULL,
    field              TEXT NOT NULL,
    claim_ids_json     TEXT NOT NULL,        -- the disagreeing claims, the order side first
    context_ids_json   TEXT NOT NULL,        -- claims shown beside them but not in conflict (e.g. a crossed-out value)
    evidence_ids_json  TEXT NOT NULL,
    reason             TEXT NOT NULL,        -- why it is a conflict
    delta              TEXT,                 -- the stamped difference: +7 d, x10, -400 pcs, ≠
    facts_json         TEXT NOT NULL,        -- material, supplier, po line, line status ... for the card
    fingerprint        TEXT NOT NULL,        -- hash of the claim ids and normalised values
    status             TEXT NOT NULL CHECK (status IN ('open', 'decided', 'reopened')),
    selected_claim_id  TEXT,
    active             INTEGER NOT NULL DEFAULT 1,
    first_seen_at      TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS claim_conflicts_status ON claim_conflicts(active, status);
