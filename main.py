-----BEGIN PGP SIGNED MESSAGE-----
Hash: SHA512

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


# --- 1. SERVER HTTP MINIMALISTA SOLO .TXT (ZERO-HTML / ZERO-LEAK) ---
class PlainTextOnionHandler(BaseHTTPRequestHandler):
    root_dir: Path = Path("./public_txt")

    def log_message(self, format: str, *args) -> None:
        # Disabilita i log con IP/timestamp per rispettare il principio Zero-Metadata
        pass

    def send_security_headers(self) -> None:
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")

    def version_string(self) -> str:
        # Nasconde la versione di Python e del sistema operativo
        return "OnionTxt/1.0"

    def do_GET(self) -> None:
        raw_path = self.path.split("?", 1)[0].lstrip("/")
        if not raw_path:
            raw_path = "index.txt"
        elif not raw_path.endswith(".txt"):
            raw_path += ".txt"

        # Previene attacchi Directory Traversal (es. ../../etc/passwd)
        base = self.root_dir.resolve()
        target = (base / raw_path).resolve()
        if not str(target).startswith(str(base)) or not target.is_file():
            self.send_response(404)
            self.send_security_headers()
            self.end_headers()
            self.wfile.write(b"404 NOT FOUND\n")
            return

        content = target.read_bytes()
        self.send_response(200)
        self.send_security_headers()
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


# --- 2. GESTIONE ISOLATA DEL SERVIZIO ONION TOR ---
def start_tor_onion(local_port: int, state_dir: Path) -> tuple[subprocess.Popen, str]:
    tor_bin = shutil.which("tor")
    if not tor_bin:
        raise RuntimeError("Demone 'tor' non trovato nel PATH. Installa Tor (es. apt install tor / brew install tor).")

    hs_dir = state_dir / "hidden_service"
    data_dir = state_dir / "tor_data"
    hs_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    hs_dir.chmod(0o700)

    torrc_path = state_dir / "torrc"
    torrc_path.write_text(
        f"SocksPort 0\n"
        f"DataDirectory {data_dir.resolve()}\n"
        f"HiddenServiceDir {hs_dir.resolve()}\n"
        f"HiddenServiceVersion 3\n"
        f"HiddenServicePort 80 127.0.0.1:{local_port}\n",
        encoding="utf-8",
    )

    proc = subprocess.Popen(
        [tor_bin, "-f", str(torrc_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    hostname_file = hs_dir / "hostname"
    for _ in range(30):
        if hostname_file.exists():
            onion_addr = hostname_file.read_text(encoding="utf-8").strip()
            if onion_addr:
                return proc, onion_addr
        if proc.poll() is not None:
            err = proc.stderr.read().decode(errors="ignore") if proc.stderr else ""
            raise RuntimeError(f"Tor terminato inaspettatamente: {err}")
        time.sleep(0.5)

    proc.terminate()
    raise TimeoutError("Timeout durante la generazione dell'indirizzo .onion")


# --- 3. CLI ---
def main() -> None:
    ap = argparse.ArgumentParser(prog="onion-txt", description="Tor v3 Onion Service per soli file .txt in Python puro")
    ap.add_argument("-d", "--dir", type=Path, default=Path("./public_txt"), help="Cartella contenente i file .txt")
    ap.add_argument("-p", "--port", type=int, default=8080, help="Porta locale interna su 127.0.0.1")
    ap.add_argument(
        "-s", "--state", type=Path, default=Path("./onion_state"),
        help="Cartella persistente per le chiavi dell'indirizzo .onion"
    )
    args = ap.parse_args()

    # Crea index.txt di benvenuto se la cartella è vuota
    args.dir.mkdir(parents=True, exist_ok=True)
    index_file = args.dir / "index.txt"
    if not index_file.exists():
        index_file.write_text(
            "========================================\n"
            "  WELCOME TO ONION-TXT (PURE PLAIN TEXT)\n"
            "========================================\n\n"
            "Zero HTML. Zero JavaScript. Zero Trackers.\n"
            "Served over Tor Hidden Service v3.\n",
            encoding="utf-8",
        )

    PlainTextOnionHandler.root_dir = args.dir
    # Ascolta SOLO su 127.0.0.1 per impedire qualsiasi esposizione su rete pubblica
    server = ThreadingHTTPServer(("127.0.0.1", args.port), PlainTextOnionHandler)

    tor_proc = None
    try:
        print("[*] Avvio demone Tor e generazione Hidden Service v3...")
        tor_proc, onion_url = start_tor_onion(args.port, args.state)
        print(f"[OK] Servizio online (solo .txt) su:\n     http://{onion_url}\n")
        print(f"[*] Cartella servita : {args.dir.resolve()}")
        print("[*] Premi CTRL+C per arrestare il nodo.\n")
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Arresto del server e del demone Tor...")
    except Exception as e:
        sys.exit(f"Errore: {e}")
    finally:
        server.server_close()
        if tor_proc:
            tor_proc.terminate()
            tor_proc.wait()


if __name__ == "__main__":
    main()

-----BEGIN PGP SIGNATURE-----

wrsEARYKAG0FgmsQkNUJEGk+RdxQv29tRRQAAAAAABwAIHNhbHRAbm90YXRp
b25zLm9wZW5wZ3Bqcy5vcmcqSD2oX5u46zmohXidY/JVKfl4gl57Dge+VAw6
Mcqc6hYhBKvM1XApJFO5swRoPGk+RdxQv29tAAA8ZAEAkAEZNR4str9aPFnK
Up/jCEWgR7hUrp3lOgPtpeCqAlQA/jUwkJLPO+thm2wZxpaqoMcP4oaolZBc
m0AzjMDm1vwN
=6YL0
-----END PGP SIGNATURE-----
