-- Fuse checks read a rolling window (experiment, window_end) with many reports per
-- experiment. The lookup index on (experiment, withdrawn, code) cannot constrain
-- window_end, so the window becomes a filtered full scan. Add a range-capable index
-- covering the rolling-window predicate, keeping the original browse index intact.
CREATE INDEX playlist_health_window
    ON playlist_health (experiment, window_end, device);
