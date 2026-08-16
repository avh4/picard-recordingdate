"""Check MANIFEST.toml against the rules Picard v3 applies when loading a plugin.

Picard reads the required fields from the top level of the manifest, so nesting
them under a table makes the plugin fail to load with no obvious clue as to why.
This mirrors picard.plugin3.validator closely enough to catch that.
"""

import re
import sys
import tomllib

# picard.plugin3.validator.REQUIRED_MANIFEST_FIELDS
REQUIRED_FIELDS = ('uuid', 'name', 'description', 'api')

UUID_V4 = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$', re.IGNORECASE)

# The RFC 4122 example UUID, which is what most templates paste in.
EXAMPLE_UUID = '550e8400-e29b-41d4-a716-446655440000'

CATEGORIES = ('coverart', 'formats', 'metadata', 'other', 'scripting', 'ui')

def errors_for(manifest):
    for field in REQUIRED_FIELDS:
        if not manifest.get(field):
            yield "missing required top-level field: %s" % field

    uuid = manifest.get('uuid')
    if uuid:
        if not UUID_V4.match(uuid):
            yield "uuid is not a v4 UUID: %s" % uuid
        elif uuid.lower() == EXAMPLE_UUID:
            yield "uuid is the RFC 4122 example UUID; generate one with uuidgen"

    api = manifest.get('api')
    if api is not None and not isinstance(api, list):
        yield "api must be a list of version strings, got %r" % (api,)

    for category in manifest.get('categories', []):
        if category not in CATEGORIES:
            yield "unknown category %r, expected one of %s" % (category, ', '.join(CATEGORIES))

def main():
    with open('MANIFEST.toml', 'rb') as f:
        manifest = tomllib.load(f)

    errors = list(errors_for(manifest))
    if errors:
        for error in errors:
            print("MANIFEST.toml: %s" % error, file=sys.stderr)
        return 1

    print("MANIFEST.toml OK (%s %s)" % (manifest['name'], manifest.get('version', '')))
    return 0

if __name__ == '__main__':
    sys.exit(main())
