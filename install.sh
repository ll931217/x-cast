#!/usr/bin/env bash
# Install x-cast for the current user. Keep the final call last for curl | bash.
set -Eeuo pipefail

die() {
    printf 'x-cast: %s\n' "$*" >&2
    exit 1
}

download() {
    curl -qfsSL --proto '=https' --retry 3 --connect-timeout 20 "$1" -o "$2"
}

cleanup() {
    if [[ -n $work ]]; then rm -rf -- "$work"; fi
    if [[ -n $stage ]]; then
        # Blood ships read-only standard library directories.
        chmod -R u+w -- "$stage" 2>/dev/null || :
        rm -rf -- "$stage"
    fi
}

install_packages() {
    local -a packages
    if command -v pacman >/dev/null; then
        packages=(pacman -S --needed make gcc clang curl libarchive patch pkgconf
            wayland libx11 libxrandr libxcb libxkbcommon freetype2 harfbuzz
            fontconfig glib2 pango cairo vulkan-icd-loader xdotool noto-fonts-emoji
            xdg-utils libnotify wl-clipboard)
    elif command -v apt-get >/dev/null; then
        packages=(apt-get install build-essential clang curl libarchive-tools patch
            pkg-config libwayland-dev libx11-dev libxrandr-dev libxcb1-dev
            libxcb-randr0-dev libxcb-xfixes0-dev libxkbcommon-dev libfreetype-dev
            libharfbuzz-dev libfontconfig-dev libglib2.0-dev libpango1.0-dev
            libcairo2-dev libvulkan1 xdotool fonts-noto-color-emoji
            xdg-utils libnotify-bin libglib2.0-bin wl-clipboard)
        # Some distributions provide a pre-19 default and a newer versioned Clang.
        if ! apt-cache show clang | grep -E '^Version: ([0-9]+:)?(19|[2-9][0-9])([.-]|$)' >/dev/null &&
            apt-cache show clang-19 >/dev/null 2>&1; then
            packages+=(clang-19)
        fi
    else
        die 'Install the packages listed in the README and rerun without --deps.'
    fi
    printf 'System packages: sudo %s\n' "${packages[*]}"
    sudo "${packages[@]}"
}

