-- Current playback-counter and immutable revision evidence.
CREATE TABLE playlist_health (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    experiment TEXT NOT NULL REFERENCES experiment_layers(code) CHECK (length(experiment) BETWEEN 1 AND 500),
    window_end INTEGER NOT NULL CHECK (window_end BETWEEN 1 AND 1000000),
    attempts INTEGER NOT NULL CHECK (attempts BETWEEN 1 AND 1000000),
    errors INTEGER NOT NULL CHECK (errors BETWEEN 0 AND 1000000),
    reporter TEXT NOT NULL CHECK (length(reporter) BETWEEN 1 AND 500),
    device TEXT NOT NULL CHECK (length(device) BETWEEN 1 AND 500)
);
CREATE INDEX playlist_health_lookup
    ON playlist_health (experiment, withdrawn, code);
CREATE TABLE playlist_health_revisions (
    code TEXT NOT NULL
        REFERENCES playlist_health(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER playlist_health_revision_increments
BEFORE UPDATE ON playlist_health
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER playlist_health_no_restore_on_update
BEFORE UPDATE ON playlist_health
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
