{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.omarchnix.hardware.m2air;
  light = pkgs.callPackage ../pkgs/m2air-light { };
in
{
  options.omarchnix.hardware.m2air.adaptiveBrightness.enable =
    lib.mkEnableOption "ambient display and keyboard brightness on the M2 Air";

  config = lib.mkIf (cfg.enable && cfg.adaptiveBrightness.enable) {
    environment.systemPackages = [ light ];
    systemd.user.services.m2air-light = {
      description = "Follow ambient light on the M2 Air when the panel is visible";
      wantedBy = [ "graphical-session.target" ];
      partOf = [ "graphical-session.target" ];
      serviceConfig = {
        ExecStart = "${light}/bin/m2air-light run";
        UMask = "0077";
        NoNewPrivileges = true;
        RestrictAddressFamilies = [ "AF_UNIX" ];
        Nice = 10;
        Restart = "on-failure";
        RestartSec = 30;
      };
    };
  };
}
