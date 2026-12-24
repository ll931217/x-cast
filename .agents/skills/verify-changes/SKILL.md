---
name: verify-changes
description: Verify the Blood core, Python providers, JavaScript adapters and native QML changes in x-cast.
---

# Verify x-cast changes

Use the repo's `.venv/bin/python`; dependencies are in `pyproject.toml`.
The automatic handbook detector incorrectly suggests pytest: tests use unittest.

Run `blood test && blood check && blood lint && blood build` from the repository root.
The CLI and the Python, Node and Qt tests use the generated `xcast` executable.
Rebuild it after editing Blood sources.

1. Run changed Python test modules by name:
   `.venv/bin/python -m unittest discover -s tests -p 'test_<feature>.py'`.
2. Before landing a phase run regressions:
   - `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'`
   - `node --test tests/*.test.js tests/*.test.mjs`
   - `.venv/bin/python tests/qml-integration.py` (isolated offscreen native Qt).
   - `.venv/bin/python tests/features-ui.py` (real TSX → native UI interaction).
   - `.venv/bin/python tests/extension-form-ui.py` and `.venv/bin/python tests/extension-outcomes-ui.py`.
3. Run `ruff check <changed-python-files>` and
   `ruff format --check <changed-python-files>`; preserve unrelated user changes.
4. No static Python/JS type-checker is configured. Run
   `.venv/bin/python -m compileall -q <changed-python-files>` and
   `node --check <changed-js-files>` as syntax checks, not type-check claims.
5. Run `git diff --check`. Stage only the current phase's owned files.

For extensions also run the fixture tests in `tests/test_node_extensions.py`;
install optional runtime dependencies as documented in `docs/extensions.md`.
Their absence is a missing prerequisite, not proof of runtime compatibility.
For the real upstream target, set `X_CAST_VICINAE_SOURCE` to an unmodified external
Vicinae extensions clone at the revision pinned by
`tests/test_vicinae_number_converter.py`, then run that module and
`tests/features-ui.py` with the same environment. Tests skip explicitly when
optional dependencies/source inputs are missing; report those skips.

`tests/test_wayland.py` starts a private headless Weston compositor and exercises
the real host. It skips only when Weston or Qt's Wayland plugin is absent.
Use `X_CAST_WAYLAND_SCREENSHOT=/absolute/path.png` to retain its rendered capture.

For desktop behavior use an isolated native Qt host with temporary XDG paths.
Browser automation cannot inspect a QML application. Do not send desktop keys
without verifying the active window belongs to that isolated launcher. Use
`tests/smoke.sh` only when the live desktop is intended for testing.

Property-based/mutation packages (Hypothesis/mutmut) are not configured.
Use deterministic boundary/corpus tests and report this tooling gap explicitly;
do not claim property-based or mutation coverage.
