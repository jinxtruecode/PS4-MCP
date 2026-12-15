import os, socket, time

HOST = os.environ.get("PS4_HOST", "192.168.1.50")
PORT = int(os.environ.get("PS4_FTP_PORT", "2121"))

def size():
    s = socket.create_connection((HOST, PORT), timeout=5)
    s.recv(100)
    s.sendall(b'USER anonymous\r\n'); s.recv(100)
    s.sendall(b'PASS anonymous\r\n'); s.recv(100)
    s.sendall(b'CWD /data\r\n'); s.recv(100)
    s.sendall(b'SIZE psr_boot_trace.log\r\n')
    r = s.recv(100).decode(errors='replace')
    s.sendall(b'QUIT\r\n'); s.close()
    return r

a = size(); time.sleep(5); b = size()
print("size:", a.strip(), "->", b.strip())
