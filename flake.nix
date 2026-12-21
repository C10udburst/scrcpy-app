{
  description = "Scrcpy App Launcher";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";

    # Bundles a derivation + its full nix closure into a relocatable AppImage
    nix-appimage = {
      url = "github:ralismark/nix-appimage";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    # Same repo, fetched as plain source so we can patch its AppRun
    nix-appimage-src.url = "github:ralismark/nix-appimage";
  };

  outputs = { self, nixpkgs, nix-appimage, nix-appimage-src }: let
    system = "x86_64-linux";
    version = "0.2.0";
    pkgs = import nixpkgs {
      inherit system;
      config.allowUnfree = true;
      config.android_sdk.accept_license = true;
    };
    # Only needed at build time (d8); the extractor uses pure reflection,
    # so no android.jar is required on the compile classpath.
    androidSdk = (pkgs.androidenv.composeAndroidPackages {
      platformVersions = ["35"];
      buildToolsVersions = ["35.0.0"];
    }).androidsdk;
    d8 = "${androidSdk}/libexec/android-sdk/build-tools/35.0.0/d8";
    pythonEnv = pkgs.python3.withPackages (ps: with ps; [
      pyqt6
    ]);
  in {
    packages.${system} = {
      scrcpy-app = pkgs.stdenv.mkDerivation {
        pname = "scrcpy-app";
        inherit version;
        src = ./.;

        nativeBuildInputs = [
          pkgs.qt6.wrapQtAppsHook
          pkgs.makeWrapper
          pkgs.openjdk
          androidSdk
        ];
        buildInputs = [
          pythonEnv
          pkgs.qt6.qtbase
          pkgs.scrcpy
          pkgs.android-tools
        ];

        buildPhase = ''
          runHook preBuild

          # On-device icon/label extractor (pure reflection: no android.jar needed)
          mkdir -p build-android
          javac -d build-android $(find java -name '*.java')
          jar cf AppIconExtractor.jar -C build-android .
          ${d8} --output icon-extractor.jar AppIconExtractor.jar

          runHook postBuild
        '';

        installPhase = ''
          runHook preInstall

          mkdir -p $out/bin $out/lib $out/share/applications \
            $out/share/icons/hicolor/256x256/apps

          cp -r scrcpy_app $out/lib/scrcpy-app
          find $out/lib -name '__pycache__' -type d -exec rm -rf {} +

          cp icon-extractor.jar $out/bin/icon-extractor.jar
          cp packaging/scrcpy-app.desktop $out/share/applications/scrcpy-app.desktop
          cp packaging/icon.png $out/share/icons/hicolor/256x256/apps/scrcpy-app.png

          makeWrapper ${pythonEnv}/bin/python3 $out/bin/scrcpy-app \
            --add-flags "-m scrcpy_app" \
            --prefix PYTHONPATH : $out/lib/scrcpy-app \
            --set SCRCPY_APP_JAR $out/bin/icon-extractor.jar \
            --prefix PATH : ${pkgs.lib.makeBinPath [ pkgs.scrcpy pkgs.android-tools ]}

          runHook postInstall
        '';

        dontWrapQtApps = true;
        preFixup = ''
          wrapQtApp $out/bin/scrcpy-app
        '';

        meta = with pkgs.lib; {
          description = "Scrcpy App Launcher";
          license = licenses.mit;
          maintainers = [ ];
          mainProgram = "scrcpy-app";
        };
      };

      # Relocatable AppImage (works on non-NixOS distros; needs user namespaces)
      appimage =
        let
          # Upstream bug (ralismark/nix-appimage appruns/userns-chroot/main.c):
          # the overlay mount uses lowerdir="$appdir/nix/store", but the bind
          # fallback binds "$appdir/nix" — one level too high — so on hosts
          # where the overlay fails (FUSE/btrfs, e.g. FUSE-based compat layers)
          # the closure lands at /nix/store/store/... inside the chroot and the
          # entrypoint exec fails with ENOENT. Bind the correct level instead.
          patchedApprunSrc = pkgs.runCommand "nix-appimage-apprun-patched" { } ''
            cp -r ${nix-appimage-src}/appruns/userns-chroot $out
            chmod -R u+w $out
            sed -i 's|%s/nix", appdir|%s/nix/store", appdir|' $out/main.c
          '';
          fixedApprun = pkgs.callPackage ./packaging/apprun { src = patchedApprunSrc; };
        in
        nix-appimage.lib.${system}.mkAppImage {
          program = "${self.packages.${system}.scrcpy-app}/bin/scrcpy-app";
          pname = "scrcpy-app";
          name = "scrcpy-app-${version}.x86_64.AppImage";
          apprun = fixedApprun;
        };
    };

    defaultPackage.${system} = self.packages.${system}.scrcpy-app;

    devShells.${system}.default = pkgs.mkShell {
      packages = [
        pythonEnv
        pkgs.openjdk
        pkgs.scrcpy
        pkgs.android-tools
        androidSdk
      ];

      shellHook = ''
        echo "Dev shell ready. Run with: python3 -m scrcpy_app"
        echo "To rebuild icon-extractor.jar after changing java/:"
        echo "  javac -d build-android \$(find java -name '*.java')"
        echo "  jar cf AppIconExtractor.jar -C build-android ."
        echo "  ${d8} --output icon-extractor.jar AppIconExtractor.jar"
      '';
    };
  };
}
