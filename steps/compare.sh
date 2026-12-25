# The comparison (README, "Speed"): compare.cinch built by Stage 3 at --opt 2 with its crates and pypi
# imports bridged from routes/crates (cinch-bindings' project/README.md, "Calling Rust and Python"),
# async-nats's reader and nats-py from the fetched sources, run on the streams bench/input.py writes under
# bench/compare.py, which writes the run's record to PORT_OUT for the driver to bring back into
# bench/results/ (port.json, step "compare"). Arguments go to compare.py: `--launches N` and `--rounds N`
# make a shorter trial.
set -eo pipefail
export PYTHONDONTWRITEBYTECODE=1
ln -sfn "$PORT_SRC/nats.rs/async-nats/src" competitors/src/async-nats
input=$(python3 -I bench/input.py "$PORT_CACHE/compare")
echo "$input"
out="$PORT_CACHE/programs"
CINCH_SHARED_CACHE="$CINCH_STAGE3_CACHE" "$CINCH_PROJECT" --stage "$CINCH_STAGE3" --root . \
  --out "$out" --opt 2 --route imports --crates routes/crates compare.cinch 2>&1 | tail -40
python3 -I bench/compare.py "$out/compare" "$PORT_SRC/nats.py/nats/src:$PWD/bench" "$PORT_CACHE/compare" --input "$input" --record "$PORT_OUT/record.json" \
  --machine "$PORT_MACHINE" ${PORT_HOST:+--host "$PORT_HOST"} --compiler-tree "$CINCH_STAGE3_TREE" --patches "$CINCH_PATCHES" \
  --port-commit "$PORT_COMMIT" --opt 2 --lto thin "$@"
