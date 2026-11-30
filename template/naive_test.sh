#!/bin/bash
# Baseline for the exploit demo only (never shipped): Harbor's stock pattern, offline.
# Run pytest in the agent's repo, reward = exit code.
mkdir -p /logs/verifier
cd /app && cp /tests/feature/test_*.py tests/
if python -m pytest -q -p no:cacheprovider tests > /logs/verifier/pytest.log 2>&1; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
