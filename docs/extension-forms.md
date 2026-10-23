# Native extension forms

`plugin/ui/ExtensionForm.qml` is a standalone Qt Quick `FocusScope`, not a window
or card. Anchor it in the launcher's available content area; it clips and scrolls
overflow and scrolls focused controls into view. It uses existing Qt Quick
Controls and `qs.Commons` fonts/colors. No additional dependency is required.

## Integration contract

- `property var fields`: ordered array of `{id, type, title, placeholder, value,
  options, error}`. IDs must be unique nonempty strings, stable across renders.
- `type`: exactly `TextField`, `PasswordField`, `TextArea`, `Checkbox`, or
  `Dropdown`. Text values are strings; checkbox values are booleans. Dropdown
  values are strings and `options` is `[{title, value}]` with unique values.
  Defaults are `""` or `false`; an unmatched dropdown value has no selection.
- `property var values`: optional host value object keyed by field ID. Own keys
  override `field.value`; omitted keys fall back to the field's value/default.
- `readonly property var currentValues`: current local value snapshot.
- `fieldEdited(string id, var value)`: native user edits only. Forward to the
  runtime's field-change handler. Programmatic reconciliation does not emit it.
- `submitted(var values)`: a fresh complete value object for current fields.
  Forward to the active submit action. Passwords are included for the runtime;
  do not log or persist this payload automatically.
- `cancelled()`: request navigation back/cancellation; parent owns navigation.
- `focusFirst()`: focus first native editor after creation/show.
- `submit()`: submit unless a field has a nonempty host `error` or unsupported
  type. Focuses the first invalid editor. Validation itself belongs to runtime.

Replace arrays/objects when updating host metadata; nested in-place mutation is
not observable by QML. Local drafts are keyed by ID and survive title, error,
option and ordering updates. Only a changed incoming scalar value replaces a
draft; repeated unchanged host values are not reset commands. To intentionally
reset a draft to the same original value, recreate the form (or clear fields
before providing a new form). Removed IDs are dropped from submissions.
Use a new component instance for a different form/navigation session.

Tab/Shift+Tab navigate editors, including TextArea; plain Enter inserts a newline
in TextArea. Ctrl+Enter submits and Escape cancels when not consumed by a native
popup (Escape first dismisses an open dropdown). Parent launcher shortcuts must
not intercept these keys or treat ordinary text entry as root search. Native
dropdown arrow keys select options; Space toggles a focused checkbox. Controls
have accessible names and error descriptions; labels/errors render plain text.

The runtime/launcher adapter maps supported `Form.*` nodes to this schema and
owns action panels, validation callbacks and submitted/cancelled event routing.
It must fail explicitly for unsupported controls, including date/file/tag
pickers; never silently discard them or pretend an extension is compatible.
The component defensively displays unsupported types and blocks submission too.

## Verification

Run `.venv/bin/python tests/extension-form-ui.py` separately from QCoreApplication
test discovery. It creates an isolated offscreen QGuiApplication, loads the real
component via a temporary QML window and real host Style/Color shim, and uses
QtTest keys only against that window. It checks native editing, password echo,
tab order, multiline input, dropdown/checkbox changes, validation, submission,
cancellation and metadata/controlled-value reconciliation. No desktop input,
external docs or extra dependencies are used.
