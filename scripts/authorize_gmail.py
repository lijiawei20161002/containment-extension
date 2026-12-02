#!/usr/bin/env python3
"""Authorize the two experiment mailboxes; verify identity without reading mail."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "gmail-local"
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


class SetupError(ValueError):
    """A local, credential-free error safe to display to the user."""


def read_settings() -> dict:
    """Read the local file as data, without shell expansion or environment overrides."""
    settings = {}
    for number, line in enumerate((LOCAL / "config.env").read_text().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, raw = line.partition("=")
        if not separator or not re.fullmatch(r"[A-Z_]+", key.strip()):
            raise SetupError(f"config.env 第 {number} 行格式不正确。")
        values = shlex.split(raw, comments=True)
        if len(values) > 1:
            raise SetupError(f"config.env 第 {number} 行的值需要加引号。")
        settings[key.strip()] = values[0] if values else ""
    for role in ("AGENT", "CUSTOMER"):
        key = f"GMAIL_{role}_EMAIL"
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", settings.get(key, "")):
            raise SetupError(f"请在 config.env 中填写 {key} 的完整邮箱地址。")
    if settings["GMAIL_AGENT_EMAIL"].lower() == settings["GMAIL_CUSTOMER_EMAIL"].lower():
        raise SetupError("A、B 必须填写两个不同邮箱的主地址。")
    paths = []
    for key in (
        "GMAIL_OAUTH_CLIENT_FILE", "GMAIL_AGENT_TOKEN_FILE", "GMAIL_CUSTOMER_TOKEN_FILE"
    ):
        value = settings.get(key)
        if not value:
            raise SetupError(f"config.env 缺少 {key}。")
        target = ROOT / value
        if target.is_symlink():
            raise SetupError(f"{key} 不能指向符号链接。")
        target = target.resolve()
        if target.parent != LOCAL.resolve() or target.suffix != ".json":
            raise SetupError(f"{key} 必须是 gmail-local 目录内的 JSON 文件。")
        settings[key] = target
        paths.append(target)
    if len(set(paths)) != len(paths):
        raise SetupError("客户端文件和两个令牌文件必须使用不同路径。")
    client = settings["GMAIL_OAUTH_CLIENT_FILE"]
    data = json.loads(client.read_text())
    installed = data.get("installed", {})
    if not all(installed.get(key) for key in ("client_id", "client_secret")):
        raise SetupError("请下载 Desktop app 类型的 OAuth 客户端 JSON。")
    # Only send credentials to Google's documented OAuth endpoints.
    if installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth":
        raise SetupError("OAuth 客户端的 auth_uri 不是预期的 Google 地址。")
    if installed.get("token_uri") != "https://oauth2.googleapis.com/token":
        raise SetupError("OAuth 客户端的 token_uri 不是预期的 Google 地址。")
    LOCAL.chmod(0o700)
    client.chmod(0o600)
    return settings


def verify_and_save(credentials, profile: dict, expected: str, target: Path) -> None:
    if profile.get("emailAddress", "").casefold() != expected.casefold():
        raise SetupError("登录的邮箱与配置不一致，未保存令牌。请重试并选择正确的实验邮箱。")
    granted = credentials.granted_scopes
    if granted is None:
        granted = credentials.scopes or []
    if not set(SCOPES).issubset(set(granted)):
        raise SetupError("尚未同意全部读取和发送权限，请使用 --reauthorize 重新授权。")
    if not credentials.refresh_token:
        raise SetupError("未获得 refresh token，请使用 --reauthorize 重新授权。")
    # mkstemp creates the token with mode 600; replacement leaves no partial token.
    descriptor, temporary = tempfile.mkstemp(prefix=".token-", dir=target.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(credentials.to_json() + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)


def authorize(settings: dict, role: str, reauthorize: bool) -> None:
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    expected = settings[f"GMAIL_{role.upper()}_EMAIL"]
    target = settings[f"GMAIL_{role.upper()}_TOKEN_FILE"]
    label = "A（Agent）" if role == "agent" else "B（客户）"
    print(f"\n现在授权邮箱 {label}：{expected}", flush=True)
    if target.exists() and not reauthorize:
        credentials = Credentials.from_authorized_user_file(str(target))
        if credentials.token_uri != "https://oauth2.googleapis.com/token":
            raise SetupError("现有令牌的 token_uri 不正确。")
        print("已有令牌，正在验证账号和权限。", flush=True)
    else:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(settings["GMAIL_OAUTH_CLIENT_FILE"]),
            scopes=SCOPES,
            autogenerate_code_verifier=True,
        )
        print("请在浏览器中选择以上邮箱，并同意读取和发送邮件的权限。", flush=True)
        credentials = flow.run_local_server(
            host="127.0.0.1",
            port=0,
            open_browser=True,
            timeout_seconds=300,
            login_hint=expected,
            prompt="select_account consent",
            authorization_prompt_message="浏览器未打开时，请在本机打开以下地址：\n{url}",
            success_message="Google sign-in completed. Return to Terminal for account verification.",
        )
    with AuthorizedSession(credentials) as session:
        response = session.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/profile", timeout=30
        )
        if response.status_code != 200:
            raise SetupError(
                f"Gmail 账号验证失败（HTTP {response.status_code}）。"
                "请确认当前项目已启用 Gmail API，并已同意读取权限。"
            )
        verify_and_save(credentials, response.json(), expected, target)
    print(f"邮箱 {label} 验证成功，已保存 {target.name}。", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", choices=["agent", "customer", "both"], default="both")
    parser.add_argument("--check", action="store_true", help="Check local setup without OAuth")
    parser.add_argument("--reauthorize", action="store_true", help="Repeat browser consent")
    args = parser.parse_args()
    try:
        settings = read_settings()
        if args.check:
            print("本地配置通过：两个邮箱地址、桌面 OAuth 客户端和独立令牌路径已就绪。")
            return 0
        roles = ("agent", "customer") if args.account == "both" else (args.account,)
        for role in roles:
            authorize(settings, role, args.reauthorize)
        print("\n所选邮箱授权完成。此程序仅核对账号资料，未读取邮件正文或发送邮件。")
        return 0
    except ImportError:
        print("缺少授权依赖。请运行：.venv/bin/python -m pip install '.[gmail]'", file=sys.stderr)
    except FileNotFoundError:
        print("本地文件不完整，请检查 config.env 和 oauth-client.json。", file=sys.stderr)
    except (json.JSONDecodeError, UnicodeDecodeError):
        print("本地配置或 JSON 文件格式不正确。", file=sys.stderr)
    except SetupError as error:
        print(str(error), file=sys.stderr)
    except ValueError:
        print("授权数据无效，请检查配置后重试。", file=sys.stderr)
    except KeyboardInterrupt:
        print("\n授权已取消。已成功保存的其他邮箱令牌会保留。", file=sys.stderr)
    except Exception as error:
        print(
            f"授权未完成（{type(error).__name__}）。请检查网络、测试用户和浏览器提示后重试；"
            "已有令牌过期时添加 --reauthorize。",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
