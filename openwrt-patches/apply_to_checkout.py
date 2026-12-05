#!/usr/bin/env python3
"""Apply the GL-XE3000 port's patches to a fresh OpenWrt checkout.

The two mediatek-filogic patches modify the OpenWrt tree itself (the device
DTS and the filogic kernel config), not the kernel source.  They must NOT be
copied into target/linux/mediatek/patches-6.18/: that directory is applied to
the kernel tree, where these paths do not exist and the build dies at kernel
prepare with "No file to patch".  This script applies them to the checkout
with patch -p1 and installs the lua-cjson sentinel patch into the packages
feed's lua-cjson package and the netifd vlan patch into the netifd package.

Every step is idempotent: it is skipped when its marker is already present.

usage: apply_to_checkout.py <openwrt-checkout>

Run it after ./scripts/feeds update -a && ./scripts/feeds install -a so the
feed packages exist.
"""

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

DTSI = "target/linux/mediatek/dts/mt7981a-glinet-gl-x3000-xe3000-common.dtsi"
DTSI_MARKER = "pcie_port_pm=off pci=noaer"
DTSI_PATCH = HERE / "mediatek-filogic/971-disable-pcie-port-pm-for-xe3000-rm520n.patch"

KCONFIG = "target/linux/mediatek/filogic/config-6.18"
KCONFIG_MARKER = "CONFIG_AF_KCM=y"
KCONFIG_PATCH = HERE / "mediatek-filogic/972-enable-af-kcm-for-ovpn-dco.patch"

NETIFD_PATCH = HERE / "netifd/100-vlan-tolerate-driver-created-netdev.patch"
NETIFD_DIR = "package/network/config/netifd/patches"

CJSON_PATCH = HERE / "lua-cjson/950-gl-empty-array.patch"
CJSON_MARKER = "empty_array"


def apply_patch(checkout, patch, label):
    result = subprocess.run(
        ["patch", "-p1", "--forward", "-i", str(patch)],
        cwd=checkout, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"ERROR: {label}: patch failed:\n{result.stdout}{result.stderr}")
    print(f"applied {label}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    checkout = Path(sys.argv[1]).resolve()
    if not (checkout / "target/linux/mediatek").is_dir():
        sys.exit(f"ERROR: {checkout} does not look like an OpenWrt checkout")

    # 1. PCIe port PM off (RM520N-GL reset loop) - OpenWrt-tree DTS edit.
    dtsi = checkout / DTSI
    if DTSI_MARKER in dtsi.read_text():
        print(f"skip   {DTSI_PATCH.name} (already applied)")
    else:
        apply_patch(checkout, DTSI_PATCH, DTSI_PATCH.name)

    # 2. AF_KCM for OVPN-DCO - OpenWrt-tree kernel config edit.
    cfg = checkout / KCONFIG
    if KCONFIG_MARKER in cfg.read_text():
        print(f"skip   {KCONFIG_PATCH.name} (already applied)")
    else:
        apply_patch(checkout, KCONFIG_PATCH, KCONFIG_PATCH.name)

    # 3. lua-cjson empty-array sentinel - feed package patch.  The package
    #    lives under lang/lua on current trees, utils/ on older ones.  The
    #    950- prefix sorts it after the package's own patches, matching the
    #    layout that has been building since 2026.
    pkg = None
    for cand in (checkout / "feeds/packages/lang/lua/lua-cjson",
                 checkout / "feeds/packages/utils/lua-cjson"):
        if cand.is_dir():
            pkg = cand
            break
    if pkg is None:
        sys.exit("ERROR: lua-cjson not found in feeds/packages - run "
                 "./scripts/feeds update -a && ./scripts/feeds install -a first")
    existing = [p for p in sorted((pkg / "patches").glob("*.patch"))
                if CJSON_MARKER in p.read_text()]
    if existing:
        print(f"skip   {CJSON_PATCH.name} (already installed as "
              f"{existing[0].name})")
    else:
        target = pkg / "patches" / CJSON_PATCH.name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(CJSON_PATCH, target)
        print(f"installed {CJSON_PATCH.name} -> {target.relative_to(checkout)}")

    # 4. netifd: a driver-created QMAP netdev (rmnet_mhi0.1) is looked up as a
    #    legacy VLAN of rmnet_mhi0.  Since 2026.11 netifd fails the claim when
    #    the 8021q add is refused; accept the netdev if it already exists.
    ndir = checkout / NETIFD_DIR
    target = ndir / NETIFD_PATCH.name
    if target.exists():
        print(f"skip   {NETIFD_PATCH.name} (already installed)")
    else:
        ndir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(NETIFD_PATCH, target)
        print(f"installed {NETIFD_PATCH.name} -> {target.relative_to(checkout)}")


if __name__ == "__main__":
    main()
