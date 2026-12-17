from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import threading
from copy import deepcopy
from pathlib import Path

from .library import read_json, save_json

MODELS = {
    "tiny": "bd577a113a864445d4c299885e0cb97d4ba92b5f",
    "tiny.en": "c78c86eb1a8faa21b369bcd33207cc90d64ae9df",
    "base": "465707469ff3a37a2b9b8d8f89f2f99de7299dac",
    "base.en": "137c40403d78fd54d454da0f9bd998f78703390c",
    "small": "55356645c2b361a969dfd0ef2c5a50d530afd8d5",
    "small.en": "db8a495a91d927739e50b3fc1cc4c6b8f6c2d022",
    "large-v3-turbo": "4af2b29d7ec73d781377bfd1758ca957a807e941",
}
PROVIDERS = ("groq", "gemini", "anthropic", "openai", "ollama")
STT = ("local", "groq", "openai", "openrouter")
KEY_NAMES = (*PROVIDERS[:-1], "stt_groq", "stt_openai", "stt_openrouter")
LAST_FIVE_MINUTES = {"id": "last-five-minutes", "title": "O que aconteceu nos últimos 5 min?",
                     "prompt": "O que aconteceu nos últimos 5 min?"}
DEFAULTS = {
    "theme": "light", "zoom": 100, "systemAudio": True, "floating": True,
    "autoEnhance": True, "micDevice": None, "systemDevice": None, "echoCancellation": True,
    "engine": "local", "model": "base", "language": "pt", "interval": 20, "fallback": True,
    "cloudInterval": 12, "whisperPath": "",
    "provider": "auto", "groqModel": "qwen/qwen3.8-27b", "geminiModel": "gemini-2.5-flash",
    "anthropicModel": "claude-haiku-4-5-20251001", "openaiModel": "gpt-4o-mini", "ollamaModel": "",
    "openaiURL": "https://api.openai.com/v1", "ollamaURL": "http://localhost:11434",
    "stt_groqModel": "whisper-large-v3-turbo", "stt_openaiModel": "whisper-1",
    "stt_openrouterModel": "openai/whisper-large-v3-turbo", "library": "",
    "showConsent": True, "consent": "Esta reunião está sendo gravada pelo AnotAI.",
    "mcpEnabled": False, "mcpPort": 4041, "mcpRequireAuth": True, "mcpRemote": False,
    "setupComplete": False, "collapsedCategories": "", "pinPosition": "",
    "quickPrompts": [
        LAST_FIVE_MINUTES,
        {"id": "action-plan", "title": "Plano de ação",
         "prompt": "Quais são as próximas ações, responsáveis e prazos combinados?"},
        {"id": "follow-up-email", "title": "E-mail de follow-up",
         "prompt": "Escreva um e-mail de acompanhamento desta reunião."},
        {"id": "decisions", "title": "Decisões", "prompt": "Quais decisões foram tomadas nesta reunião?"},
    ],
}


def profile_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "anotAI Python"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AnotAI"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "anotai-python"


def keychain_account(directory):
    import hashlib
    return hashlib.sha256(os.fsencode(directory.resolve())).hexdigest()


def keychain():
    from keyring.backends.macOS import Keyring
    return Keyring()


def crypt(data, decrypt=False):
    """Windows DPAPI, scoped to the signed-in user. Plaintext is never persisted."""
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    buf = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)))
    dest = Blob()
    api = ctypes.WinDLL("crypt32", use_last_error=True)
    operation = api.CryptUnprotectData if decrypt else api.CryptProtectData
    operation.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest)):
        raise ctypes.WinError(ctypes.get_last_error())
    free = ctypes.windll.kernel32.LocalFree
    free.argtypes, free.restype = [ctypes.c_void_p], ctypes.c_void_p
    try:
        return ctypes.string_at(dest.data, dest.size)
    finally:
        free(dest.data)


