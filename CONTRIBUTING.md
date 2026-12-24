# Contributing

Install in a virtual environment with `python -m pip install -e .`.
Run `python -m unittest discover -s tests -v` and the offline multi-agent example
before submitting changes. New behavior should include deterministic tests.
Do not commit secrets, generated databases, proprietary datasets, or employer
code. Benchmark claims must state workload, environment and methodology.

The core uses only Python's standard library. New dependencies require a clear
reason. Keep provider integrations optional.
