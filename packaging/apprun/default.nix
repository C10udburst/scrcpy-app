# Builds the patched nix-appimage userns-chroot AppRun (see flake.nix for
# why the patch is needed: upstream's bind-mount fallback binds the wrong
# directory level, breaking the fallback on FUSE/btrfs hosts).
{
  runCommandCC,
  src,
}:

runCommandCC "AppRun" { } ''
  mkdir $out
  mkdir $out/mountroot
  $CC ${src}/main.c -o $out/AppRun
''