class Settings:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else profile_dir()
        self.path = self.directory / "settings.json"
        self.lock = threading.RLock()
        self.key_revision = 0
        self.raw = read_json(self.path, {})
        encrypted = self.raw.get("protectedKeys")
        self.keys = json.loads(crypt(base64.b64decode(encrypted), decrypt=True)) if encrypted and os.name == "nt" else {}
        if sys.platform == "darwin" and self.raw.get("keychainKeys"):
            stored = keychain().get_password("anotAI Python", keychain_account(self.directory))
            if stored:
                self.keys = json.loads(stored)

    @property
    def library_root(self):
        if self.raw.get("library"):
            return Path(self.raw["library"])
        return self.default_library()

    def default_library(self):
        if os.name == "nt":
            # CSIDL_PERSONAL follows Windows folder redirection, including OneDrive for Business.
            path = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, path) == 0 and path.value:
                return Path(path.value) / "AnotAI"
            return Path.home() / "Documents" / "AnotAI"
        return self.directory / "Biblioteca"

    @staticmethod
    def cloud_library():
        one_drive = os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive")
        return Path(one_drive) / "AnotAI" if one_drive and Path(one_drive).is_dir() else None

    def snapshot(self):
        with self.lock:
            data = {key: self.raw.get(key, val) for key, val in DEFAULTS.items()}
            data["quickPrompts"] = deepcopy(data["quickPrompts"])
            # Retain any upload interval explicitly selected before the two controls were split.
            if "cloudInterval" not in self.raw and "interval" in self.raw and data["engine"] != "local":
                data["cloudInterval"] = self.raw["interval"]
            data["keyRevision"] = self.key_revision
            data["keyCounts"] = {k: len(self.keys.get(k, [])) for k in KEY_NAMES}
            data["sharedKeys"] = {engine: self.shared_provider(engine) for engine in ("groq", "openai", "openrouter")}
            return data

    def save(self, patch, keys=None):
        enums = {"theme": ("light", "dark", "auto"), "engine": STT, "provider": ("auto", *PROVIDERS),
                 "model": MODELS, "language": ("pt", "en", "es", "auto")}
        for key, value in patch.items():
            if key not in DEFAULTS or (key in enums and value not in enums[key]):
                raise ValueError(f"Configuração inválida: {key}")
            default = DEFAULTS[key]
            if default is None:
                if value is not None and (type(value) is not int or value < 0):
                    raise ValueError("Dispositivo de áudio inválido.")
            elif type(value) is not type(default):
                raise ValueError(f"Tipo inválido: {key}")
        for key, lo, hi in (("zoom", 85, 200), ("interval", 10, 480), ("cloudInterval", 10, 480),
                            ("mcpPort", 1024, 65535)):
            if key in patch and not lo <= patch[key] <= hi:
                raise ValueError(f"{key} precisa estar entre {lo} e {hi}.")
        if "quickPrompts" in patch:
            prompts = []
            ids = set()
            for row in patch["quickPrompts"]:
                fields = ("id", "title", "prompt")
                if not isinstance(row, dict) or any(not isinstance(row.get(k), str) or not row[k].strip() for k in fields):
                    raise ValueError("Cada prompt rápido precisa de nome e pergunta.")
                prompt = {k: row[k].strip() for k in fields}
                if prompt["id"] in ids:
                    raise ValueError("Os prompts rápidos precisam ter identificadores únicos.")
                ids.add(prompt["id"])
                prompts.append(prompt)
            patch = {**patch, "quickPrompts": prompts}
        with self.lock:
            raw = {**self.raw, **patch}
            new_keys = deepcopy(self.keys)
            for key, values in (keys or {}).items():
                if key not in KEY_NAMES or not isinstance(values, str):
                    raise ValueError("Provedor de chaves inválido.")
                new_keys[key] = list(dict.fromkeys(k.strip() for k in values.splitlines() if k.strip()))
            if new_keys != self.keys:
                payload = json.dumps(new_keys)
                if sys.platform == "darwin":
                    keychain().set_password("anotAI Python", keychain_account(self.directory), payload)
                    raw["keychainKeys"] = True
                elif os.name == "nt":
                    raw["protectedKeys"] = base64.b64encode(crypt(payload.encode())).decode()
                else:
                    raise ValueError("O armazenamento de chaves está disponível no macOS e Windows.")
            save_json(self.path, raw)
            if self.keys != new_keys:
                self.key_revision += 1
            self.raw, self.keys = raw, new_keys
            return self.snapshot()

    def provider_keys(self, provider):
        with self.lock:
            return list(self.keys.get(provider, []))

    def key_item(self, provider, operation, revision, index=None, value=""):
        with self.lock:
            if provider not in KEY_NAMES or revision != self.key_revision:
                raise ValueError("Reabra os ajustes para atualizar a lista de chaves.")
            keys = self.provider_keys(provider)
            if operation != "add" and (type(index) is not int or not 0 <= index < len(keys)):
                raise ValueError("Chave inválida.")
            if operation == "show":
                return keys[index]
            if operation == "delete":
                keys.pop(index)
            elif operation in ("add", "edit"):
                items = [v.strip() for v in value.splitlines() if v.strip()]
                if not items or (operation == "edit" and len(items) != 1):
                    raise ValueError("Informe uma chave válida.")
                if operation == "add":
                    keys.extend(items)
                else:
                    keys[index] = items[0]
                if len(set(keys)) != len(keys):
                    raise ValueError("Esta chave já está cadastrada.")
            else:
                raise ValueError("Ação inválida.")
            self.save({}, {provider: "\n".join(keys)})

    def shared_provider(self, engine):
        if self.keys.get("stt_" + engine):
            return None
        url = self.raw.get("openaiURL", DEFAULTS["openaiURL"]).rstrip("/")
        if engine == "groq" and self.keys.get("groq"):
            return "groq"
        if self.keys.get("openai"):
            from urllib.parse import urlsplit
            if engine == "openai" and url == DEFAULTS["openaiURL"]:
                return "openai"
            if engine == "openrouter" and urlsplit(url).hostname in ("openrouter.ai", "api.openrouter.ai"):
                return "openai"
        return None

    def stt_keys(self, engine):
        with self.lock:
            return self.provider_keys(self.shared_provider(engine) or "stt_" + engine)
