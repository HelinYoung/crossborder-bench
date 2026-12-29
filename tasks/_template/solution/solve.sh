#!/usr/bin/env bash
# harbor-canary GUID {{CANARY}}
set -euo pipefail

# GOLD SOLUTION. Harbor runs this inside the task environment as the `oracle` agent.
# It must transform the baseline state into a state where every verifier check passes.
mkdir -p /app/out

# TODO: replace with the reference solution.
echo '{}' > /app/out/result.json
