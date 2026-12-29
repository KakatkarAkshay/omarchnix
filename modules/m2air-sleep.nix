{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.omarchnix.hardware.m2air;
  monitor = pkgs.callPackage ../pkgs/m2air-sleep { };
in
{
  config = lib.mkIf (cfg.enable && cfg.telemetry.enable) {
    environment.systemPackages = [ monitor ];
    # sleep.target only Wants this. A failed or timed-out observation must not veto sleep.
    systemd.services.m2air-sleep = {
      description = "Record local M2 power counters before and after system sleep";
      wantedBy = [ "sleep.target" ];
      before = [ "sleep.target" ];
      unitConfig.StopWhenUnneeded = true;
      restartIfChanged = false;
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart = "${monitor}/bin/m2air-sleep pre";
        ExecStop = "${monitor}/bin/m2air-sleep post";
        TimeoutStartSec = "3s";
        TimeoutStopSec = "3s";
        DynamicUser = true;
        StateDirectory = "m2air-sleep";
        StateDirectoryMode = "0700";
        UMask = "0077";
        NoNewPrivileges = true;
        PrivateNetwork = true;
        ProtectHome = true;
        ProtectKernelTunables = true;
        ProtectControlGroups = true;
        CapabilityBoundingSet = "";
      };
    };
  };
}
