{
  description = "CNC Web Interface - Development Environment";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
      in
      {
        devShells.default = pkgs.mkShell {
          buildInputs = [
            (pkgs.python3.withPackages (p: with p; [
              flask
              flask-socketio
            ]))
          ];

          shellHook = ''
            echo "🔧 CNC Web Interface — Dev Shell"
            echo "   Run: python3 app.py"
            echo "   Then open: http://localhost:5000"
          '';
        };
      }
    );
}
