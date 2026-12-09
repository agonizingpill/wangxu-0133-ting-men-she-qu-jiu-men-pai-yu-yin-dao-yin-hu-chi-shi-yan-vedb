"""Operating permissions and route names for the service."""
from domain import households, direction_clips, experiment_layers, playlist_health, assignments

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

OPERATIONS = {
    'register-household-slot': (households.register, TEAM),
    'revise-household-slot': (households.revise, TEAM),
    'withdraw-household-slot': (households.withdraw, ADMIN),
    'browse-household-slot': (households.browse, ALL),
    'revisions-household-slot': (households.revisions, TEAM),
    'get-household-slot': (households.current, ALL),
    'eligible-household': (households.evaluate, ALL),
    'register-direction-clip': (direction_clips.register, TEAM),
    'revise-direction-clip': (direction_clips.revise, TEAM),
    'withdraw-direction-clip': (direction_clips.withdraw, ADMIN),
    'browse-direction-clip': (direction_clips.browse, ALL),
    'revisions-direction-clip': (direction_clips.revisions, TEAM),
    'get-direction-clip': (direction_clips.current, ALL),
    'resolve-direction-clip': (direction_clips.evaluate, ALL),
    'register-experiment': (experiment_layers.register, TEAM),
    'revise-experiment': (experiment_layers.revise, TEAM),
    'withdraw-experiment': (experiment_layers.withdraw, ADMIN),
    'browse-experiment': (experiment_layers.browse, ALL),
    'revisions-experiment': (experiment_layers.revisions, TEAM),
    'get-experiment': (experiment_layers.current, ALL),
    'preview-experiment-layer': (experiment_layers.evaluate, ALL),
    'register-playback-counter': (playlist_health.register, TEAM),
    'revise-playback-counter': (playlist_health.revise, TEAM),
    'withdraw-playback-counter': (playlist_health.withdraw, ADMIN),
    'browse-playback-counter': (playlist_health.browse, ALL),
    'revisions-playback-counter': (playlist_health.revisions, TEAM),
    'get-playback-counter': (playlist_health.current, ALL),
    'check-playback-fuse': (playlist_health.evaluate, ALL),
    'register-assignment': (assignments.register, TEAM),
    'revise-assignment': (assignments.revise, TEAM),
    'withdraw-assignment': (assignments.withdraw, ADMIN),
    'browse-assignment': (assignments.browse, ALL),
    'revisions-assignment': (assignments.revisions, TEAM),
    'get-assignment': (assignments.current, ALL),
    'choose-direction-guide': (assignments.evaluate, TEAM),
}

# Read-only evidence commands must see the currently committed policy on every call,
# so they cannot be served from a stored reply. Mutating commands honor Idempotency-Key
# so a retried request reuses the original receipt instead of enrolling again.
NO_REPLAY = frozenset(
    name for name, (handler, roles) in OPERATIONS.items()
    if name.startswith(('get-', 'browse-', 'revisions-', 'eligible-', 'resolve-',
                        'preview-', 'check-'))
)
