-- Current experiment and immutable revision evidence.
CREATE TABLE experiment_layers (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    slot TEXT NOT NULL CHECK (length(slot) BETWEEN 1 AND 500),
    base TEXT NOT NULL REFERENCES direction_clips(code) CHECK (length(base) BETWEEN 1 AND 500),
    treatment TEXT NOT NULL REFERENCES direction_clips(code) CHECK (length(treatment) BETWEEN 1 AND 500),
    start INTEGER NOT NULL CHECK (start BETWEEN 0 AND 1000000),
    stop INTEGER NOT NULL CHECK (stop BETWEEN 1 AND 1000000),
    priority INTEGER NOT NULL CHECK (priority BETWEEN 0 AND 100),
    fraction INTEGER NOT NULL CHECK (fraction BETWEEN 0 AND 10000),
    salt TEXT NOT NULL CHECK (length(salt) BETWEEN 1 AND 500)
);
CREATE INDEX experiment_layers_lookup
    ON experiment_layers (slot, withdrawn, code);
CREATE TABLE experiment_layers_revisions (
    code TEXT NOT NULL
        REFERENCES experiment_layers(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER experiment_layers_revision_increments
BEFORE UPDATE ON experiment_layers
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER experiment_layers_no_restore_on_update
BEFORE UPDATE ON experiment_layers
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
