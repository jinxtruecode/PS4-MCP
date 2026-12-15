import os, socket, time

HOST = os.environ.get("PS4_HOST", "192.168.1.50")
PORT = int(os.environ.get("PS4_FTP_PORT", "2121"))

def ftp_cmd(s, cmd):
    s.sendall((cmd + "\r\n").encode())
    return s.recv(4096).decode(errors="replace")

s = socket.create_connection((HOST, PORT), timeout=5)
s.recv(100)
s.sendall(b"USER anonymous\r\n"); s.recv(100)
s.sendall(b"PASS anonymous\r\n"); s.recv(100)
s.sendall(b"CWD /data\r\n"); s.recv(100)

# Read Loader_Logs.txt
print("=== Loader_Logs.txt ===")
s.sendall(b"RETR Loader_Logs.txt\r\n")
resp = s.recv(8192).decode(errors="replace")
print(resp[:3000])

# Read mcp_payload.log
print("\n=== mcp_payload.log (last 2000 bytes) ===")
s.sendall(b"RETR mcp_payload.log\r\n")
resp = s.recv(8192).decode(errors="replace")
print(resp[-2000:])

s.sendall(b"QUIT\r\n")
s.close()