check_dependencies() {
    local tool version candidate
    local -a missing=()
    for tool in curl make bsdtar sha256sum patch pkg-config; do
        if ! command -v "$tool" >/dev/null; then missing+=("$tool"); fi
    done
    if ((${#missing[@]})); then die "Missing ${missing[*]}. Try --deps on Arch, Debian or Ubuntu."; fi
    if ! pkg-config --print-errors --exists wayland-client x11 xrandr xcb xcb-randr \
        xcb-xfixes xkbcommon freetype2 harfbuzz fontconfig glib-2.0 gobject-2.0 pangocairo cairo; then
        die 'Missing development libraries. Try --deps on Arch, Debian or Ubuntu.'
    fi
    for candidate in clang /usr/lib/llvm-*/bin/clang; do
        version=$("$candidate" -dumpversion 2>/dev/null) || continue
        if [[ $version =~ ^([0-9]+) ]] && (( BASH_REMATCH[1] >= 19 )); then
            if [[ $candidate != clang ]]; then export PATH="${candidate%/*}:$PATH"; fi
            return
        fi
    done
    die 'Clang 19 or newer is required. Install it and run the installer again.'
}

install_compiler() {
    local version=0.0.22
    local checksum=f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b
    compiler="$root/blood-$version"
    if [[ ! -d $compiler ]]; then
        printf 'Downloading Blood %s for x-cast...\n' "$version"
        download "https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-linux-x86_64.tar.gz" "$work/blood.tar.gz"
        (cd "$work" && printf '%s  blood.tar.gz\n' "$checksum" | sha256sum -c -)
        mkdir "$stage/compiler"
        bsdtar -xzf "$work/blood.tar.gz" -C "$stage/compiler"
        "$stage/compiler/blood" --version
        mv -T "$stage/compiler" "$compiler"
    fi
    export PATH="$compiler:$PATH"
}

main() {
    local i3=false deps=false replace=false plugin='' old='' digest release
    while (($#)); do
        case $1 in
            --i3) i3=true ;;
            --deps) deps=true ;;
            --replace-link) replace=true ;;
            --plugin)
                [[ ${2:-} == https://github.com/* ]] || die 'Expected --plugin https://github.com/...'
                plugin=$2
                shift ;;
            -h|--help)
                printf '%s\n' 'Usage: bash install.sh [--deps] [--i3] [--plugin GITHUB_URL] [--replace-link]' \
                    '  --deps          Install build dependencies via sudo pacman or apt-get' \
                    '  --i3            Back up the i3 config and bind Mod+d' \
                    '  --plugin URL    Convert and install a supported extension after setup' \
                    '  --replace-link  Replace a symlink to an existing checkout'
                return ;;
            *) die "Unknown option $1. Use --help for usage." ;;
        esac
        shift
    done

    [[ $(uname -sm) == 'Linux x86_64' ]] || die 'Requires x86-64 Linux.'
    if [[ -r /proc/cpuinfo ]] && ! grep -qw avx2 /proc/cpuinfo; then
        die 'The Blood compiler requires an x86-64 CPU with AVX2.'
    fi
    [[ ${HOME:-} == /* ]] || die 'Set HOME to an absolute path.'
    local bin="$HOME/.local/bin/x-cast"
    root="$HOME/.local/opt/x-cast"
    if [[ -L $bin ]]; then
        old=$(readlink -- "$bin")
        if [[ $old != "$root"/release-*/xcast && $replace != true ]]; then
            die "$bin points to $old. Use --replace-link to switch to this installation."
        fi
    elif [[ -e $bin ]]; then
        die "Refusing to overwrite $bin. Move it aside first."
    fi
    # Keep package manager prompts separate from the piped installer.
    if $deps; then install_packages </dev/tty; fi
    check_dependencies
    umask 077
    mkdir -p -- "$root" "${bin%/*}"
    work='' stage=''
    trap cleanup EXIT
    work=$(mktemp -d /tmp/x-cast-build.XXXXXXXX)
    stage=$(mktemp -d "$root/.install.XXXXXXXX")
    printf 'Downloading x-cast from GitHub...\n'
    download https://codeload.github.com/ll931217/x-cast/tar.gz/refs/heads/main "$work/source.tar.gz"
    digest=$(sha256sum "$work/source.tar.gz")
    release="$root/release-${digest%% *}"
    install_compiler
    if [[ ! -d $release ]]; then
        mkdir "$work/source"
        bsdtar -xzf "$work/source.tar.gz" -C "$work/source" --strip-components 1
        printf 'Building x-cast...\n'
        make -s -C "$work/source" bundle
        mv "$work/source/.blood/native/bundle" "$stage/app"
        ln -s "$compiler" "$stage/app/lib/blood"
        "$stage/app/xcast" --help >/dev/null
        mv -T "$stage/app" "$release"
    fi
    "$release/xcast" --help >/dev/null
    if [[ -n $old ]]; then
        [[ -L $bin && $(readlink -- "$bin") == "$old" ]] || die "$bin changed during installation."
        ln -sfnT -- "$release/xcast" "$bin"
    else
        ln -sT -- "$release/xcast" "$bin"
    fi
    printf 'Installed %s\n' "$bin"
    if [[ -n $old && $old != "$release/xcast" ]]; then
        printf 'To restart a running host, run: %q quit\n' "$bin"
    fi
    printf 'To open the launcher, run: %q show\n' "$bin"
    if $i3; then "$bin" setup i3; fi
    if [[ -n $plugin ]]; then "$bin" plugin install "$plugin"; fi
}

main "$@"
