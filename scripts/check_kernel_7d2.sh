#!/bin/sh
set -eu

ROOT_DIR=$(pwd)
if [ ! -d "$ROOT_DIR/FLOW-CODE/bin" ] && [ -d "$ROOT_DIR/bin" ] && [ -d "$ROOT_DIR/compiler_fc" ]; then
  ROOT_DIR=$(dirname "$ROOT_DIR")
  cd "$ROOT_DIR"
fi
FC_DIR="$ROOT_DIR/FLOW-CODE"
BIN_FF="$FC_DIR/bin/flow_freestanding"
QEMU_BIN="${QEMU_BIN:-qemu-system-x86_64}"
if ! command -v "$QEMU_BIN" >/dev/null 2>&1 && [ -x "$HOME/.local/bin/qemu-system-x86_64" ]; then
  QEMU_BIN="$HOME/.local/bin/qemu-system-x86_64"
fi

TMP_DIR=$(mktemp -d /tmp/fc_kernel_7d2.XXXXXX)
trap 'rm -rf "$TMP_DIR"' EXIT

check_zero_syscalls() {
  python3 - "$1" <<'PY'
import sys
p = sys.argv[1]
d = open(p, "rb").read()
assert b"\x0f\x05" not in d[0x1000:], f"found Linux syscall opcode in {p}"
assert b"\x0f\x34" not in d[0x1000:], f"found sysenter opcode in {p}"
PY
}

boot_expect() {
  elf="$1"
  log="$2"
  shift 2
  timeout 5 "$QEMU_BIN" -kernel "$elf" -serial "file:$log" -display none -no-reboot -no-shutdown "$@" >/dev/null 2>&1 || true
}

# Build kernels
"$BIN_FF" "$FC_DIR/examples/kernel/kcap_test.flow" "$TMP_DIR/kcap.elf" >/dev/null
"$BIN_FF" "$FC_DIR/examples/kernel/pic_pit_test.flow" "$TMP_DIR/pic_pit.elf" >/dev/null
"$BIN_FF" "$FC_DIR/examples/kernel/pci_ring3_test.flow" "$TMP_DIR/pci_ring3.elf" >/dev/null
"$BIN_FF" "$FC_DIR/examples/kernel/preempt_drivers_test.flow" "$TMP_DIR/full_7d2.elf" >/dev/null

for elf in "$TMP_DIR/kcap.elf" "$TMP_DIR/pic_pit.elf" "$TMP_DIR/pci_ring3.elf" "$TMP_DIR/full_7d2.elf"; do
  check_zero_syscalls "$elf"
done

# Prepare valid and invalid ATA PIO raw disk images
python3 - "$TMP_DIR/disk_ok.img" "$TMP_DIR/disk_bad.img" <<'PY'
import sys
with open(sys.argv[1], "wb") as f:
    f.write(b"FLOWDISK" + b"\x00" * (65536 - 8))
with open(sys.argv[2], "wb") as f:
    f.write(b"BADMAGIC" + b"\x00" * (65536 - 8))
PY

boot_expect "$TMP_DIR/kcap.elf" "$TMP_DIR/kcap.log"
grep -q "^KERNEL_L5_OK$" "$TMP_DIR/kcap.log"

boot_expect "$TMP_DIR/pic_pit.elf" "$TMP_DIR/pic_pit.log"
grep -q "^PIC_OK$" "$TMP_DIR/pic_pit.log"
grep -q "^PIT_OK$" "$TMP_DIR/pic_pit.log"
grep -q "^KERNEL_HW_OK$" "$TMP_DIR/pic_pit.log"

boot_expect "$TMP_DIR/pci_ring3.elf" "$TMP_DIR/pci_ring3.log"
grep -q "^PCI_OK$" "$TMP_DIR/pci_ring3.log"
grep -q "^RING3_OK$" "$TMP_DIR/pci_ring3.log"
grep -q "^KERNEL_RING3_PCI_OK$" "$TMP_DIR/pci_ring3.log"

boot_expect "$TMP_DIR/full_7d2.elf" "$TMP_DIR/full_ok.log" -drive "format=raw,file=$TMP_DIR/disk_ok.img,if=ide,index=0"
for marker in FloworkOS IDT_OK PMM_OK PAGING_OK SCHED_OK KCAP_OK PIC_OK PIT_OK PCI_OK RING3_OK PREEMPT_OK PS2_OK RTC_OK ATA_OK KERNEL_7D2_COMPLETE_OK; do
  grep -q "^${marker}$" "$TMP_DIR/full_ok.log" || { echo "FAIL: missing $marker in full_ok.log"; cat "$TMP_DIR/full_ok.log"; exit 1; }
done

boot_expect "$TMP_DIR/full_7d2.elf" "$TMP_DIR/full_bad.log" -drive "format=raw,file=$TMP_DIR/disk_bad.img,if=ide,index=0"
grep -q "^ATA_FAIL$" "$TMP_DIR/full_bad.log" || { echo "FAIL: expected ATA_FAIL for BADMAGIC disk"; cat "$TMP_DIR/full_bad.log"; exit 1; }
if grep -q "^KERNEL_7D2_COMPLETE_OK$" "$TMP_DIR/full_bad.log"; then
  echo "FAIL: kernel unexpectedly passed with BADMAGIC disk"
  exit 1
fi

echo "KERNEL_7D2_QEMU=PASS (kcap, pic_pit, pci_ring3, full_13_stage_ok, ata_badmagic_rejected)"
