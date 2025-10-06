#!/usr/bin/env python3
"""
hash_only.py — pide una contraseña y muestra su hash bcrypt.
"""

import getpass
import bcrypt

def main():
    try:
        password = getpass.getpass("Introduce la contraseña: ")
        confirm = getpass.getpass("Confirma la contraseña: ")

        if password != confirm:
            print("❌ Las contraseñas no coinciden.")
            return

        # Generar hash con costo 12
        hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(12))
        print("\n✅ Hash generado (guarda este valor en la base de datos):\n")
        print(hashed.decode("utf-8"))

    except KeyboardInterrupt:
        print("\nCancelado por el usuario.")

if __name__ == "__main__":
    main()
