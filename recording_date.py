from collections import ChainMap

def recording_node(track_node):
    """The recording for a track.

    Tracks from a release wrap their recording; a standalone recording is
    handed to metadata processors as the recording node itself.
    """
    return track_node.get("recording", track_node)

def script_variables_for_relation(rel):
    key_base = '~{}:{}:{}'.format(rel["target-type"], rel["direction"], rel["type"]).replace(' ', '_')
    non_none = list(filter(lambda x: x is not None, [rel["begin"], rel["end"]]))
    return {
        key_base + ':begin': rel["begin"],
        key_base + ':end': rel["end"],
        key_base + ':first': min(non_none, default=None),
        key_base + ':last': max(non_none, default=None),
    }

def script_variables_for_recording(recording):
    relations = recording.get("relations", [])
    script_variables = dict(ChainMap(*map(script_variables_for_relation, relations)))
    return script_variables

def add_recording_metadata(metadata, recording):
    relations = script_variables_for_recording(recording)
    for rel, date in relations.items():
        metadata[rel] = date
    metadata["recordingdate"] = \
        relations.get("~work:forward:performance:last") \
        or relations.get("~event:backward:recorded_at:last") \
        or relations.get("~place:backward:recorded_at:last") \
        or relations.get("~area:backward:recorded_in:last")
