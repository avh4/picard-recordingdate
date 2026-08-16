#!/bin/bash

set -euo pipefail

python3 validate_manifest.py
exec python3 test_recording_date.py
