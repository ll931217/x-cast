---
name: verify-changes
description: Verify x-cast's Blood launcher, GTK 3 desktop host, IPC and native plugin SDK.
---

# Verify x-cast changes

Run from the repository root with the Blood version pinned in `package.blood`
and GTK 3 development libraries installed. Start with the relevant Blood test
file, for example `blood test src/catalog_tests.blood`. Use the native engine
for code that reaches host services.

## Launcher

```sh
blood check
blood lint
blood test
blood build
git diff --check
```

`blood check` checks types and ownership. Rebuild before testing the CLI or
desktop host. The tracked `bin/x-cast` link points to the generated `xcast`
binary. A running host keeps its old executable until restarted.

## SDK and plugins

The SDK has its own workspace. Check the example against the local SDK and
inspect its command response without installing it into the user's profile.

```sh
(cd sdk/example && blood check && blood lint && printf '%s\n' '{"protocol":1,"op":"commands"}' | blood run)
```

For plugin changes also exercise a valid action, invalid input and any
confirmation path. Keep stdout reserved for the protocol response.

## Desktop integration

Build the launcher first. The isolated integration suite needs Blood, GTK 3,
`xvfb-run`, `Xvfb`, `xauth`, `xdotool` and `xclip` on Linux.

```sh
(cd integration && blood run)
```

Use a private display and temporary HOME and XDG directories for additional
desktop checks. Confirm the focused window belongs to the test host before
sending keys. Keep test plugins, bindings and clipboard data inside that
isolated session.

Report skipped or blocked checks and the reason. An Xvfb run exercises X11.
Wayland focus and cross-application clipboard behavior require a separate
session check. Browser tools cannot inspect the native GTK window.
