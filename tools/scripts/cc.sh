#!/usr/bin/env bash
# Compile one C file with native PSX GCC 2.7.2 → maspsx → mipsel-none-elf-as → .o.
# Usage: cc.sh <input.c> <output.o> [extra cflags...]
#
# Pipeline: PSYQ-compatible cpp handles -I/-D, then native old-gcc PSX cc1
# compiles preprocessed C, then maspsx wraps the asm output, then GNU as
# produces the .o.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

IN="$1"
OUT="$2"
shift 2

# tools/scripts/setup_stock_cc1.sh installs the matching cpp next to cc1.
CPP="${PE_CPP:-$ROOT/tools/old-gcc/cpp}"
# Default cc1: native old-gcc 2.7.2-psx; install it with
# tools/scripts/setup_stock_cc1.sh if missing.
CC1="${PE_CC1:-$ROOT/tools/scripts/cc1_stock272psx.sh}"
# Per-file compiler override: `/* GCC_VERSION: 2.8.1 */` selects the stock
# gcc-2.8.1 cc1 (fills return delay slots the SN toolchain filled; 2.7.2 does not).
if [ -z "${PE_CC1:-}" ] && grep -q 'GCC_VERSION:.*2\.8\.1' "$IN"; then
    CC1="$ROOT/tools/scripts/cc1_stock281psx.sh"
fi
MASPSX=("$ROOT/.venv/bin/python" "$ROOT/tools/maspsx/maspsx.py")
# Default ASPSX 2.70: every unit compiles the same under it except the ones
# that say `ASPSX_VERSION: 2.56` (docs/COMPILATION_FLAGS.md).
MASPSX_ASPSX_VERSION="${PE_MASPSX_ASPSX_VERSION:-2.70}"
if [ -z "${PE_MASPSX_ASPSX_VERSION:-}" ]; then
    SOURCE_ASPSX_VERSION=$(sed -n 's/.*ASPSX_VERSION:[[:space:]]*\([0-9][0-9.]*\).*/\1/p' "$IN" | head -1)
    if [ -n "$SOURCE_ASPSX_VERSION" ]; then
        MASPSX_ASPSX_VERSION="$SOURCE_ASPSX_VERSION"
    fi
fi
AS=$(command -v mipsel-none-elf-as)
INCLUDE="$ROOT/sdk/psyq-4.0/PSX/INCLUDE"

CPP_FLAGS="-undef -D__GNUC__=2 -D__OPTIMIZE__ -Dmips -D__mips__ -D__LITTLE_ENDIAN__ -I$INCLUDE -I$ROOT/include -I$ROOT/tools/m2c $*"
# The JP target compiles the same sources with VERSION_JP defined.
if [ "${PE_VERSION:-USA}" = JP ]; then CPP_FLAGS="$CPP_FLAGS -DVERSION_JP"; fi
CC1_FLAGS="-w -O2 -G0 -funsigned-char -mips1 -mcpu=3000"
CC1_FLAGS="$CC1_FLAGS ${PE_CC1_EXTRA_FLAGS:-}"
AS_G_FLAG="-G0"
# Keep compiler address-lowering and assembler small-data thresholds separate.
# Read the complete number: prefix matching silently treated -G16 as -G1.
SOURCE_CC1_G=$(sed -nE 's/.*CC1_FLAGS:.*-G([0-9]+).*/\1/p' "$IN" | head -1)
SOURCE_AS_G=$(sed -nE 's/.*MASPSX_FLAGS:.*-G([0-9]+).*/\1/p' "$IN" | head -1)
if [ -n "$SOURCE_CC1_G" ]; then
    CC1_FLAGS="${CC1_FLAGS/-G0/-G$SOURCE_CC1_G}"
fi
if [ -n "$SOURCE_AS_G" ]; then
    AS_G_FLAG="-G$SOURCE_AS_G"
