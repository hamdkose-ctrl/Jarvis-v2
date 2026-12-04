"""Doğrudan dış çağrılar ya egress kapısından geçer ya da gerekçeli istisnadır."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCTION = [*sorted(ROOT.glob("*.py")), *sorted((ROOT / "modules").glob("*.py"))]
_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "request"}
_LOCAL_EXCEPTIONS = {
    "modules/llm.py::ollama_models": "loopback Ollama model listesi",
    "modules/llm.py::_openai_local": "yerel OpenAI uyumlu uç nokta",
    "modules/llm.py::_ollama": "yerel Ollama uç noktası",
    "modules/llm.py::_post_with_retry": "yalnız _send_provider kapısından sonra çağrılır",
    "modules/llm.py::_groq": "yalnız _send_provider kapısından sonra çağrılır",
    "modules/model_capabilities.py::refresh_local": "loopback Ollama yetenek sorgusu",
    "modules/ollama_embed.py::run": "loopback Ollama gömme çağrısı",
    "modules/public_sources.py::fetch": "kendi DNS-pinli genel-HTTPS kapısı",
    "modules/tool_printer.py::_http": "kullanıcı tanımlı LAN yazıcısı; bulut dışı",
    "web.py::_fetch_fonts": "her iki varlık _egress_asset kapısından geçer",
}


def _is_direct_call(node):
    func = node.func
    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name) and func.value.id == "requests":
            return func.attr in _METHODS
        if func.attr == "urlopen":
            return True
        if (isinstance(func.value, ast.Name) and func.value.id == "socket"
                and func.attr == "create_connection"):
            return True
        if (isinstance(func.value, ast.Name) and func.value.id == "aiohttp"
                and func.attr == "ClientSession"):
            return True
        if func.attr == "ws_connect":
            return True
        if (isinstance(func.value, ast.Name) and func.value.id == "edge_tts"
                and func.attr == "Communicate"):
            return True
        if func.attr in {"HTTPSConnectionPool", "HTTPConnectionPool"}:
            return True
        if (isinstance(func.value, ast.Attribute)
                and isinstance(func.value.value, ast.Name)
                and func.value.value.id == "http"
                and func.value.attr == "client"
                and func.attr in {"HTTPConnection", "HTTPSConnection"}):
            return True
    return False


def scan_source(name, source):
    """Bir metindeki doğrudan çağrıları dosya::fonksiyon olarak döndürür."""
    tree = ast.parse(source)
    found = set()
    stack = []

    def walk(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack.append(node.name)
            for child in node.body:
                walk(child)
            stack.pop()
            return
        if isinstance(node, ast.Call) and _is_direct_call(node):
            found.add(name + "::" + (stack[-1] if stack else "<module>"))
        for child in ast.iter_child_nodes(node):
            walk(child)

    walk(tree)
    return found


def gated_functions(name, source):
    tree = ast.parse(source)
    gated = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            segment = ast.get_source_segment(source, node) or ""
            if any(marker in segment for marker in
                   ("egress_gate.require", "egress_gate.check", "egress_gate.require_search")):
                gated.add(name + "::" + node.name)
    return gated


class EgressInventoryTests(unittest.TestCase):
    def test_every_direct_call_is_gated_or_declared(self):
        unclassified = []
        for path in PRODUCTION:
            source = path.read_text(encoding="utf-8")
            name = path.relative_to(ROOT).as_posix()
            gated = gated_functions(name, source)
            for key in sorted(scan_source(name, source)):
                if key not in gated and key not in _LOCAL_EXCEPTIONS:
                    unclassified.append(key)
        self.assertEqual(unclassified, [], "egress envanteri: sınıflandırılmadı: " + ", ".join(unclassified))

    def test_scanner_finds_new_ungated_call(self):
        source = "import requests\ndef f():\n    requests.get('https://example.org')\n"
        self.assertEqual(scan_source("x.py", source), {"x.py::f"})

    def test_scanner_finds_raw_socket_probe(self):
        source = ("import socket\n"
                  "def f():\n"
                  "    socket.create_connection(('1.1.1.1', 443))\n")
        self.assertEqual(scan_source("x.py", source), {"x.py::f"})

    def test_scanner_finds_aiohttp_websocket(self):
        source = ("import aiohttp\n"
                  "async def f():\n"
                  "    session = aiohttp.ClientSession()\n"
                  "    await session.ws_connect('wss://example.org')\n")
        self.assertEqual(scan_source("x.py", source), {"x.py::f"})

    def test_scanner_finds_edge_tts_transport(self):
        source = ("import edge_tts\n"
                  "def f():\n"
                  "    edge_tts.Communicate('x', 'y').stream()\n")
        self.assertEqual(scan_source("x.py", source), {"x.py::f"})

    def test_scanner_recognises_gate(self):
        source = ("from modules import egress_gate\n"
                  "def f():\n    egress_gate.require(destination='https://example.org')\n")
        self.assertEqual(gated_functions("x.py", source), {"x.py::f"})


if __name__ == "__main__":
    unittest.main()
