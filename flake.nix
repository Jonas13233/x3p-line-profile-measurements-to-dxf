{
  description = "Desktop viewer and DXF exporter for X3P line profiles";

  inputs.nixpkgs.url = "https://channels.nixos.org/nixos-26.05/nixexprs.tar.xz";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
    in {
      packages = nixpkgs.lib.genAttrs systems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          dnd = pkgs.python3Packages.buildPythonPackage rec {
            pname = "tkinterdnd2";
            version = "0.7.0";
            format = "wheel";
            src = pkgs.fetchPypi {
              inherit pname version;
              format = "wheel";
              dist = "py3";
              python = "py3";
              hash = "sha256-+T1PWtQ5ZIuhZz8V2z4nHN0I8HXIf0NVP/zd5OY0pxc=";
            };
            # The wheel bundles native Tk extensions for several platforms.
            postInstall = let
              platform = if system == "aarch64-linux" then "linux-arm64" else "linux-x64";
            in ''
              find "$out/${pkgs.python3.sitePackages}/tkinterdnd2/tkdnd" -mindepth 1 -maxdepth 1 \
                ! -name ${platform} ! -name ${platform}-tcl9 -exec rm -rf {} +
            '';
            nativeBuildInputs = [ pkgs.autoPatchelfHook ];
            buildInputs = [ pkgs.libx11 pkgs.libxcursor ];
          };
          python = pkgs.python3.withPackages (ps: [ ps.tkinter ps.ezdxf ps.pillow dnd ]);
        in {
          default = pkgs.runCommand "x3p-profile-viewer" {
            nativeBuildInputs = [ pkgs.makeWrapper ];
            passthru = { inherit python; };
            meta.mainProgram = "x3p-profile-viewer";
          } ''
            mkdir -p "$out/lib/x3p" "$out/bin"
            cp ${./x3p_gui.py} "$out/lib/x3p/x3p_gui.py"
            cp ${./x3p_convert.py} "$out/lib/x3p/x3p_convert.py"
            makeWrapper ${python}/bin/python "$out/bin/x3p-profile-viewer" \
              --add-flags "-EsB $out/lib/x3p/x3p_gui.py"
          '';
        });

      checks = nixpkgs.lib.genAttrs systems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          viewer = self.packages.${system}.default;
        in {
          gui = pkgs.runCommand "x3p-gui-check" {
            nativeBuildInputs = [ pkgs.xvfb-run ];
            FONTCONFIG_FILE = pkgs.makeFontsConf { fontDirectories = [ pkgs.dejavu_fonts ]; };
          } ''
            export HOME="$TMPDIR"
            cp ${./test_x3p_gui.py} test_x3p_gui.py
            PYTHONPATH="${viewer}/lib/x3p" xvfb-run -a ${viewer.python}/bin/python -B -m unittest -v test_x3p_gui
            touch "$out"
          '';
        });
    };
}
