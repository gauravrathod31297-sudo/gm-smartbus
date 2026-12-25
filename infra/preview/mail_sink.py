"""Accepts e-mail inside the preview stack and writes each one to /mail. Nothing is sent on."""
import asyncio
import time
from email import message_from_bytes, policy
from pathlib import Path

async def handle(reader, writer):
    async def say(text):
        writer.write(text.encode() + b'\r\n')
        await writer.drain()
    await say('220 preview')
    while line := await reader.readline():
        command = line[:4].upper()
        if command == b'DATA':
            await say('354 go')
            body = b''
            while (part := await reader.readline()) not in (b'.\r\n', b''):
                body += part[1:] if part.startswith(b'..') else part
            mail = message_from_bytes(body, policy=policy.default)
            text = mail.get_body(('plain',)).get_content()
            Path(f'/mail/{time.time_ns()}.txt').write_text(f"To: {mail['To']}\nSubject: {mail['Subject']}\n\n{text}")
            await say('250 kept')
        elif command == b'QUIT':
            await say('221 bye')
            break
        else:
            await say('250 ok')
    writer.close()

async def main():
    async with await asyncio.start_server(handle, '0.0.0.0', 2525) as server:
        await server.serve_forever()

asyncio.run(main())
