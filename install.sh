#!/bin/bash
# Builds Download Manager and installs it for you. Safe to run again after changing the code.
exec "$(dirname "$0")/build.sh" --install
