-- Current assignment and immutable revision evidence.
CREATE TABLE assignments (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    slot TEXT NOT NULL CHECK (length(slot) BETWEEN 1 AND 500),
    owner TEXT NOT NULL REFERENCES households(code) CHECK (length(owner) BETWEEN 1 AND 500),
    experiment TEXT NOT NULL REFERENCES experiment_layers(code) CHECK (length(experiment) BETWEEN 1 AND 500),
    assigned TEXT NOT NULL CHECK (assigned IN ('base', 'treatment')),
    clip TEXT NOT NULL REFERENCES direction_clips(code) CHECK (length(clip) BETWEEN 1 AND 500),
    experiment_seen INTEGER NOT NULL CHECK (experiment_seen BETWEEN 1 AND 1000000),
    consent_seen INTEGER NOT NULL CHECK (consent_seen BETWEEN 1 AND 1000000)
);
CREATE INDEX assignments_lookup
    ON assignments (slot, withdrawn, code);
CREATE TABLE assignments_revisions (
    code TEXT NOT NULL
        REFERENCES assignments(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER assignments_revision_increments
BEFORE UPDATE ON assignments
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER assignments_no_restore_on_update
BEFORE UPDATE ON assignments
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
