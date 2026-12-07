"""Install a private OpenSSH key for the Host-only GPU model tunnel."""
import argparse
import getpass
import os
from pathlib import Path
import shlex
import subprocess

import paramiko


def windows_account():
    result = subprocess.run(["whoami.exe"], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def protect_private_key(path):
    subprocess.run(["icacls.exe", str(path), "/inheritance:r", "/grant:r",
                    windows_account() + ":(R)"], check=True, capture_output=True, text=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--username", required=True)
    parser.add_argument("--key", type=Path, default=Path(
        os.environ.get("LOCALAPPDATA", "")) / "NexusRoom" / "model-gateway" / "id_ed25519")
    args = parser.parse_args()
    if os.name != "nt":
        raise OSError("Create and protect the Windows Host key on the Windows installation.")
    key = args.key.resolve()
    key.parent.mkdir(parents=True, exist_ok=True)
    if not key.exists():
        subprocess.run(["ssh-keygen.exe", "-q", "-t", "ed25519", "-N", "",
                        "-C", "nexusroom-model-gateway", "-f", str(key)], check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    public_key = Path(str(key) + ".pub")
    protect_private_key(key)
    authorized_line = public_key.read_text(encoding="ascii").strip()
    if not authorized_line.startswith("ssh-ed25519 "):
        raise ValueError("Expected a locally generated Ed25519 public key")

    secret = os.environ.pop("NEXUS_GPU_AUTH", "") or getpass.getpass("GPU SSH password: ")
    if not secret:
        raise ValueError("Set NEXUS_GPU_AUTH for this one-time key registration")
    known_hosts = Path.home() / ".ssh" / "known_hosts"
    if not known_hosts.is_file():
        raise FileNotFoundError("Connect to the verified GPU SSH host before registering the tunnel key.")

    client = paramiko.SSHClient()
    client.load_host_keys(str(known_hosts))
    client.connect(args.host, port=args.port, username=args.username, password=secret,
                   look_for_keys=False, allow_agent=False, timeout=15)
    client.get_transport().set_keepalive(30)
    with client:
        public_literal = shlex.quote(authorized_line)
        command = (
            "umask 077; mkdir -p \"$HOME/.ssh\" && touch \"$HOME/.ssh/authorized_keys\" && "
            "chmod 700 \"$HOME/.ssh\" && chmod 600 \"$HOME/.ssh/authorized_keys\" && "
            f"(grep -Fqx -- {public_literal} \"$HOME/.ssh/authorized_keys\" || "
            f"printf '%s\\n' {public_literal} >> \"$HOME/.ssh/authorized_keys\")"
        )
        stdin, stdout, stderr = client.exec_command(command, timeout=20)
        status = stdout.channel.recv_exit_status()
        if status:
            stderr.read()
            raise RuntimeError("GPU server rejected the Host tunnel key registration.")

    print("Host model SSH key registered and protected. The private key remains on Windows.")


if __name__ == "__main__":
    main()
