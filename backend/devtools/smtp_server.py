"""Local mail server that shows messages instead of delivering them: python -m devtools.smtp_server.

Tests use it too. Addresses starting with "rechazado" are refused for good, and those starting
with "ocupado" for now.
"""

import socketserver
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser


class MailServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, port: int, *, show: bool = False) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.show = show
        self.messages: list[EmailMessage] = []

    @property
    def port(self) -> int:
        return int(self.server_address[1])


class _Handler(socketserver.StreamRequestHandler):
    server: MailServer

    def reply(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self) -> None:
        self.reply("220 localhost")
        while line := self.rfile.readline():
            command = line.decode().strip().upper()
            if command.startswith("RCPT TO:<RECHAZADO"):
                self.reply("550 No such mailbox")
            elif command.startswith("RCPT TO:<OCUPADO"):
                self.reply("450 Try again later")
            elif command == "DATA":
                self.reply("354 Go ahead")
                self.receive()
                self.reply("250 OK")
            elif command == "QUIT":
                self.reply("221 Bye")
                return
            else:
                self.reply("250 OK")

    def receive(self) -> None:
        lines = []
        while (line := self.rfile.readline()) not in (b".\r\n", b""):
            lines.append(line.removeprefix(b"."))
        message = BytesParser(EmailMessage, policy=policy.default).parsebytes(b"".join(lines))
        self.server.messages.append(message)
        if self.server.show:
            print(f"\nPara: {message['To']}\nAsunto: {message['Subject']}\n", flush=True)
            print(message.get_content(), flush=True)


if __name__ == "__main__":
    print("Mail server on 127.0.0.1:1025", flush=True)
    MailServer(1025, show=True).serve_forever()
