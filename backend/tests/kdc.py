"""Ein kleiner MIT-Kerberos-Server (KDC) für Tests der Windows-Anmeldung (HL-403).

Statt eines Domänencontrollers stellt ein lokaler KDC echte Tickets aus: Bereich
``VAMIREO.TEST``, Dienstprinzipal ``HTTP/doku.test`` mit AES-Keytab und Testpersonen mit
synthetischen Namen. In der CI ist er Pflicht (``LH_TEST_KDC=required``), sonst werden die
Tests mit echten Tickets übersprungen, wenn ``krb5kdc`` fehlt.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

REALM = "VAMIREO.TEST"
SERVICE = f"HTTP/doku.test@{REALM}"
PASSWORD = "Kerberos-Testpasswort-1"  # noqa: S105 – nur für den Test-KDC
MASTER = "Test-KDC-Hauptschluessel"  # noqa: S105 – nur für den Test-KDC
PEOPLE = ("mmeyer", "tschulz", "extern", "anna")
BINARIES = ("krb5kdc", "kdb5_util", "kadmin.local", "kinit")


def available() -> bool:
    return all(shutil.which(b) or Path("/usr/sbin", b).exists() for b in BINARIES)


def _tool(name: str) -> str:
    return shutil.which(name) or str(Path("/usr/sbin", name))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class Kdc:
    directory: Path
    keytab: Path
    env: dict[str, str]
    process: subprocess.Popen
    port: int = 0

    def ticket(self, person: str, *, spnego: bool = True) -> bytes:
        """Holt für ``person`` ein Ticket für HTTP/doku.test – wie der Browser auf dem PC."""
        import gssapi

        cache = self.directory / f"cc_{person}"
        subprocess.run(  # noqa: S603
            [_tool("kinit"), "-c", f"FILE:{cache}", f"{person}@{REALM}"],
            input=PASSWORD + "\n",
            text=True,
            env=self.env,
            check=True,
            capture_output=True,
        )
        creds = gssapi.Credentials(usage="initiate", store={"ccache": f"FILE:{cache}"})
        target = gssapi.Name(SERVICE, gssapi.NameType.kerberos_principal)
        mech = gssapi.Mechanism.from_sasl_name("SPNEGO") if spnego else gssapi.MechType.kerberos
        ctx = gssapi.SecurityContext(name=target, creds=creds, usage="initiate", mech=mech)
        return ctx.step()

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()


def start(directory: Path) -> Kdc:
    port = _free_port()
    krb5_conf = directory / "krb5.conf"
    krb5_conf.write_text(
        f"""[libdefaults]
 default_realm = {REALM}
 dns_lookup_kdc = false
 dns_lookup_realm = false
 dns_canonicalize_hostname = false
 rdns = false
 udp_preference_limit = 1
 permitted_enctypes = aes256-cts-hmac-sha1-96 aes128-cts-hmac-sha1-96
[realms]
 {REALM} = {{
  kdc = 127.0.0.1:{port}
 }}
""",
        "utf-8",
    )
    kdc_conf = directory / "kdc.conf"
    kdc_conf.write_text(
        f"""[kdcdefaults]
 kdc_ports = {port}
 kdc_tcp_ports = {port}
[realms]
 {REALM} = {{
  database_name = {directory}/principal
  key_stash_file = {directory}/stash
  acl_file = {directory}/kadm5.acl
  supported_enctypes = aes256-cts-hmac-sha1-96:normal aes128-cts-hmac-sha1-96:normal
 }}
[logging]
 kdc = FILE:{directory}/kdc.log
""",
        "utf-8",
    )
    (directory / "kadm5.acl").write_text("", "utf-8")
    env = {
        **os.environ,
        "KRB5_CONFIG": str(krb5_conf),
        "KRB5_KDC_PROFILE": str(kdc_conf),
        "KRB5RCACHEDIR": str(directory),
    }

    def run(*args: str, stdin: str | None = None) -> None:
        subprocess.run(  # noqa: S603
            list(args), input=stdin, text=True, env=env, check=True, capture_output=True
        )

    run(_tool("kdb5_util"), "create", "-s", "-r", REALM, "-P", MASTER)
    for person in PEOPLE:
        run(_tool("kadmin.local"), "-r", REALM, "-q", f"addprinc -pw {PASSWORD} {person}")
    run(_tool("kadmin.local"), "-r", REALM, "-q", f"addprinc -randkey {SERVICE}")
    keytab = directory / "kerberos.keytab"
    run(_tool("kadmin.local"), "-r", REALM, "-q", f"ktadd -k {keytab} {SERVICE}")
    process = subprocess.Popen(  # noqa: S603
        [_tool("krb5kdc"), "-n", "-r", REALM],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            if process.poll() is not None:
                raise RuntimeError("krb5kdc startet nicht") from None
            time.sleep(0.1)
    return Kdc(directory, keytab, env, process, port)
