"""Buat akun Administrator:  python -m app.create_admin --email a@b.com --nama "Nama" """
import argparse
import getpass
import sys

from sqlalchemy import select

from app import models  # noqa: F401
from app.database import SessionLocal
from app.models import Pengguna, Role
from app.security import hash_password


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--email", required=True)
    p.add_argument("--nama", required=True)
    args = p.parse_args()

    password = getpass.getpass("Kata sandi admin (min. 8 karakter): ")
    if len(password) < 8 or len(password.encode("utf-8")) > 72:
        sys.exit("Kata sandi harus 8 karakter sampai 72 byte.")
    if password != getpass.getpass("Ulangi kata sandi: "):
        sys.exit("Kata sandi tidak sama.")

    email = args.email.strip().lower()
    with SessionLocal() as db:
        if db.scalar(select(Pengguna.id).where(Pengguna.email == email)):
            sys.exit("Email sudah terdaftar.")
        db.add(Pengguna(nama=args.nama.strip(), email=email, password_hash=hash_password(password), role=Role.admin))
        db.commit()
    print(f"Admin {email} dibuat.")


if __name__ == "__main__":
    main()