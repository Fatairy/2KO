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
    captured_at  TEXT NOT NULL
);

-- Planner decisions. One row per (case, target) for the lifetime of the case.
CREATE TABLE IF NOT EXISTS decisions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id             TEXT NOT NULL REFERENCES cases(id),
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