fi
if grep -q 'CC1_FLAGS:.*-O1' "$IN"; then
    CC1_FLAGS="${CC1_FLAGS/-O2/-O1}"
elif grep -q 'CC1_FLAGS:.*-O3' "$IN"; then
    CC1_FLAGS="${CC1_FLAGS/-O2/-O3}"
fi
# Explicit register reservations are matching debt, scoped to one TU.
for fixed_register in 10 11 15 20 21 22 23 24 25; do
    if grep -qE "CC1_FLAGS:.*-ffixed-${fixed_register}([^0-9]|$)" "$IN"; then
        CC1_FLAGS="$CC1_FLAGS -ffixed-$fixed_register"
    fi
done
if grep -q 'CC1_FLAGS:.*-mdebuga' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -mdebuga"
fi
if grep -q 'CC1_FLAGS:.*-g3' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -g3"
fi
if grep -qE 'CC1_FLAGS:.*-fno-schedule-insns([^2]|$)' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-schedule-insns"
fi
if grep -q 'CC1_FLAGS:.*-fno-schedule-insns2' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-schedule-insns2"
fi
if grep -q 'CC1_FLAGS:.*-fno-delayed-branch' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-delayed-branch"
fi
if grep -q 'CC1_FLAGS:.*-fno-strength-reduce' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-strength-reduce"
fi
if grep -q 'CC1_FLAGS:.*-fno-force-mem' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-force-mem"
fi
if grep -q 'CC1_FLAGS:.*-mno-split-addresses' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -mno-split-addresses"
fi
if grep -q 'CC1_FLAGS:.*-fno-expensive-optimizations' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-expensive-optimizations"
fi
if grep -q 'CC1_FLAGS:.*-fcall-used-\$1' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS "'-fcall-used-$1'
fi
if grep -q 'CC1_FLAGS:.*-fno-gcse' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-gcse"
fi
if grep -q 'CC1_FLAGS:.*-fno-cse-follow-jumps' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-cse-follow-jumps"
fi
if grep -q 'CC1_FLAGS:.*-fno-cse-skip-blocks' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-cse-skip-blocks"
fi
if grep -q 'CC1_FLAGS:.*-fno-rerun-cse-after-loop' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-rerun-cse-after-loop"
fi
if grep -q 'CC1_FLAGS:.*-fno-thread-jumps' "$IN"; then
    CC1_FLAGS="$CC1_FLAGS -fno-thread-jumps"
fi

BACKEND=maspsx
if grep -q 'GAS_VERSION:.*2\.8\.1' "$IN"; then
    BACKEND=gas-2.8.1
elif grep -q 'GAS_VERSION:.*2\.7' "$IN"; then
    BACKEND=gas-2.7
elif grep -q 'ASSEMBLER: GNU' "$IN"; then
    BACKEND=gnu-as
fi

MASPSX_EXTRA=()
if grep -q 'MASPSX_FLAGS:.*--dont-expand-li' "$IN"; then
    MASPSX_EXTRA+=(--dont-expand-li)
fi
# Divisions get ASPSX's divide checks unless the unit opts out with
# `MASPSX_FLAGS: --no-expand-div` (MASPSX itself has no negative option).
if ! grep -q 'MASPSX_FLAGS:.*--no-expand-div' "$IN"; then
    MASPSX_EXTRA+=(--expand-div)
fi
if grep -q 'MASPSX_FLAGS:.*--use-comm-section' "$IN"; then
    MASPSX_EXTRA+=(--use-comm-section)
fi
# Some retail units use GP-relative loads but absolute address-taking. Preserve
# MASPSX's stock forced-G0 assembler mode for those units: COMMON metadata still
# drives MASPSX's explicit GP loads, while GNU as leaves `la` absolute.
if [[ "$AS_G_FLAG" != "-G0" ]] && ! grep -q 'MASPSX_FORCE_G0:[[:space:]]*1' "$IN"; then
    MASPSX_EXTRA+=(--dont-force-G0)
