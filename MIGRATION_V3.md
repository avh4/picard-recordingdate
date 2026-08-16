# Picard v2 to v3 migration

Notes on porting this plugin to the Picard v3 plugin API, verified against
Picard 3.0.0b9 (`picard/plugin3/`, `picard/webservice/`).

## Plugin metadata moved to MANIFEST.toml

The `PLUGIN_NAME` / `PLUGIN_VERSION` / `PLUGIN_API_VERSIONS` module constants
are gone. Picard now reads `MANIFEST.toml`, and `uuid`, `name`, `description`,
and `api` are **required and must be top-level keys** — nesting them under a
table such as `[metadata]` makes the manifest fail validation and the plugin
never loads (`picard/plugin3/validator.py`, `REQUIRED_MANIFEST_FIELDS`).

The `uuid` is the plugin's identity in Picard's registry, so it has to be
generated per plugin (`uuidgen`). Picard rejects well-known placeholder UUIDs.

`./test.sh` runs `validate_manifest.py`, which checks these rules.

## Entry point

A module-level `enable(api)` replaces the module-level registration calls.
Picard calls it with a `PluginApi` instance after loading the module. A
`disable()` (no arguments) is optional and this plugin doesn't need one.

```python
def enable(api):
    api.register_track_metadata_processor(process_track)
```

## Processor signature

`register_track_metadata_processor` wraps the function with
`partial(function, self)`, so `api` arrives as the first argument:

```python
# v2
def process_track(album, metadata, track, release):

# v3
def process_track(api, track, metadata, track_node, release_node=None):
```

Note that the second argument is now the `Track` object, and the raw node moved
to `track_node`. Both call sites still pass a node, and they pass different
shapes:

- `picard/album.py` passes a release track node, whose recording is at
  `track_node["recording"]`
- `picard/track.py` passes the recording node itself for standalone recordings

`recording_node()` in `recording_date.py` handles both.

## Web service

`album.tagger.webservice.get(host, port, path, handler, ...)` is gone.
Picard 3's `WebService` has no `get()` at all — requests go through
`get_url(**kwargs)` with a full `url=`, and `WSRequest` has no host/port/path
parameters.

For MusicBrainz lookups the helper is simpler and resolves `server_host` /
`server_port` itself, which is why the plugin no longer reads config at all:

```python
api.mb_api.get_track_by_id(recording_id, handler, inc=RECORDING_INCLUDES)
```

`get_track_by_id` requests `/ws/2/recording/<id>`. Responses are parsed as JSON
by default.

That call is only used for standalone recordings now. Asking for one recording
per track meant hundreds of lookups for a box set, which MusicBrainz answers
with 503s once it has had enough, so a release is fetched with a single browse
instead:

```python
api.mb_api.browse_recordings(handler, inc=RECORDING_INCLUDES, release=release_id,
                             limit='100', offset='0')
```

Browse accepts the same relationship includes as a direct lookup and returns
`recordings` along with `recording-count`, 100 at a time. The Complete Riverside
Recordings has 158 recordings, so it costs two requests rather than 158.

Every track on a release is processed in one synchronous pass, before the event
loop can deliver any reply, so the first track can start the request and the
rest simply add themselves to it. Reloads are told apart by identity of the
release node, which Picard parses afresh each time.

Handlers take exactly three arguments, `(document, reply, error)`, and are
called with three arguments on every path including failures — where `document`
is `b''` rather than `None`, so `error` is the only reliable success check.

## Request accounting

Poking `album._requests` and `album._finalize_loading()` is replaced by a task
API:

```python
api.add_album_task(album, task_id, description, blocking=False, timeout=None,
                   request_factory=lambda: ...)
# then, in the handler:
api.complete_album_task(album, task_id)
```

Three things worth knowing:

- Pending tasks are held in a plain dict keyed by task id, so a duplicate id
  silently overwrites the earlier task. A release can list the same recording
  more than once, so the id pairs the recording with a counter.
- `blocking=True` looks like the way to match v2, where `album._requests` held
  finalization until the dates arrived, but it is a trap for a plugin that
  makes one request per track. Blocking tasks are forced to carry a timeout of
  at most 30s, and the clock starts when the task is created rather than when
  its request is sent. Every track is processed as the album loads while
  MusicBrainz serves roughly a request per second, so on a release of any size
  the tail of the queue always expires.
- Timing out is worse than merely losing the data. `Album.check_timed_out_tasks()`
  in Picard 3.0.0b9 calls `task_info.request.abort()`, but `PendingRequest` has
  no `abort()` and the guard only catches `RuntimeError`, so the `AttributeError`
  escapes into the web service reply handler and takes out album loading. The
  sibling `cancel_tasks()` does it correctly via `webservice.abort_task()`.
  Leaving the timeout as `None` keeps `is_timed_out()` false and stays clear of
  that path entirely.

Non-blocking means the dates can land after tagger scripts have run and after
`orig_metadata` is copied. They are still written to the live `track.metadata`,
so they reach the UI and any subsequent save.

## Imports

Plugins are installed as git checkouts in directories named
`<module>_<uuid>`, and the module is registered as `picard.plugins.<directory
name>`. That name is not predictable, so sibling modules must be imported
relatively:

```python
from .recording_date import add_recording_metadata, recording_node
```

## Packaging

v3 has no zip plugin format, so `build.sh` was removed. `install.sh` copies the
plugin into Picard's `plugins3` folder instead.

## Unchanged

`recording_date.py` is version-agnostic and kept its logic. The only change was
tolerating a recording with no `relations` key, since the plugin now runs
against every track.
