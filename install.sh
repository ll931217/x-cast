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
    if [[ -n $stage ]]; then
        # Blood ships read-only standard library directories.
        chmod -R u+w -- "$stage" 2>/dev/null || :
        rm -rf -- "$stage"
    fi
}

install_packages() {
    local -a packages
    if command -v pacman >/dev/null; then
        packages=(pacman -S --needed curl tar gzip wayland libxcb libxkbcommon
            freetype2 harfbuzz fontconfig glib2 pango cairo vulkan-icd-loader
            xdotool noto-fonts-emoji xdg-utils libnotify wl-clipboard)
    elif command -v apt-get >/dev/null; then
        packages=(apt-get install curl tar gzip libwayland-client0 libxcb1
            libxcb-randr0 libxcb-xfixes0 libxkbcommon0 libfreetype6 libharfbuzz0b
            libfontconfig1 libpango-1.0-0 libpangocairo-1.0-0 libcairo2 libvulkan1
            xdotool fonts-noto-color-emoji xdg-utils libnotify-bin libglib2.0-bin wl-clipboard)
    else
        die 'Install the packages listed in the README and rerun without --deps.'
    fi
    if $with_compiler; then packages+=(clang); fi
    printf 'System packages: sudo %s\n' "${packages[*]}"
    sudo "${packages[@]}"
}

check_dependencies() {
    local tool
    for tool in curl tar gzip sha256sum; do
        command -v "$tool" >/dev/null || die "Missing $tool. Try --deps on Arch, Debian or Ubuntu."
    done
    if $with_compiler && ! command -v clang >/dev/null; then
        die 'Plugin compilation requires Clang. Install clang or use --deps.'
    fi
}

install_compiler() {
    local version=0.0.22
    local checksum=f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b
    local compiler="$root/blood-$version"
    if [[ ! -d $compiler ]]; then
        if ! $with_compiler; then return; fi
        printf 'Downloading Blood %s for plugins...\n' "$version"
        download "https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-linux-x86_64.tar.gz" "$stage/blood.tar.gz"
        (cd "$stage" && printf '%s  blood.tar.gz\n' "$checksum" | sha256sum -c -)
        mkdir "$stage/compiler"
        tar -xzf "$stage/blood.tar.gz" -C "$stage/compiler"
        "$stage/compiler/blood" --version
        mv -T "$stage/compiler" "$compiler"
    fi
    ln -sfnT -- "$compiler" "$release/lib/blood"
}

check_release() {
    "$1/xcast" --help >/dev/null || die 'Cannot run x-cast. Check runtime libraries or try --deps.'
    # Older releases include the UI in xcast itself.
    if [[ -e $1/xcast-host ]]; then
        "$1/xcast-host" --help >/dev/null || die 'Cannot run the x-cast host. Check runtime libraries or try --deps.'
    fi
}

install_release() {
    local base=https://github.com/ll931217/x-cast/releases/latest/download
    local archive=x-cast-linux-x86_64.tar.gz digest filename
    printf 'Checking the latest x-cast release...\n'
    download "$base/$archive.sha256" "$stage/checksum"
    read -r digest filename < "$stage/checksum" || die 'Cannot read release checksum.'
    [[ $digest =~ ^[a-f0-9]{64}$ && $filename == "$archive" ]] || die 'Invalid release checksum.'
    release="$root/release-$digest"
    if [[ ! -d $release ]]; then
        printf 'Downloading the prebuilt launcher...\n'
        download "$base/$archive" "$stage/$archive"
        (cd "$stage" && printf '%s  %s\n' "$digest" "$archive" | sha256sum -c -)
        mkdir "$stage/app"
        tar -xzf "$stage/$archive" -C "$stage/app"
        check_release "$stage/app"
        mv -T "$stage/app" "$release"
    else
        check_release "$release"
    fi
}

main() {
    local i3=false deps=false replace=false with_compiler=false plugin='' old='' release root
    while (($#)); do
        case $1 in
            --i3) i3=true ;;
            --deps) deps=true ;;
            --with-compiler) with_compiler=true ;;
            --replace-link) replace=true ;;
            --plugin)
                [[ ${2:-} == https://github.com/* ]] || die 'Expected --plugin https://github.com/...'
                with_compiler=true
                plugin=$2
                shift ;;
            -h|--help)
                printf '%s\n' 'Usage: bash install.sh [--deps] [--i3] [--with-compiler] [--plugin GITHUB_URL] [--replace-link]' \
                    '  --deps          Install runtime dependencies via sudo pacman or apt-get' \
                    '  --i3            Back up the i3 config and bind Mod+d' \
                    '  --with-compiler  Install Blood for building plugins' \
                    '  --plugin URL    Convert and install a supported extension after setup' \
                    '  --replace-link  Replace a symlink to an existing checkout'
                return ;;
            *) die "Unknown option $1. Use --help for usage." ;;
        esac
        shift
    done

    [[ $(uname -sm) == 'Linux x86_64' ]] || die 'Requires x86-64 Linux.'
    if [[ -r /proc/cpuinfo ]] && ! grep -qw avx2 /proc/cpuinfo; then
        die 'x-cast requires an x86-64 CPU with AVX2.'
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
    stage=''
    trap cleanup EXIT
    stage=$(mktemp -d "$root/.install.XXXXXXXX")
    install_release
    install_compiler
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
