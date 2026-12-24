---
name: verify-changes
description: Verify x-cast's Blood launcher, native Blood UI, IPC and native plugin SDK.
---

# Verify x-cast changes

Use the Blood version pinned in `workspace.blood` and the Linux dependencies
in [the build guide](../../../README.md#build-and-run). Run GNU Make from
the repository root. It verifies the pinned sources and wgpu-native bundle,
then sets the compiler wrapper for native builds and tests.

## Launcher

```sh
make check lint test build
git diff --check
```

Check and lint target `src/`. The test target also runs the SVG suite.
Edit the tracked sources in `extensions/svg/` and `patches/`. Run `make deps`
to regenerate `pkg/svg/` from the pinned archive before testing it directly.
For one test file, run `make deps` and then
`BLOOD_CC="$PWD/.blood/native/wgpu-v29.0.1.1/clang" blood test src/catalog_tests.blood`.
Rebuild before testing the CLI or desktop host. The tracked `bin/x-cast` link points to the generated `xcast`
binary. A running host keeps its old executable until restarted.

## SDK and plugins

The SDK has its own workspace. Check the example against the local SDK and
inspect its command response without installing it into the user's profile.

```sh
(cd sdk/example && blood check && blood lint && printf '%s\n' '{"protocol":1,"op":"commands"}' | blood run)
```

For plugin changes also exercise a valid action, invalid input and any
confirmation path. Keep stdout reserved for the protocol response.

For converter changes, use `make integration` to exercise strict rejection,
partial conversion, overwrite protection, standalone installation and
clipboard actions. Check the [conversion guide](../../../docs/plugins.md#convert-a-raycast-or-vicinae-extension)
for the supported subset. Keep upstream samples outside the repository.

The integration suite simulates GitHub using a private `curl` on the
installer's PATH. It checks revision pinning, host reload, name collisions
and failed replacement. For a live download, isolate both `X_CAST_CONFIG_DIR`
and `XDG_RUNTIME_DIR`. Check the installed plugin's protocol reply directly
to avoid opening a browser or changing the user's profile.

## Desktop integration

The isolated suite rebuilds the launcher and needs `xvfb-run`, `Xvfb`,
`xauth`, `xdotool`, `xclip` and Mesa’s software Vulkan driver (Lavapipe).
The test uses `xclip` as a second client. Check that a copy survives hiding
the panel, then change the selection externally and expand a snippet.
On Wayland, repeat with the panel focused and hidden, including a change
of owner while another window has focus.
If no system Lavapipe driver is found on Arch, Make verifies and unpacks
`vulkan-swrast` locally. To specify an existing driver manifest, pass
`ICD=/absolute/path/to/lvp.json` to Make.

```sh
make integration
```

Use a private display and temporary HOME and XDG directories for additional
desktop checks. Confirm the focused window belongs to the test host before
sending keys. Keep test plugins, bindings and clipboard data inside that
isolated session. Check square selection edges, real app icons and fallback
icons, keyboard navigation, dismissal and focus on reopen. Start the test
host with `X_CAST_REDUCED_MOTION=1` to check the position indicator settles
immediately. Verify clipboard actions and opt-in history with test data only.

Report skipped or blocked checks and the reason. An Xvfb run exercises X11.
Wayland focus and cross-application clipboard behavior require a separate
session check. Browser tools cannot inspect the native Blood panel.
