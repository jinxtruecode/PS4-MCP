#!/bin/bash
# build.sh <pkg_path_no_console> <nome> <reservado> <zero> <out> [reinstall] [uninstall_tid] [launch_tid]
# Compiles the payload with an embedded mode:
#   PKG_PATH filled             -> install mode (BGFT ByStorage; reinstall uninstalls first)
#   empty PKG_PATH + uninstall  -> uninstall-only mode (official API)
#   launch_tid filled           -> launch mode (sceSystemServiceLaunchApp)
# No yasm/nasm needed: syscalls converted to GAS.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PKG_PATH="$1"
NAME="$2"
TID_ARG="$3"
SIZE="$4"
OUT="$5"
REINSTALL="${6:-}"
UNINSTALL_TID="${7:-}"
LAUNCH_TID="${8:-}"
KILL="${9:-}"
PROGRESS="${10:-}"
PROBE="${11:-}"

# 1) lib estatica (crt .text.startup + stubs de syscall GAS + dlopen)
cd "$DIR/lib"
as --64 -o crt.o crt.s
as --64 -o syscalls.o syscalls.s
gcc -c -isystem ../freebsd-headers -nostdinc -fno-stack-protector dl.c -o dl.o -fPIE -ffreestanding
ld -r crt.o dl.o syscalls.o -o lib.a

# 2) final payload (ELF: format accepted by the GoldHEN payloader)
cd "$DIR"
extra=()
if [ -n "$PKG_PATH" ]; then
	extra+=(-DPKG_INSTALL_PATH="\"$PKG_PATH\"")
fi
if [ -n "$TID_ARG" ]; then
	extra+=(-DPKG_TID="\"$TID_ARG\"")
fi
if [ "$REINSTALL" = "reinstall" ]; then
	extra+=(-DPKG_REINSTALL)
fi
if [ -n "$UNINSTALL_TID" ] && [ -z "$PKG_PATH" ]; then
	extra+=(-DPKG_UNINSTALL_TID="\"$UNINSTALL_TID\"")
fi
if [ -n "$LAUNCH_TID" ]; then
	extra+=(-DPKG_LAUNCH_TID="\"$LAUNCH_TID\"")
fi
if [ "$KILL" = "kill" ]; then
	extra+=(-DPKG_KILL)
fi
if [ "$PROGRESS" = "progress" ]; then
	extra+=(-DPKG_PROGRESS)
fi
if [ "$PROBE" = "probe" ]; then
	extra+=(-DPKG_PROBE_LAUNCH)
fi
# Round 2b-prep: LncUtil relative offsets via env (derived on the server
# in server._lncutil_rel_offsets). Validates hex format before becoming a
# define; without env, nothing changes (previous behavior byte-for-byte).
_lnc_off() {
	if [[ "$2" =~ ^0x[0-9a-fA-F]+$ ]]; then
		extra+=(-D"$1=$2")
	fi
}
_lnc_off MCP_LNC_INIT_OFF "${MCP_LNC_INIT_OFF:-}"
_lnc_off MCP_LNC_LAUNCH_OFF "${MCP_LNC_LAUNCH_OFF:-}"
_lnc_off MCP_LNC_FOCUS_OFF "${MCP_LNC_FOCUS_OFF:-}"
_lnc_off MCP_LNC_START_OFF "${MCP_LNC_START_OFF:-}"
_lnc_off MCP_LNC_SETCTRL_OFF "${MCP_LNC_SETCTRL_OFF:-}"
_lnc_off MCP_LNC_SETPERM_OFF "${MCP_LNC_SETPERM_OFF:-}"
_lnc_off MCP_LNC_KILLAPP_OFF "${MCP_LNC_KILLAPP_OFF:-}"

gcc -g -mcmodel=small -isystem freebsd-headers -I ps4-libjbc -nostdinc -nostdlib \
	-fno-stack-protector -static lib/lib.a dpi_install.c ps4-libjbc/*.c \
	-Wl,-gc-sections -o "$OUT" -fPIE -ffreestanding \
	"${extra[@]}"

echo "payload gerado: $OUT ($(stat -c%s "$OUT") bytes)"
