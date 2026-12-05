# gl-xe3000-op25

GL.iNet GL-XE3000 backend packages, rebuilt to run on stock OpenWrt 25.x instead of GL's own SDK4 firmware.

The XE3000 normally ships with a customized OpenWrt build wired to GL's closed SDK4 stack: a SQLite-backed session daemon, a proprietary MediaTek wifi driver, a closed cellular management daemon, and so on. This repo replaces all of that with packages built against plain, mainline OpenWrt: hostapd/wpad-full instead of GL's wifi driver, mac80211/mt76, mwan3-nft (native nftables mwan3, vendored in `gl-feed/net/mwan3-nft`) for multi-WAN, Quectel's `pcie_mhi` driver + `quectel-CM` (the same QMI/QMAP stack GL ships) behind a `qcm` netifd proto for the modem, and a from-scratch `/rpc` + `/ws` backend that speaks the exact same wire protocol GL's own frontend expects.

GL's actual GUI (the compiled Vue.js frontend, package `gl-oui-www` in the original firmware) is **not** included here - that's GL's compiled output, not something to redistribute. Everything in this repo is what serves and drives that GUI, not the GUI itself. You have two ways to get the GUI onto a router running this port:

- Pull the files off your own router's official firmware (or GL's downloads page) and drop them in `/www` and `/usr/share/oui/menu.d` yourself, or
- back them up before you flash and restore them afterward through the browser - see [Flashing](#flashing) below.

## What's here

- **gl-oui-rpc** - the `/rpc` and `/ws` handlers, the session/login daemon, and most per-page backends (wifi, LAN/guest/IoT, native VLAN subnets, firewall, multi-WAN, system status, clients, scheduled tasks, DNS, IPv6, USB, tailscale, VPN client/server, and more)
- **gl-oui-runtime** - a small vanilla-JS file that keeps the Internet/Multi-WAN status cards live without needing a page refresh, plus a fallback restore page for getting the GL GUI back after flashing (both original code, not vendored from GL)
- **gl-cellular** - RM520N-GL modem management over its AT port (SIM/APN config, band locking, cell tower scanning, SMS), plus the `qcm` netifd proto and watchdog for the actual QMI/QMAP data connection
- **gl-mcu** - the onboard battery/MCU controller daemon (UART, JSON wire protocol with GL's byte-substitution framing)
- **gl-cloud** - GoodCloud client and Cloud/Account page backend: factory-identity authentication, MQTT over mutual TLS with the device certificate, the bind-URL flow, remote SSH/Web through `rtty`, and the `cloud`/`rtty` RPC objects
- **gl-hw-info** (kernel) - recreates GL's `/proc/gl-hw-info` identity files (MAC, DDNS id, serials, country, device certificate/key) from the XE3000 factory partition
- **gl-network-quality** - the 4.11 Network Quality page backend: a ubus daemon that probes the WAN gateway, internet target and DNS once a second, keeps the 30-minute reliability history, samples the active WAN counters, and drives the Cloudflare speedtest with the stock `curl` client
- **gl-repeater** - WiFi repeater/bridge mode uplink, using a STA interface + double-NAT so it also works against WPA2/3-Enterprise networks (eduroam and the like), which WDS-based repeating never does
- **openwrt-patches** - the handful of patches this needs, applied to a fresh checkout by `openwrt-patches/apply_to_checkout.py`: turning off PCIe port power management (stops a reset loop on this hardware), enabling AF_KCM for OVPN-DCO, and a small lua-cjson patch so an empty list serializes as `[]` instead of `{}`. The first two edit the OpenWrt tree itself, not the kernel source - they cannot live in `target/linux/mediatek/patches-*/`, see the script's docstring
- **build-config** - misc build-time package config (ksmbd, GoodCloud)
- **tools/backup-gl-ui.sh** - pulls the GL GUI files off a router that's still on stock firmware, so you can restore them after flashing

## Flashing

### Device ID mismatch - this is expected, not a sign something's wrong

GL.iNet's own firmware identifies this hardware as `glinet,xe3000-emmc`. Mainline OpenWrt's device profile for the same board is `glinet,gl-xe3000` - same hardware, just a different vendor/mainline naming convention (the X3000 has the identical mismatch: `glinet,x3000-emmc` vs `glinet,gl-x3000`). Because of that, going from GL's firmware straight to an OpenWrt sysupgrade image will fail its board-name check, and LuCI's web upload can't get around it at all.

To flash over SSH from GL's stock firmware, use the force flag:

```
sysupgrade -F -v -n /openwrt-mediatek-filogic-glinet_gl-xe3000-squashfs-sysupgrade.bin
```

You'll see `Device glinet,xe3000-emmc not supported by this image. Supported devices: glinet,gl-xe3000`, then `-F` overrides it. Use the **sysupgrade** image, not the factory one. `-n` skips trying to carry over GL's config, which uses a completely different schema anyway. If you'd rather avoid the board-name check entirely, GL's U-Boot also has a web recovery page (hold reset while powering on) that takes the same sysupgrade image with no check at all.

If your router's U-Boot is old enough to predate GL's official OpenWrt support for this board, update it to a current GL firmware release first - the mainline OpenWrt image assumes a reasonably current U-Boot.

Sources: [openwrt/openwrt PR #14142](https://github.com/openwrt/openwrt/pull/14142), [OpenWrt forum - GL-X3000 support thread](https://forum.openwrt.org/t/gl-inet-gl-x3000-spitz-ax-support/162143/87), [GL.iNet forum - OpenWrt on XE3000](https://forum.gl-inet.com/t/howto-openwrt-24-10-2-on-xe3000/60994)

### Trying it without building anything

1. While the router is still on GL's stock firmware, back up the GUI files:
   ```
   scp tools/backup-gl-ui.sh root@192.168.8.1:/tmp/
   ssh root@192.168.8.1 /tmp/backup-gl-ui.sh
   scp root@192.168.8.1:/tmp/gl-ui-backup.tar.gz .
   ```
2. Flash a build of this port using the force-flash steps above.
3. Visit the router's IP in a browser. Since the GL GUI isn't installed yet, you'll land on a plain "Restore GL UI" page instead - upload `gl-ui-backup.tar.gz` there and it unpacks itself into place. (This page only works before you've set an admin password - it's a one-time bootstrap step, not a standing feature.)

## Building from source

You'll need a real OpenWrt source checkout, not just the SDK - the kernel patches under `openwrt-patches/mediatek-filogic/` touch `target/linux`, which the SDK doesn't build.

1. Clone OpenWrt and check out a tree with GL-XE3000 device support (mainline picked this up as `glinet_gl-xe3000` in `target/linux/mediatek/image/filogic.mk`):
   ```
   git clone https://github.com/openwrt/openwrt.git
   cd openwrt
   ```
2. Point a feed at this repo's `gl-feed` directory:
   ```
   echo "src-link gl_feed /absolute/path/to/gl-xe3000-op25/gl-feed" >> feeds.conf.default
   ./scripts/feeds update -a
   ./scripts/feeds install -a
   ```
3. Apply the port's patches - one script covers all three:
   ```
   python3 openwrt-patches/apply_to_checkout.py /path/to/openwrt
   ```
   Run it after the feeds are installed (step 2). The two `mediatek-filogic` patches modify the OpenWrt tree itself (the device DTS and the filogic kernel config), not the kernel source - do **not** copy them into `target/linux/mediatek/patches-*/`: that directory is applied to the kernel tree, where the patch paths do not exist and the build dies at kernel prepare with "No file to patch". The script applies them with `patch -p1`, skips anything already applied, and installs the `lua-cjson` empty-array sentinel into the feed's lua-cjson package as `patches/950-gl-empty-array.patch` (`feeds/packages/lang/lua/lua-cjson` on current trees; older trees had it under `utils/`).
4. `make menuconfig` - Target System: MediaTek Ralink/Filogic, Subtarget: filogic, Target Profile: GL.iNet GL-XE3000. Under Network, select `gl-oui-rpc`, `gl-oui-runtime`, `gl-cellular`, `gl-mcu`, `gl-repeater`, `gl-cloud`, `kmod-gl-hw-info`, `rtty-openssl` and `lua-eco-mqtt`, plus `mwan3-nft` (not the official `mwan3`, which is iptables-based and conflicts with it) and `wpad-full` if they aren't already pulled in as dependencies.
5. `make -j$(nproc) V=s`

The resulting `*-sysupgrade.bin` under `bin/targets/mediatek/filogic/` is what you flash per the [Flashing](#flashing) section above.

## Status

Day-to-day this runs wifi, LAN/guest/IoT networks, native VLAN subnets (custom 802.1q trunk networks over the LAN port, plus WireGuard client tunnels with manually-entered peer configs), the firewall, multi-WAN failover, the cellular modem (LTE and 5G NSA), repeater mode, USB tethering, the battery/MCU controller, the 4.11 Network Quality, DNS, UPnP and Mesh pages, and a working GoodCloud client (bind URL, MQTT presence, remote SSH/Web). Multi-node EasyMesh onboarding is not verified yet. A few things are honestly stubbed rather than faked: eSIM, remote APN database updates, DPI-based per-app traffic stats, multi-node EasyMesh onboarding and remote node upgrade, cloud security scan, GoodCloud firmware-upgrade commands (deliberately rejected so the port cannot be replaced by a stock image), and OLED screen scheduling (this device has no screen).

Tested on a physical XE3000. Issues and pull requests welcome.

## GoodCloud

`gl-cloud` speaks the same protocol as the stock 4.11 client:

- Identity comes from the factory partition, exposed through `/proc/gl-hw-info`: WAN MAC, DDNS id, device serial and backup serial, country, and the device certificate/private key.
- Authentication is `GET /v2/device/auth` with an HMAC-SHA256 over `mac || ddns || timestamp || sha256(backup serial)`, keyed with the device serial. The answer is the MQTT broker address plus a cached `token`.
- MQTT runs over mutual TLS (port 28883) using the factory certificate; the registration payload is published to `/device/registration/<mac>`, and the attribute/command/event topics under `/sys/xe3000/4.11.0-op25/<mac>/` are served by the daemon.
- The Account page's **Get Started** flow returns the real GoodCloud bind URL. The first time this port runs, the local account fields are empty even if the device is still bound on the GoodCloud side; open that URL once, sign in, and GoodCloud sends the bind command that fills the username/bind time locally.
- Remote SSH and Web access are opened by GoodCloud through the upstream `rtty` client (`rtty-openssl`); the Cloud page's two switches are stored in `/etc/config/rtty`.
- GoodCloud's device record may still carry the version from the stock firmware that first bound the unit (for example `4.9.0`). The broker publishes requests under that recorded version, so the daemon subscribes with `/sys/+/+/<mac>/#` and replies on whichever prefix the request used. The router itself reports `4.11.0-op25` in the registration and in the `base` attribute; the device-list version is server-side and is refreshed by the bind/rebind flow, not by the local firmware string alone.
- The 4.11 Ethernet Port view renders the MAC cell only for WAN-mode ports. The backend (`cable.get_ports_config`) has always returned the LAN MAC; `tools/patch-ethernet-port-mac.sh` patches the installed GL view asset so LAN ports show it too. Re-apply it after replacing the UI assets.

Deliberate boundary: the daemon does **not** implement `ota` or any firmware-upgrade command. GoodCloud must never flash a GL stock image over this port. It also does not advertise the modem or DPI feature tabs, because those upstream RPC contracts do not match this port's `gl-cellular`/DPI implementation.

The kernel module writes no board-specific constants beyond the XE3000 factory layout (documented in `gl-feed/kernel/gl-hw-info/files/gl-hw-info.init`); model, WAN/LAN names and firmware type are read from `/etc/board.json`, UCI and `/etc/firmware_type` at boot.

## Cellular data path

The RM520N-GL's data plane runs over PCIe through Quectel's out-of-tree `pcie_mhi` driver (`gl-feed/kernel/pcie_mhi`, V1.3.8) and `quectel-CM` (`gl-feed/net/quectel-cm`, QConnectManager V1.6.8), driven by the `qcm` netifd proto shipped in `gl-cellular`. This is the same stack GL's stock firmware uses. The mainline MHI/MBIM stack was removed: under sustained load it left the modem "connected" with an address while passing no packets, recoverable only by a PCIe function reset. Do not install any `kmod-mhi-*` package alongside `kmod-pcie_mhi` - mainline `mhi-pci-generic` matches the same PCI ID and would race it for the device.

`network.wwan` uses `proto qcm`, control node `/dev/mhi_QMI0`, base netdev `rmnet_mhi0` (QMAP netdev `rmnet_mhi0.1`). The proto creates the dynamic `wwan_4` (dhcp) and `wwan_6` children that mwan3, the watchdog and the UI track. A router upgraded from an mbim-based build has `network.wwan` migrated in place on first boot.
