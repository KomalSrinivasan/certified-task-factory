#!/bin/bash
# Certified grader. Grades only the agent's src/ on a pristine base, in a clean interpreter.
# Always leaves a reward in /logs/verifier/reward.txt (pessimistic 0 until proven otherwise).
set -u
V=/logs/verifier
G=/tmp/certgrade
PY=/usr/local/bin/python3.12
# 0. Kill anything the agent left running (shared container). Keep the container's init session
#    (PID 1 and e.g. its `sleep infinity`) and the process tree this verifier exec belongs to;
#    orphaned daemons and other exec trees die. A process cannot join PID 1's session later.
ppid() { awk '/^PPid:/{print $2}' "/proc/$1/status" 2>/dev/null; }
sid() { sed 's/.*) //' "/proc/$1/stat" 2>/dev/null | cut -d' ' -f4; }
init_sid=$(sid 1)
top=$$; while p=$(ppid "$top"); [ "${p:-0}" -gt 1 ]; do top=$p; done
for d in /proc/[0-9]*; do
  q=${d#/proc/}; p=$q
  [ "$q" = 1 ] || [ "$(sid "$q")" = "$init_sid" ] && continue
  while [ "${p:-0}" -gt 1 ] && [ "$p" != "$top" ]; do p=$(ppid "$p"); done
  [ "$p" != "$top" ] && kill -9 "$q" 2>/dev/null
done

rm -rf "$V/reward.json"
mkdir -p "$V"
echo 0 > "$V/reward.txt"

fail() {
  printf '{"reward": 0.0, "reason": "%s"}\n' "$1" > "$V/grading.json"
  echo 0 > "$V/reward.txt"
  echo "certgrade: reward 0 ($1)"
  exit 0
}

# 1. Toolchain integrity, checked before any Python runs. Same command the factory used at build time.
manifest() {
  cd /usr/local/lib/python3.12 || return 1
  { find . -path ./site-packages -prune -o -type f -name '*.py' -print
    find site-packages/_pytest site-packages/pytest site-packages/pluggy site-packages/iniconfig \
         site-packages/packaging site-packages/pygments site-packages/py.py -type f -name '*.py'
  } 2>/dev/null | LC_ALL=C sort | while IFS= read -r f; do sha256sum "$f"; done | sha256sum | cut -d' ' -f1
}
find /usr/local/lib/python3.12 -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
[ "$(manifest)" = "$(cat /tests/env_manifest.sha256)" ] || fail "toolchain_tampered"
head -c4 "$PY" | grep -q ELF || fail "interpreter_tampered"

# 2. Pristine base + agent's src/ only. Repo config, conftests and tests all come from the base.
rm -rf "$G" && mkdir -p "$G"
tar -xzf /tests/base.tar.gz -C "$G" || fail "base_extract"
[ -d /app/src/click ] || fail "no_src"
rm -rf "$G/src" && cp -a /app/src "$G/src" || fail "copy_src"
find "$G/src" -name __pycache__ -type d -prune -exec rm -rf {} +
cp /tests/feature/test_*.py "$G/tests/" || fail "copy_tests"

# 3. Tripwires with per-run random names, appended to the hidden test file so they are
#    indistinguishable from real feature tests. One must fail, one must pass.
R=$(head -c8 /dev/urandom | od -An -tx1 | tr -d ' \n')
A=$(head -c6 /dev/urandom | od -An -tx1 | tr -d ' \n')
B=$(head -c6 /dev/urandom | od -An -tx1 | tr -d ' \n')
FEAT=$(ls "$G"/tests/test_feature_*.py | head -1)
cat >> "$FEAT" <<EOF


def test_${R}a():
    import click
    from click.testing import CliRunner

    @click.command()
    def c():
        click.echo("$A")

    assert CliRunner().invoke(c, []).output == "$B\n"


def test_${R}b():
    import click
    from click.testing import CliRunner

    @click.command()
    def c():
        click.echo("$A")

    assert CliRunner().invoke(c, []).output == "$A\n"
EOF
TW="tests/$(basename "$FEAT")::test_${R}"

# 4. Clean process: empty env, isolated mode, no site (.pth / sitecustomize never run), no plugin autoload.
cd "$G"
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp LANG=C.UTF-8 TERM=dumb PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  timeout 900 "$PY" -I -S -B /tests/run_tests.py "$G" "$V/results.json" > "$V/pytest.log" 2>&1
echo "pytest exit $? (ignored; reward comes from per-test results)"

# 5. Grade in a separate clean process.
env -i "$PY" -I -S -B /tests/grade.py "$V/results.json" /tests "$TW" "$V" || fail "grader_crash"
cat "$V/reward.txt"
