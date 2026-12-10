"""Gera APKs assinados localmente e guarda as chaves em backups criptografados."""

import argparse
import base64
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile

from vpn_backup import decrypt, encrypt_bytes

LAB = Path(__file__).resolve().parent
APPS = ("pirata", "tubee")
KEYSTORE = "signing.p12"
PASSWORD = "password"


def run(*args, cwd=None, capture=False):
    env = os.environ.copy()
    if java_home := env.get("JAVA_HOME"):
        env["PATH"] = str(Path(java_home) / "bin") + os.pathsep + env.get("PATH", "")
    result = subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE if capture else None)
    if result.returncode:
        raise ValueError(f"{Path(args[0]).name} encerrou com erro ({result.returncode}).")
    return result.stdout


def java_tool(name):
    java_home = os.environ.get("JAVA_HOME")
    binary = str(Path(java_home) / "bin" / name) if java_home else shutil.which(name)
    if not binary or not Path(binary).is_file():
        raise ValueError("Configure JAVA_HOME com um JDK para usar a assinatura Android.")
    return binary


def sdk_signer():
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or Path.home() / "Android/Sdk")
    versions = [
        (tuple(map(int, path.parent.name.split("."))), path)
        for path in (sdk / "build-tools").glob("*/apksigner")
        if all(part.isdigit() for part in path.parent.name.split("."))
    ]
    if not versions:
        raise ValueError("Instale o Android SDK Build Tools e configure ANDROID_HOME.")
    return max(versions)[1]


def key_dir(app):
    default_data = Path.home() / ".local/share"
    data_home = Path(os.environ.get("XDG_DATA_HOME") or default_data)
    if not data_home.is_absolute():
        data_home = default_data
    root = Path(os.environ.get("REDE_OFF_ANDROID_KEYS") or data_home / "rede-off/android")
    return root.resolve() / app


def require_key(app):
    directory = key_dir(app)
    for name in (KEYSTORE, PASSWORD):
        path = directory / name
        if not path.is_file() or path.is_symlink() or path.stat().st_mode & 0o077:
            raise ValueError(f"Arquivo de assinatura ausente ou com acesso de terceiros: {path}")
    return directory


def validate_key(directory, app):
    run(
        java_tool("keytool"), "-list", "-storetype", "PKCS12", "-keystore", directory / KEYSTORE,
        "-storepass:file", directory / PASSWORD, "-alias", app, capture=True,
    )


def create_key(app, files=None):
    directory = key_dir(app)
    directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.exists():
        raise ValueError(f"Já existe uma chave ou pasta para {app} em {directory}.")
    with tempfile.TemporaryDirectory(prefix=f".{app}-", dir=directory.parent) as tmp:
        generated = Path(tmp) / "key"
        generated.mkdir(mode=0o700)
        password_file = generated / PASSWORD
        if files is None:
            password_file.write_text(secrets.token_urlsafe(32) + "\n", encoding="ascii")
            password_file.chmod(0o600)
            run(
                java_tool("keytool"), "-genkeypair", "-noprompt", "-storetype", "PKCS12",
                "-keystore", generated / KEYSTORE, "-storepass:file", password_file,
                "-alias", app, "-keyalg", "RSA", "-keysize", "3072", "-validity", "10950",
                "-dname", f"CN=Rede Off {app}",
            )
        else:
            for name, value in files.items():
                path = generated / name
                path.write_bytes(value)
                path.chmod(0o600)
        (generated / KEYSTORE).chmod(0o600)
        validate_key(generated, app)
        generated.rename(directory)
    print(f"Chave de {app} pronta em {directory}")


def backup_key(app):
    directory = require_key(app)
    validate_key(directory, app)
    data = {
        "type": "rede-off-android-key",
        "version": 1,
        "app": app,
        "files": {name: base64.b64encode((directory / name).read_bytes()).decode("ascii")
                  for name in (KEYSTORE, PASSWORD)},
    }
    backups = LAB / "backup"
    backups.mkdir(exist_ok=True, mode=0o700)
    now = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = backups / f"android-{app}-{now}.gpg"
    encrypt_bytes(json.dumps(data).encode(), destination)
    print(f"Backup criptografado da chave salvo em {destination}")


def restore_key(source):
    data = json.loads(decrypt(source))
    if (not isinstance(data, dict) or data.get("type") != "rede-off-android-key"
            or data.get("version") != 1 or data.get("app") not in APPS
            or not isinstance(data.get("files"), dict) or data["files"].keys() != {KEYSTORE, PASSWORD}):
        raise ValueError("O arquivo não é um backup de assinatura Android da Rede Off.")
    files = {name: base64.b64decode(value, validate=True) for name, value in data["files"].items()
             if isinstance(value, str)}
    if files.keys() != {KEYSTORE, PASSWORD}:
        raise ValueError("O backup de assinatura está incompleto.")
    create_key(data["app"], files)


def build(app, offline):
    directory = require_key(app)
    signer = sdk_signer()
    project = LAB.parent / app / "android"
    flags = ["--offline"] if offline else []
    run(project / "gradlew", *flags, ":app:assembleRelease", cwd=project)
    unsigned = project / "app/build/outputs/apk/release/app-release-unsigned.apk"
    output = LAB.parent / "dist/android"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        apk = Path(tmp) / f"{app}.apk"
        run(
            signer, "sign", "--ks", directory / KEYSTORE, "--ks-key-alias", app,
            "--ks-pass", f"file:{directory / PASSWORD}", "--out", apk, unsigned,
        )
        run(signer, "verify", "--print-certs", apk)
        destination = output / apk.name
        apk.replace(destination)
    print(f"APK assinado em {destination}")


def main(args=None):
    parser = argparse.ArgumentParser(prog="lab android")
    commands = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("chave", "cria uma chave de assinatura local"),
        ("build", "compila e assina um APK de distribuição"),
        ("backup", "criptografa uma cópia da chave para recuperação"),
    ):
        sub = commands.add_parser(command, help=help_text)
        sub.add_argument("app", choices=APPS)
        if command == "build":
            sub.add_argument("--offline", action="store_true")
    sub = commands.add_parser("restaurar", help="recupera uma chave a partir do backup")
    sub.add_argument("arquivo", type=Path)
    options = parser.parse_args(args)
    try:
        if options.command == "chave":
            create_key(options.app)
        elif options.command == "build":
            build(options.app, options.offline)
        elif options.command == "backup":
            backup_key(options.app)
        else:
            restore_key(options.arquivo)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
