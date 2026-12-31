#!/bin/bash
# Run only inside a disposable headless Hyprland. Never send keys into the
# developer's normal session. The harness must explicitly supply the bundle.
set -euo pipefail
: "${XCAST_TEST_BUNDLE:?Point to an absolute x-cast bundle directory}"
[[ $HOME == /tmp/tmp.* && $HOME == "$XDG_RUNTIME_DIR" && $XCAST_TEST_BUNDLE == /* ]]
[[ $WAYLAND_DISPLAY != /* && -S "$HOME/$WAYLAND_DISPLAY" && -z ${DISPLAY:-} ]]
[[ -S "$HOME/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket.sock" ]]
hyprctl -j monitors | jq -e 'length==1 and .[0].name=="TEST"' >/dev/null
hyprctl -j clients | jq -e 'length==0' >/dev/null
[[ ! -e "$HOME/x-cast.sock" && ! -e "$HOME/atria" && ! -e "$HOME/.local/lib/atria-wayland" ]]
bin=$XCAST_TEST_BUNDLE/xcast
export XDG_CONFIG_HOME="$HOME/config" XDG_DATA_HOME="$HOME/data"
mkdir -p "$HOME/.local/lib/atria-wayland/bin" "$XDG_CONFIG_HOME/x-cast" "$HOME/atria"
mkdir "$HOME/mock"
printf '#!/bin/sh\ntouch "%s/forbidden"\nexit 1\n' "$HOME" > "$HOME/mock/deny"
chmod +x "$HOME/mock/deny"
for item in systemctl loginctl i3-msg i3lock hyprlock shutdown reboot; do
    ln -s "$HOME/mock/deny" "$HOME/mock/$item"
done
export PATH="$HOME/mock:$PATH"
helper=$HOME/.local/lib/atria-wayland/bin/atria-wayland-action
cat > "$helper" <<'ACTION'
#!/bin/sh
echo "$*" >> "$HOME/events"
ACTION
chmod +x "$helper"
printf 'plugins:\n  clipboard-history:\n    capture: true\n    persist: true\n' > "$XDG_CONFIG_HOME/x-cast/config.yaml"
"$bin" host > "$HOME/host.log" 2>&1 & pid=$!
trap 'kill "$pid" ${term:-} 2>/dev/null || true' EXIT
until_true() {
    for _ in {1..100}; do
        if "$@" >/dev/null 2>&1; then return 0; fi
        sleep .05
    done
    echo "Timed out waiting for $*" >&2
    hyprctl -j clients >&2
    tail "$HOME/host.log" "$HOME/terminal.log" >&2 || true
    return 1
}
shown() { hyprctl -j layers | jq -e 'any(.. | objects; .namespace=="x-cast")'; }
hidden() { ! shown; }
until_true test -S "$HOME/x-cast.sock"
"$bin" show
until_true shown
"$bin" hide
until_true hidden
"$bin" doctor
actions=(lock suspend logout reboot poweroff)
for i in "${!actions[@]}"; do
    : > "$HOME/events"
    "$bin" power
    until_true shown
    sleep .2
    for ((n=0; n<i; ++n)); do wtype -k Down; done
    wtype -k Return
    if ((i)); then
        sleep .2
        test ! -s "$HOME/events"
        wtype -k Return
    fi
    until_true grep -qx "${actions[i]}" "$HOME/events"
    test ! -e "$HOME/forbidden"
    until_true hidden
done
hyprctl dispatch 'hl.dsp.focus({workspace=2})'
alacritty --title WaylandProbe -e sleep 60 > "$HOME/terminal.log" 2>&1 & term=$!
active() { hyprctl -j activewindow | jq -e '.title=="WaylandProbe"'; }
moved() { hyprctl -j clients | jq -e 'any(.[]; .title=="WaylandProbe" and .workspace.id==1)'; }
mapped() { hyprctl -j clients | jq -e 'any(.[]; .mapped and .title=="WaylandProbe" and .workspace.id==2)'; }
until_true mapped
"$bin" show
until_true shown
"$bin" hide
until_true hidden
hyprctl dispatch 'hl.dsp.focus({workspace=1})'
id=$("$bin" call rootSearch.search '{"query":"@WaylandProbe"}' | jq -er '.data[0].rows[0].id')
"$bin" call rootSearch.performAction "$(jq -nc --arg id "$id" '{id:$id,action:"focus"}')" | jq -e '.ok'
until_true active
hyprctl dispatch 'hl.dsp.focus({workspace=1})'
"$bin" call rootSearch.performAction "$(jq -nc --arg id "$id" '{id:$id,action:"move-here"}')" | jq -e '.ok'
until_true moved
file="$XDG_DATA_HOME/x-cast/clipboard-history.json"
wl-copy clipbase
until_true grep -q clipbase "$file"
wl-copy --sensitive --paste-once SensitiveFixture
sleep .4
test "$(timeout 2 wl-paste -n)" = SensitiveFixture
touch "$HOME/atria/private"
sleep .3
wl-copy PrivateFixture
sleep .3
rm "$HOME/atria/private"
sleep .3
wl-copy ActiveNormal
until_true grep -q ActiveNormal "$file"
jq -e 'map(.text)==["ActiveNormal","clipbase"]' "$file"
"$bin" quit
wait "$pid"
echo 'Wayland overlay, power confirmation, window controls and clipboard history passed'
