from itertools import count

from .recording_date import add_recording_metadata, recording_node

# The relationships that add_recording_metadata knows how to read dates from.
RECORDING_INCLUDES = ('area-rels', 'artist-rels', 'event-rels', 'place-rels', 'work-rels')

# Album tasks are keyed by id, and a release can list the same recording more
# than once, so pair the recording with a counter to keep the keys unique.
_task_counter = count()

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

    api.add_album_task(
        album,
        task_id,
        "Fetching recording date",
        # Deliberately non-blocking, and deliberately without a timeout.
        #
        # A blocking task is forced to carry a timeout of at most 30s, measured
        # from when the task is created rather than from when its request goes
        # out. Every track on an album is processed at once while MusicBrainz
        # serves roughly a request per second, so on a large release the tail of
        # the queue would always expire. Picard 3.0.0b9 then calls .abort() on
        # the PendingRequest in Album.check_timed_out_tasks(), which has no such
        # method, and the AttributeError escapes the RuntimeError it guards for.
        blocking=False,
        timeout=None,
        request_factory=lambda: api.mb_api.get_track_by_id(recording_id, on_result, inc=RECORDING_INCLUDES),
    )

def enable(api):
    api.register_track_metadata_processor(process_track)
