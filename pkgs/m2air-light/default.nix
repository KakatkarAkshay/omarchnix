{
  stdenvNoCC,
  python3,
  makeWrapper,
  brightnessctl,
  lib,
}:
stdenvNoCC.mkDerivation {
  pname = "m2air-light";
  version = "1.0";
  src = ./.;
  nativeBuildInputs = [
    python3
    makeWrapper
  ];
  doCheck = true;
  checkPhase = ''
    python3 -B test.py
  '';
  installPhase = ''
    install -Dm644 light.py "$out/libexec/light.py"
    makeWrapper ${python3}/bin/python3 "$out/bin/m2air-light" \
      --add-flags "-I $out/libexec/light.py" \
      --prefix PATH : ${lib.makeBinPath [ brightnessctl ]}
  '';
  meta.platforms = lib.platforms.linux;
}
