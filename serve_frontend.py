import http.server
import os
import posixpath
import urllib.parse

FRONTEND_FILE = "veja.html"
PORT = 8080
HOST = "127.0.0.1"

# Caminhos que nunca podem ser servidos pela porta 8080
FORBIDDEN_PREFIXES = (
    ".env",
    ".git",
    ".venv",
    "app/",
    "alembic/",
    "tests/",
    "bip_chat.db",
    "docker-compose.yml",
    "kilo.json",
    "AGENTS.md",
    "bip-chat-redesign/",
    "indicador.html",
    "static/",
    "uploads/",
)


class SecureFrontendHandler(http.server.SimpleHTTPRequestHandler):
    """Servidor HTTP seguro que expõe apenas veja.html na raiz."""

    def list_directory(self, path):
        """Desabilita listagem de diretórios."""
        self.send_error(404, "Not Found")

    def do_GET(self):
        # Bloquear caminhos proibidos
        for prefix in FORBIDDEN_PREFIXES:
            if self.path == "/" + prefix or self.path.startswith("/" + prefix + "/") or self.path.startswith("/" + prefix):
                self.send_error(403, "Forbidden")
                return

        # Caminhos permitidos: apenas raiz e veja.html
        if self.path != "/" and self.path != "/" + FRONTEND_FILE:
            self.send_error(404, "Not Found")
            return

        # Servir veja.html
        try:
            with open(FRONTEND_FILE, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except FileNotFoundError:
            self.send_error(404, "Frontend not found")

    def do_HEAD(self):
        if self.path != "/" and self.path != "/" + FRONTEND_FILE:
            self.send_error(404, "Not Found")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    server_dir = os.path.dirname(os.path.abspath(__file__)) or os.getcwd()
    os.chdir(server_dir)
    server = http.server.HTTPServer((HOST, PORT), SecureFrontendHandler)
    print(f"Servindo frontend seguro em http://{HOST}:{PORT}/ (apenas {FRONTEND_FILE})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()


if __name__ == "__main__":
    main()