fi

# `PE_CC_PRINT_FLAGS=1 cc.sh <input.c> -` prints the resolved per-file
# settings and compiles nothing (tools/reorg/flag_audit.py reads this).
if [ -n "${PE_CC_PRINT_FLAGS:-}" ]; then
    echo "cc1: $(basename "$CC1")"
    echo "cc1_flags: $CC1_FLAGS"
    echo "backend: $BACKEND"
    echo "as_g: $AS_G_FLAG"
    if [ "$BACKEND" = maspsx ]; then
        echo "aspsx_version: $MASPSX_ASPSX_VERSION"
        echo "maspsx_flags: ${MASPSX_EXTRA[*]+"${MASPSX_EXTRA[*]}"}"
    fi
    exit 0
fi

mkdir -p "$(dirname "$OUT")"

TMP_I=$(mktemp -t pe1-cc.XXXXXX.i)
TMP_S=$(mktemp -t pe1-cc.XXXXXX.s)
TMP_D=$(mktemp -t pe1-cc.XXXXXX.d)
TMP_GAS=$(mktemp -t pe1-cc.XXXXXX.gas.s)
trap 'rm -f "$TMP_I" "$TMP_S" "$TMP_D" "$TMP_GAS"' EXIT

# This old cpp predates -MF/-MT, but supports -M. Rewrite its generated object
# target to the real build path and publish the dependency file atomically.
"$CPP" $CPP_FLAGS -M "$IN" | sed "1s|^[^:]*:|$OUT:|" > "$TMP_D"
"$CPP" $CPP_FLAGS "$IN" -o "$TMP_I"
"$CC1" $CC1_FLAGS "$TMP_I" -o "$TMP_S"

if [ "$BACKEND" = gas-2.8.1 ]; then
    GAS281="${PE_GAS281_DIR:-$ROOT/tools/gas-2.8.1}/as"
    [ -x "$GAS281" ] || "$ROOT/tools/scripts/setup_gas281.sh" >&2
    "$GAS281" -EL "$AS_G_FLAG" -mips1 -mcpu=r3000 -o "$OUT" "$TMP_S"
    mv "$TMP_D" "$OUT.d"
    exit 0
fi

if [ "$BACKEND" = gas-2.7 ]; then
    GAS27="${PE_GAS27_DIR:-$ROOT/tools/gas-2.7}/as"
    [ -x "$GAS27" ] || "$ROOT/tools/scripts/setup_gas27.sh" >&2
    "$GAS27" -EL "$AS_G_FLAG" -mips1 -mcpu=r3000 -o "$OUT" "$TMP_S"
    mv "$TMP_D" "$OUT.d"
    exit 0
fi

if [ "$BACKEND" = gnu-as ]; then
    cat > "$TMP_GAS" <<'EOF'
.macro move destination, source
    addu \destination, \source, $zero
.endm
EOF
    "$AS" -EL "$AS_G_FLAG" -march=r3000 -mtune=r3000 -no-pad-sections \
        -I "$ROOT" -I "$ROOT/include" -I "$ROOT/asm/USA/main" -I "$ROOT/asm/USA/overlays" \
        -o "$OUT" "$TMP_GAS" "$TMP_S"
    mv "$TMP_D" "$OUT.d"
    exit 0
fi

"${MASPSX[@]}" --aspsx-version="$MASPSX_ASPSX_VERSION" \
        ${MASPSX_EXTRA[@]+"${MASPSX_EXTRA[@]}"} \
        --gnu-as-path="$AS" \
        --run-assembler \
        -EL "$AS_G_FLAG" -march=r3000 -mtune=r3000 -no-pad-sections \
        -I "$ROOT" -I "$ROOT/include" -I "$ROOT/asm/USA/main" -I "$ROOT/asm/USA/overlays" \
        -o "$OUT" \
        < "$TMP_S"

mv "$TMP_D" "$OUT.d"
