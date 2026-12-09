-- Current household-slot and immutable revision evidence.
CREATE TABLE households (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    device TEXT NOT NULL CHECK (length(device) BETWEEN 1 AND 500),
    household TEXT NOT NULL UNIQUE CHECK (length(household) BETWEEN 1 AND 500),
    neighborhood TEXT NOT NULL CHECK (neighborhood IN ('east', 'west')),
    consented INTEGER NOT NULL CHECK (consented IN (0, 1)),
    valid_end INTEGER NOT NULL CHECK (valid_end BETWEEN 0 AND 1000000),
    preferred TEXT NOT NULL CHECK (preferred IN ('slow', 'normal'))
);
CREATE INDEX households_lookup
    ON households (device, withdrawn, code);
CREATE TABLE households_revisions (
    code TEXT NOT NULL
        REFERENCES households(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER households_revision_increments
BEFORE UPDATE ON households
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER households_no_restore_on_update
BEFORE UPDATE ON households
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
