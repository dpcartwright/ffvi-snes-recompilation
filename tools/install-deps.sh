#!/usr/bin/env bash
# install-deps.sh - install the host libraries the recompiler build needs.
#
# The package list below is the set that made `cmake` configure succeed on a
# clean Debian/Ubuntu user-space for this recompiler, iterated against
# configure failures until each missing header was resolved (the screen-saver
# and XTEST headers are the pair SDL's own configure step demands). It is a
# starting point, not a survey of what might be needed; on a different distro
# or release a name may differ. The script detects apt/dnf/pacman and uses the
# right names.
#
# Nothing in this script builds anything, touches the repository, or copies a
# ROM. It only installs distribution packages. Re-running it is safe: apt/dnf/
# pacman are idempotent and it reports what it's about to install first.
#
# Usage:
#   bash tools/install-deps.sh                    # root, or sudo/doas, or fail visibly
#   SUDO=doas bash tools/install-deps.sh         # use doas
#   SUDO=off bash tools/install-deps.sh          # no elevation tool: run the install commands bare, you must already be root, else they fail
#   INSTALL_EXTRA="libfoo-dev" bash tools/install-deps.sh   # append extra packages
set -euo pipefail

SUDO="${SUDO-auto}"
PKG_ADD="${INSTALL_EXTRA:-}"

PM=""
if   command -v apt-get >/dev/null 2>&1; then PM=apt
elif command -v dnf    >/dev/null 2>&1; then PM=dnf
elif command -v pacman >/dev/null 2>&1; then PM=pacman
else
	cat >&2 <<'EOF'
install-deps: no supported package manager (apt-get, dnf, pacman) found.

This recompiler needs a C/C++11 compiler, CMake >= 3.24, Python 3, git, unzip,
curl, autotools, a Rust toolchain (cargo builds the framework's analyzer during
regen.sh), and the X11 / Wayland / OpenGL / audio development headers the
framework's SDL build checks for at configure time. If you are on macOS or
Windows, install those through Homebrew or MSYS2 respectively.
EOF
	exit 1
fi

need_root() {
	[ "$(id -u)" -eq 0 ] && return 0
	[ "$SUDO" = "off" ] && return 1
	[ -n "$SUDO" ] && command -v "$SUDO" >/dev/null 2>&1
}

as_root() {
	if [ "$(id -u)" -eq 0 ] || [ "$SUDO" = "off" ]; then
		"$@"
	else
		"$SUDO" "$@"
	fi
}

case "$PM" in
apt)   base=(build-essential cmake make git python3 ccache pkg-config unzip zip curl autoconf automake libtool) ;;
dnf)   base=(make cmake git python3 ccache pkgconfig unzip zip curl autoconf automake libtool) ;;
pacman) base=(make cmake git python ccache pkgconf unzip zip curl autoconf automake gettext) ;;
esac

# The framework's native analyzer is a Rust crate built on demand by
# tools/build_native_analyzer.py, which requires cargo; the binary is not
# shipped, and that script also accepts a prebuilt
# target/release/snesrecomp-analyze in place of building it.
case "$PM" in
apt)   rustpkgs=(rustc cargo) ;;
dnf)   rustpkgs=(rust cargo) ;;
pacman) rustpkgs=(rust) ;;
esac

case "$PM" in
apt)
	x11=(libx11-dev libxext-dev libxrandr-dev libxcursor-dev libxi-dev libxkbcommon-dev)
	graphics=(libegl-dev libgles-dev libgl-dev libdrm-dev)
	opengl=(libglvnd-dev libglx-dev libglx-mesa0 mesa-common-dev)
	wayland=(libwayland-dev wayland-protocols libdecor-0-dev)
	audio=(libasound2-dev libpulse-dev libjack-dev libpipewire-0.3-dev libsndio-dev)
	;;
dnf)
	x11=(libX11-devel libXext-devel libXrandr-devel libXcursor-devel libXi-devel libXfixes-devel xcb-util-devel libXrender-devel libXft-devel)
	graphics=(mesa-libEGL-devel mesa-libGLES-devel mesa-libGL-devel mesa-libgbm-devel libdrm-devel kernel-headers)
	opengl=()
	wayland=(wayland-devel wayland-protocols-devel)
	audio=(alsa-lib-devel pulseaudio-libs-devel pipewire-devel)
	;;
pacman)
	x11=(libx11 libxext libxrandr libxcursor libxi libxkbcommon)
	graphics=(libgl libegl vulkan-icd-loader libdrm)
	wayland=(wayland wayland-protocols libdecor)
	audio=(alsa-lib pulseaudio pipewire sndio)
	opengl=()
	;;
esac

all=("${base[@]}" "${rustpkgs[@]}" "${x11[@]}" "${graphics[@]}" "${opengl[@]}" "${wayland[@]}" "${audio[@]}")
# Optional but usually present: SDL2 (for tools/tests, the SDL2 backend) and the
# screen-saver/XTEST headers (SDL's own configure step demands them). These may
# already be installed.
case "$PM" in
apt) all+=(libsdl2-dev libxss-dev libxinerama-dev) ;;
dnf) all+=(SDL2-devel libXinerama-devel) ;;
pacman) all+=(sdl2 libxinerama) ;;
esac
if [ -n "$PKG_ADD" ]; then
	read -r -a extra <<<"$PKG_ADD"
	all+=("${extra[@]}")
fi

printf 'install-deps: detected %s; %d packages to install:\n' "$PM" "${#all[@]}"
printf '  %s\n' "${all[@]}"

if ! need_root; then
	cat >&2 <<EOF

install-deps: not root and no sudo/doas available — cannot install.
install-deps: rerun as root, or set SUDO=doas / your tool.
install-deps: You can also install the list above by hand and build from source;
install-deps: see BUILDING.md for the full list and the 3-step build.
EOF
	# Never fall through and attempt to install without root.
	exit 1
fi

# Idempotent by construction for apt/dnf/pacman; install anyway to catch
# partially installed packages.
if [ "$PM" = apt ]; then
	[ "${#all[@]}" -eq 0 ] && exit 0
	as_root apt-get install -y -- "${all[@]}" 2>/dev/null || {
		as_root apt-get install -y -- "${all[@]}"  # try again with deps
	}
elif [ "$PM" = dnf ]; then
	as_root dnf install -y -- "${all[@]}"
else
	# pacman -S --needed is already idempotent.
	as_root pacman -S --needed --noconfirm -- "${all[@]}"
fi

echo
echo "install-deps: done. Next step: bash port/tools/regen.sh --rom /path/to/your.rom"
echo "install-deps: (or see BUILDING.md for the full 3-step build)."
