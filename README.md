# Scrcpy App Launcher

A small launcher that lists installable Android apps from a connected device and starts them via [`scrcpy`](https://github.com/Genymobile/scrcpy). Icons are extracted on-device by a Java helper and cached locally for faster subsequent loads.

## Quick test run on NixOS

```bash
NIXPKGS_ACCEPT_ANDROID_SDK_LICENSE=1 nix run github:c10udburst/scrcpy-app
```

this will build the app and run it in a temporary environment. You can also install it system-wide via NixOS configuration (see below).

## Installation on NixOS

```nix
# flake.nix
{
  description = "NixOS System Configuration";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";

    # 1. Add repository as a flake input
    scrcpy-app-src = {
      url = "github:c10udburst/scrcpy-app";
      inputs.nixpkgs.follows = "nixpkgs"; # Forces the app to use system's nixpkgs version
    };
  };

  outputs = { self, nixpkgs, scrcpy-app-src, ... }@inputs: {
    nixosConfigurations.myhostname = nixpkgs.lib.nixosSystem {
      system = "x86_64-linux";

      # 2. Pass inputs into your configuration modules
      specialArgs = { inherit inputs; };

      modules = [
        ./configuration.nix
      ];
    };
  };
}
```

```nix
# configuration.nix
# 1. Capture the inputs attribute at the top of the file
{ config, pkgs, inputs, ... }:

{
  # 2. Ensure unfree packages are allowed globally for the Android SDK dependency
  nixpkgs.config.allowUnfree = true;

  # 3. Add the package to your system environment
  environment.systemPackages = [
    # Extracts the default package built for your architecture
    inputs.scrcpy-app-src.packages.${pkgs.system}.default
  ];

  # Optional: Enable the ADB daemon system-wide if your app interacts with it
  programs.adb.enable = true;
}
```

## Cache

Cache and icons
- Icons and localized app labels are cached per-device under `/tmp/scrcpy-app-cache/<device-serial>/`.
- To clear the cache from the UI, open the `⋮` overflow menu next to the search bar and choose **Clear icon cache...**.
- From the command line you can run:

```bash
scrcpy-app --clean-cache
# OR manually
rm -rf /tmp/scrcpy-app-cache/
```

## AppImage (non-NixOS)

A relocatable AppImage is built from the full nix closure:

```bash
nix build .#appimage
./result
```

It works on most mainstream distributions (it bundles its own `/nix/store` via a
user-namespace chroot, so **user namespaces must be enabled**). Prebuilt AppImages
are attached to every `v*` tag release automatically by GitHub Actions.

## Releases & CI

- `.github/workflows/ci.yml` builds the package and the AppImage on pushes/PRs to `main`.
- `.github/workflows/release.yml` builds the AppImage and publishes it as a GitHub release asset when you push a `v*` tag:

```bash
git tag v0.2.0 && git push origin v0.2.0
```

## Screenshots


![](./docs/screen1.png)

![](./docs/screen2.png)

Demo of where icons and jar library are stored on the device

## Development

```bash
git clone https://github.com/c10udburst/scrcpy-app.git
cd scrcpy-app
nix develop
python3 -m scrcpy_app
```

### Layout

- `scrcpy_app/` — the desktop app (Python/Qt):
  - `adb.py` — all adb interactions for one device
  - `threads.py` — device monitor + icon/label extractor streams
  - `main_window.py` — the Qt UI
  - `cache.py`, `config.py`, `signals.py`, `utils.py` — support modules
- `java/scrcpyapp/` — the on-device extractor (`app_process`), which prints
  localized labels via `PackageManager.getApplicationLabel()` and renders
  launcher icons to PNGs. Rebuild the jar after changing it (commands are
  printed by `nix develop`).
