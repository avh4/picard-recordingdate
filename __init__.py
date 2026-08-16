from itertools import count
from weakref import WeakKeyDictionary

from .recording_date import add_recording_metadata, recording_node

# The relationships that add_recording_metadata knows how to read dates from.
RECORDING_INCLUDES = ('area-rels', 'artist-rels', 'event-rels', 'place-rels', 'work-rels')

# MusicBrainz caps a browse request at 100 results.
BROWSE_LIMIT = 100

# Album tasks are keyed by id, and a release can list the same recording more
# than once, so pair the request with a counter to keep the keys unique.
_task_counter = count()

# Album -> the tracks of the release currently being loaded, keyed by recording.
# Weak so that entries go away with the album, and holding onto the release node
# lets a reload be told apart from the load that created the entry: Picard
# parses a fresh node every time, so a different object means a new load and a
# stale entry that has to be thrown away.
_loading = WeakKeyDictionary()

def process_track(api, track, metadata, track_node, release_node=None):
    recording_id = recording_node(track_node).get("id")
    if not recording_id:
        api.logger.debug("No recording for track %r, skipping recording date", metadata["title"])
        return

    # Album is a weak reference, so hold onto it until the request is done.
    album = track.album
    if album is None:
        api.logger.debug("Recording %s has no album, skipping recording date", recording_id)
        return

    release_id = release_node.get("id") if release_node else None
    if release_id:
        collect_for_release(api, album, release_id, release_node, recording_id, metadata)
    else:
        # A standalone recording is loaded on its own, so there is nothing to
        # batch it with.
        request_recording(api, album, recording_id, metadata)

def collect_for_release(api, album, release_id, release_node, recording_id, metadata):
    """Note that a track wants a date, and start the release's request if needed.

    Every track on a release is processed in one go, before any reply can be
    delivered, so the first track can start a request that covers all of them
    and the rest just add themselves to it.
    """
    tracks = _loading.get(album)
    if tracks is None or tracks.release_node is not release_node:
        tracks = TrackDates(release_node)
        _loading[album] = tracks
        started = False
    else:
        started = True

    tracks.add(recording_id, metadata)

    if not started:
        request_release(api, album, release_id, tracks, offset=0)

class TrackDates:
    """The metadata waiting on a date, keyed by recording."""

    def __init__(self, release_node):
        self.release_node = release_node
        self._by_recording = {}

    def add(self, recording_id, metadata):
        self._by_recording.setdefault(recording_id, []).append(metadata)

    def apply(self, recording):
        for metadata in self._by_recording.get(recording.get("id"), ()):
            add_recording_metadata(metadata, recording)

def request_release(api, album, release_id, tracks, offset):
    """Fetch one page of the release's recordings, with their relationships."""
    task_id = "release_%s_%d" % (release_id, next(_task_counter))

    def on_result(document, reply, error):
        try:
            if error:
                api.logger.warning(
                    "Could not load relationships for release %s: %s", release_id, reply.errorString()
                )
                return

            recordings = document.get("recordings", ())
            for recording in recordings:
                tracks.apply(recording)

            # Releases longer than the browse limit come back a page at a time.
            next_offset = offset + len(recordings)
            if recordings and next_offset < document.get("recording-count", 0):
                request_release(api, album, release_id, tracks, next_offset)
        finally:
            api.complete_album_task(album, task_id)

    add_task(
        api,
        album,
        task_id,
        lambda: api.mb_api.browse_recordings(
            on_result,
            inc=RECORDING_INCLUDES,
            release=release_id,
            limit=str(BROWSE_LIMIT),
            offset=str(offset),
        ),
    )

def request_recording(api, album, recording_id, metadata):
    """Fetch a single recording's relationships."""
    task_id = "recording_%s_%d" % (recording_id, next(_task_counter))

    def on_result(document, reply, error):
        try:
            if error:
                api.logger.warning(
                    "Could not load relationships for recording %s: %s", recording_id, reply.errorString()
                )
            else:
                add_recording_metadata(metadata, document)
        finally:
            api.complete_album_task(album, task_id)

    add_task(
        api,
        album,
        task_id,
        lambda: api.mb_api.get_track_by_id(recording_id, on_result, inc=RECORDING_INCLUDES),
    )

def add_task(api, album, task_id, request_factory):
    api.add_album_task(
        album,
        task_id,
        "Fetching recording date",
        # Deliberately non-blocking, and deliberately without a timeout.
        #
        # A blocking task is forced to carry a timeout of at most 30s, measured
        # from when the task is created rather than from when its request goes
        # out, so a release that is slow to come back would expire. Picard
        # 3.0.0b9 then calls .abort() on the PendingRequest in
        # Album.check_timed_out_tasks(), which has no such method, and the
        # AttributeError escapes the RuntimeError it guards for.
        blocking=False,
        timeout=None,
        request_factory=request_factory,
    )

def enable(api):
    api.register_track_metadata_processor(process_track)
