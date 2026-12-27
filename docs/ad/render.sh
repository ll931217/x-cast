#!/usr/bin/env bash
# After "make deps", run docs/ad/render.sh with a dedicated Bloodshot checkout.
# Requires the Linux dependencies from Bloodshot's docs/setup.md and librsvg.
# Additional arguments go to the film CLI, e.g. --still target/cover.png --at f160.
set -euo pipefail
ad=$(cd "$(dirname "$0")" && pwd)
export WGPU_HOME="${WGPU_HOME:-$ad/../../.blood/native/wgpu-v29.0.1.1}"
cd "${1:?Usage: render.sh /path/to/bloodshot [film options]}"
shift
revision=be0aff7dfc4c786be875f89c8e23a345dcdda708
if [[ $(git rev-parse HEAD) != "$revision" ]]; then
    echo "Use https://github.com/anomalyco/bloodshot at $revision" >&2
    exit 1
fi
./scripts/bloodshot setup
mkdir -p target/xcast
film=src/examples/flagship/xcast_spot.blood
# Leave the upstream example list unchanged after rendering.
(set -C; cat "$ad/xcast_spot.blood" > "$film")
trap 'rm -f "$film"' EXIT
cp "$ad/../../assets/fonts/anton.ttf" "$ad/../../assets/fonts/openmono-brand-700.ttf" target/xcast/
# Launcher v0.2.0, in reading order. Keep every pixel of the isolated X11 captures.
ffmpeg -v error -y -i "$ad/launcher.png" -vf 'untile=3x5,scale=1152:932:flags=lanczos' target/xcast/%d.png
# Reserve the larger textures for the two close-ups.
for slot in 4 15; do
    x=$(( (slot - 1) % 3 * 768 ))
    y=$(( (slot - 1) / 3 * 621 ))
    ffmpeg -v error -y -i "$ad/launcher.png" -vf "crop=768:621:$x:$y,scale=2304:1863:flags=lanczos" "target/xcast/$slot.png"
done
rsvg-convert -w 512 -h 512 "$ad/../../assets/x-cast.svg" -o target/xcast/mark.png
# Each tile is the search field and first result from a converted extension.
ffmpeg -v error -y -i "$ad/plugins.png" -vf 'scale=iw*2:ih*2:flags=lanczos' target/xcast/plugins.png
# Repeat three bars of the original 120 BPM score, keeping the final hit on the logo.
ffmpeg -v error -y -i "$ad/score.flac" -filter_complex \
    '[0:a]asplit[a][b];[a]atrim=end=12.004[start];[b]atrim=start=5.996,asetpts=PTS-STARTPTS[tail];[start][tail]acrossfade=d=0.008' \
    -c:a pcm_s16le target/xcast/score.wav
./scripts/bloodshot verify xcast_spot
if (( $# == 0 )); then
    set -- --render target/x-cast.mp4 --preset print
fi
./target/xcast_spot "$@"
