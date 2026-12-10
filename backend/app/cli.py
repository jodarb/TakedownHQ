"""Comandos de administración: `python -m app.cli <comando>`.

- `ensure-master`: crea el master inicial si no hay ningún master activo (se ejecuta en cada
  arranque del backend, tras las migraciones). Usuario `MASTER_USERNAME` (`admin`) y contraseña
  `MASTER_PASSWORD` de `.env`; sin contraseña, `admin`. Nunca cambia la contraseña de un usuario
  que ya existe. En cada arranque avisa si algún usuario sigue con la contraseña por defecto. Un
  fallo no impide arrancar el backend.
- `reset-password <usuario> [--master]`: recuperación de acceso. Pone una contraseña temporal
  (la muestra), desbloquea y reactiva el usuario y cierra sus sesiones; con `--master` lo hace
  además master."""

import argparse
import asyncio
import sys

from app.core.database import SessionLocal, engine
from app.services import user_service


def _banner(lines: list[str]) -> None:
    width = max(len(line) for line in lines) + 4
    print("*" * width)
    for line in lines:
        print(f"* {line.ljust(width - 4)} *")
    print("*" * width, flush=True)


async def _ensure_master() -> int:
    try:
        async with SessionLocal() as db:
            created = await user_service.ensure_master(db)
            defaults = await user_service.default_password_users(db)
    except user_service.UserValidationError as e:
        print(f"ensure-master: {e}", file=sys.stderr)
        return 0
    if created is None:
        print("ensure-master: ya hay un master activo")
    else:
        username, default = created
        if default:
            _banner(
                [
                    f"Creado el usuario master «{username}» con la contraseña por defecto "
                    f"«{user_service.DEFAULT_PASSWORD}».",
                ]
            )
        else:
            _banner(
                [
                    f"Creado el usuario master «{username}» con MASTER_PASSWORD.",
                    "Hay que cambiar la contraseña al entrar por primera vez.",
                ]
            )
    if defaults:
        _banner(
            [
                "AVISO: " + ", ".join(f"«{u}»" for u in defaults)
                + " sigue con la contraseña por defecto "
                f"«{user_service.DEFAULT_PASSWORD}».",
                "Cámbiala antes de pasar a producción.",
            ]
        )
    return 0


async def _reset_password(username: str, make_master: bool) -> int:
    try:
        async with SessionLocal() as db:
            username, password = await user_service.cli_reset_password(db, username, make_master)
    except user_service.UserValidationError as e:
        print(f"reset-password: {e}", file=sys.stderr)
        return 1
    _banner(
        [
            f"Contraseña temporal de «{username}»: {password}",
            "Hay que cambiarla al entrar.",
        ]
    )
    return 0


async def _main(args: argparse.Namespace) -> int:
    try:
        if args.command == "ensure-master":
            return await _ensure_master()
        return await _reset_password(args.username, args.master)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ensure-master", help="Crea el master inicial si no hay ninguno")
    reset = sub.add_parser("reset-password", help="Contraseña temporal para un usuario")
    reset.add_argument("username")
    reset.add_argument("--master", action="store_true", help="Hacerlo además master")
    sys.exit(asyncio.run(_main(parser.parse_args())))


if __name__ == "__main__":
    main()
