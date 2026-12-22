"""On-demand checks that cost money or need the network, kept out of the gate.

The suite stubs the model, so nothing in it says whether extraction is any good.
This package records one real run and scores it:

    python3 -m evals.record      # once, costs a fraction of a cent, needs a key
    python3 -m evals.score       # any time, no network, no model

`evals/` is deliberately outside `tests/`, `playkit/tests/` and
`adventurekit/tests/`, which is what `.githooks/ci-gate.conf` runs before a push.
A recording is evidence a person asked for, not a condition on every push.
"""
