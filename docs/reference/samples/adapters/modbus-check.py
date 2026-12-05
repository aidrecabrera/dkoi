"""Write a control over Modbus TCP, read it back, then send a value above its max."""

import socket
import struct
import sys

port = int(sys.argv[1])


def request(sock: socket.socket, pdu: bytes) -> bytes:
    sock.sendall(struct.pack(">HHHB", 1, 0, len(pdu) + 1, 1) + pdu)
    length = struct.unpack(">HHHB", sock.recv(7))[2]
    return sock.recv(length - 1)


def write_float(sock: socket.socket, address: int, value: float) -> bytes:
    words = struct.unpack(">HH", struct.pack(">f", value))
    return request(sock, struct.pack(">BHHBHH", 16, address, 2, 4, *words))


with socket.create_connection(("127.0.0.1", port)) as sock:
    write_float(sock, 0, 75.0)
    reply = request(sock, struct.pack(">BHH", 3, 0, 2))  # read holding registers 40001-40002
    print("set_flow", struct.unpack(">f", reply[2:6])[0])
    reply = write_float(sock, 0, 150.0)
    print("exception code", reply[1] if reply[0] & 0x80 else None)
