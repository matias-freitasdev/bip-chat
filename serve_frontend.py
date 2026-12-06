"""Servidor frontal dedicado para o Bip Chat.

Sirve APENAS veja.html na raiz ("/"). Bloqueia todo o restante, incluindo
arquivos sensíveis (.env, .git/, bip_chat.db, app/, tests/, alembic/, .venv/).
Nunca habilita listagem de diretório.
"""

from http.server import BaseHTTPRequestHandler, HTTPServer
import os


FRONTEND_FILE = "veja.html"
HOST = "127.0.0.1"
PORT = 8080

# Caminhos que nunca devem ser servidos, mesmo que existam.
BLOCKED_PREFIXES = (
    ".env",
    ".git",
    "bip_chat.db",
    "app/",
    "tests/",
    "alembic/",
    ".venv/",
    "static/",
    "uploads/",
    "bip-chat-redesign/",
    "indicador.html",
    "serve_frontend.py",
    "kilo.json",
    "AGENTS.md",
    ".kilo/",
)

# Arquivos explicitamente permitidos (além de veja.html na raiz).
ALLOWED_FILES = {
    "/": FRONTEND_FILE,
}


class FrontendHandler(BaseHTTPRequestHandler):
    """Handler que serve apenas veja.html e recusa tudo o mais."""

    def log_message(self, format, *args):
        # Silenciar logs de acesso para reduzir ruído.
        return

    def _send_file(self, path, status=200, content_type="text/html; charset=utf-8"):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            self._send_error(404, "Not Found")
            return
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        # Evita que o navegador use uma versão antiga do HTML durante o desenvolvimento.
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        self.wfile.write(data)

    def _send_error(self, status, message):
        body = f"<html><body><h1>{status} {message}</h1></body></html>".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _is_blocked(self, path):
        """Retorna True se o caminho expõe arquivos internos do projeto."""
        # Normalizar: remover query string e fragments.
        clean = path.split("?", 1)[0].split("#", 1)[0]
        # Resolver traversal de diretorio.
        normalized = os.path.normpath(clean)
        # Qualquer coisa que nao seja exatamente "/" ou "/veja.html" e bloqueada.
        if normalized in ("/", "/" + FRONTEND_FILE, os.path.normpath(FRONTEND_FILE)):
            return False
        for prefix in BLOCKED_PREFIXES:
            if normalized.startswith(os.path.normpath(prefix)) or normalized == os.path.normpath(prefix.rstrip("/")):
                return True
        return True

    def do_GET(self):
        if self._is_blocked(self.path):
            self._send_error(404, "Not Found")
            return

        clean = self.path.split("?", 1)[0].split("#", 1)[0]
        if clean == "/":
            self._send_file(FRONTEND_FILE)
        elif clean == "/" + FRONTEND_FILE:
            self._send_file(FRONTEND_FILE)
        else:
            self._send_error(404, "Not Found")

    def do_POST(self):
        self._send_error(404, "Not Found")

    def do_PUT(self):
        self._send_error(404, "Not Found")

    def do_DELETE(self):
        self._send_error(404, "Not Found")

    def do_OPTIONS(self):
        self._send_error(404, "Not Found")


def main():
    server = HTTPServer((HOST, PORT), FrontendHandler)
    print(f"Servindo {FRONTEND_FILE} em http://{HOST}:{PORT}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()


if __name__ == "__main__":
    main()
