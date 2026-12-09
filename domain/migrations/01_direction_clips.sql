-- Current direction-clip and immutable revision evidence.
CREATE TABLE direction_clips (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    neighborhood TEXT NOT NULL CHECK (neighborhood IN ('east', 'west')),
    style TEXT NOT NULL CHECK (style IN ('slow', 'normal')),
    asset TEXT NOT NULL CHECK (length(asset) BETWEEN 1 AND 500),
    captions INTEGER NOT NULL CHECK (captions IN (0, 1)),
    verified INTEGER NOT NULL CHECK (verified IN (0, 1)),
    seconds INTEGER NOT NULL CHECK (seconds BETWEEN 1 AND 300)
);
CREATE INDEX direction_clips_lookup
    ON direction_clips (neighborhood, withdrawn, code);
CREATE TABLE direction_clips_revisions (
    code TEXT NOT NULL
        REFERENCES direction_clips(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER direction_clips_revision_increments
BEFORE UPDATE ON direction_clips
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER direction_clips_no_restore_on_update
BEFORE UPDATE ON direction_clips
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
