{
  stdenvNoCC,
  python3,
  makeWrapper,
  lib,
}:
stdenvNoCC.mkDerivation {
  pname = "m2air-sleep";
  version = "1.0";
  src = ./.;
  nativeBuildInputs = [
    python3
    makeWrapper
  ];
  dontBuild = true;
  doCheck = true;
  checkPhase = ''
    python3 -B test.py
  '';
  installPhase = ''
    install -Dm644 monitor.py "$out/libexec/m2air-sleep.py"
    makeWrapper ${python3}/bin/python3 "$out/bin/m2air-sleep" \
      --add-flags "-I $out/libexec/m2air-sleep.py"
  '';
  meta.platforms = lib.platforms.linux;
}
