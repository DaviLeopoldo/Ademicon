"""Etapa 1 — investigação manual do portal Ademicon.

Este script NÃO pede usuário/senha em nenhum momento. Ele abre uma janela de
navegador de verdade (Chromium) e você faz o login manualmente ali, com seus
próprios olhos e dedos. O script apenas observa o tráfego de rede (requests
HTTP/XHR/fetch) enquanto você navega pelas páginas de interesse, e grava:

  1. Um arquivo .har completo da sessão (fica em data/raw/, NUNCA é commitado
     — pode conter cookies e tokens de sessão).
  2. Um resumo em JSON e Markdown com os endpoints observados, por etapa
     (login, lista de cartas, extrato, histórico de assembleias), com
     tentativa de redação de campos sensíveis (senha, token, cpf, etc).
     Esses resumos são seguros o bastante para me enviar de volta — mas
     DÊ UMA OLHADA antes de compartilhar, a redação é best-effort, não uma
     garantia.

Como rodar (na SUA máquina, não em ambientes remotos):

    python -m venv .venv
    source .venv/bin/activate  # ou .venv\\Scripts\\activate no Windows
    pip install -r requirements.txt
    playwright install chromium
    python scripts/investigate_portal.py

O script vai:
  - abrir uma janela do Chromium;
  - pedir para você navegar até a tela de login e entrar com seu usuário e
    senha manualmente;
  - depois, pedir para você visitar (nesta ordem, ou na ordem que existir no
    site): dashboard/home, lista de cartas, detalhe/extrato de uma carta,
    histórico de assembleias do grupo;
  - a cada etapa, você volta ao terminal e aperta ENTER para avançar.

Ao final, revise os arquivos em data/raw/<timestamp>/report.md e
report.redacted.json antes de me enviar.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

# Nomes de campos que, se aparecerem em query string, headers ou corpo de
# request/response, têm o valor mascarado no resumo (o .har bruto continua
# intacto localmente, mas nunca é commitado — ver .gitignore).
SENSITIVE_KEY_PATTERN = re.compile(
    r"(senha|password|token|auth|cookie|cpf|cnpj|cvv|cartao|card|secret)",
    re.IGNORECASE,
)

CHECKPOINTS = [
    "login_concluido_dashboard",
    "lista_de_cartas",
    "detalhe_extrato_de_uma_carta",
    "historico_de_assembleias_do_grupo",
]

API_LIKE_CONTENT_TYPES = ("json", "xml")


@dataclass
class CapturedCall:
    label: str
    method: str
    url: str
    status: int | None
    request_content_type: str | None
    response_content_type: str | None
    response_snippet: str | None


@dataclass
class Capture:
    calls: list[CapturedCall] = field(default_factory=list)
    current_label: str = "antes_do_login"


def redact_text(text: str, max_len: int = 800) -> str:
    def _mask(match: re.Match) -> str:
        return match.group(0)

    # Mascara valores de pares chave=valor ou "chave": "valor" cujo nome
    # bate no padrão sensível.
    text = re.sub(
        r'(["\']?\b\w*(?:senha|password|token|auth|cpf|cnpj|cvv|cartao|card|secret)\w*["\']?\s*[:=]\s*["\']?)([^"\',&\s]{2,})',
        r"\1***REDACTED***",
        text,
        flags=re.IGNORECASE,
    )
    if len(text) > max_len:
        text = text[:max_len] + "...(truncado)"
    return text


def redact_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.query:
        return url
    parts = []
    for pair in parsed.query.split("&"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            if SENSITIVE_KEY_PATTERN.search(k):
                v = "***REDACTED***"
        else:
            k = pair
            v = ""
        parts.append(f"{k}={v}" if v else k)
    redacted_query = "&".join(parts)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{redacted_query}"


def is_interesting(content_type: str | None, url: str) -> bool:
    if content_type and any(t in content_type.lower() for t in API_LIKE_CONTENT_TYPES):
        return True
    lowered = url.lower()
    return any(marker in lowered for marker in ("/api/", "/rest/", "/graphql", ".json"))


def attach_listeners(page, capture: Capture) -> None:
    def on_response(response) -> None:
        try:
            request = response.request
            req_ct = request.headers.get("content-type")
            resp_ct = response.headers.get("content-type")
            if not is_interesting(resp_ct, response.url) and not is_interesting(req_ct, response.url):
                return
            snippet = None
            try:
                body_text = response.text()
                snippet = redact_text(body_text)
            except Exception:
                snippet = None
            capture.calls.append(
                CapturedCall(
                    label=capture.current_label,
                    method=request.method,
                    url=redact_url(response.url),
                    status=response.status,
                    request_content_type=req_ct,
                    response_content_type=resp_ct,
                    response_snippet=snippet,
                )
            )
        except Exception as exc:  # nunca deixar um listener derrubar a sessão
            print(f"[aviso] falha ao capturar uma resposta: {exc}")

    page.on("response", on_response)


def run(start_url: str, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    har_path = out_dir / "session.har"
    capture = Capture()

    print("=" * 70)
    print("Etapa 1 — investigação do portal Ademicon")
    print("=" * 70)
    print(f"Saída desta sessão: {out_dir}")
    print(f"HAR completo (NÃO compartilhar, fica só localmente): {har_path}")
    print()
    print("Uma janela do Chromium vai abrir. Faça o login manualmente ali.")
    print("Volte aqui e aperte ENTER a cada etapa indicada.")
    print()

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(out_dir / "browser_profile"),
            headless=False,
            record_har_path=str(har_path),
        )
        page = context.new_page()
        attach_listeners(page, capture)
        page.goto(start_url)

        for checkpoint in CHECKPOINTS:
            capture.current_label = checkpoint
            input(
                f"\n>>> Navegue até: '{checkpoint.replace('_', ' ')}'.\n"
                f">>> Quando estiver na página certa, volte aqui e aperte ENTER..."
            )

        context.close()

    write_report(capture, out_dir)


def write_report(capture: Capture, out_dir: Path) -> None:
    grouped: dict[str, list[CapturedCall]] = {}
    for call in capture.calls:
        grouped.setdefault(call.label, []).append(call)

    json_path = out_dir / "report.redacted.json"
    md_path = out_dir / "report.md"

    json_data = {
        label: [
            {
                "method": c.method,
                "url": c.url,
                "status": c.status,
                "request_content_type": c.request_content_type,
                "response_content_type": c.response_content_type,
                "response_snippet": c.response_snippet,
            }
            for c in calls
        ]
        for label, calls in grouped.items()
    }
    json_path.write_text(json.dumps(json_data, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# Relatório de investigação — portal Ademicon",
        "",
        f"Gerado em: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "> Revise este arquivo antes de enviar — a redação de campos sensíveis",
        "> é best-effort (regex simples), não uma garantia. Se aparecer algo",
        "> sensível (token, cpf, valores de cartão) que eu não deveria ver,",
        "> apague a linha antes de compartilhar.",
        "",
    ]
    for label, calls in grouped.items():
        lines.append(f"## {label.replace('_', ' ')}")
        lines.append("")
        if not calls:
            lines.append("_Nenhuma chamada de API/JSON observada nesta etapa._")
            lines.append("")
            continue
        # Deduplicar por (method, path sem query) para não repetir polling.
        seen: set[tuple[str, str]] = set()
        for c in calls:
            key = (c.method, c.url.split("?")[0])
            if key in seen:
                continue
            seen.add(key)
            lines.append(f"- `{c.method} {c.url}` → status {c.status} ({c.response_content_type})")
            if c.response_snippet:
                lines.append("  ```")
                lines.append(f"  {c.response_snippet}")
                lines.append("  ```")
        lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")

    print()
    print("=" * 70)
    print(f"Pronto. Revise e me envie (ou cole no chat):\n  {md_path}")
    print(f"(JSON completo equivalente em: {json_path})")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default="https://www.ademicon.com.br/",
        help="URL inicial (padrão: site institucional; navegue dali até o portal de login).",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Diretório de saída (padrão: data/raw/investigacao_<timestamp>).",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir) if args.out_dir else Path("data/raw") / f"investigacao_{datetime.now():%Y%m%d_%H%M%S}"
    run(args.url, out_dir)


if __name__ == "__main__":
    main()
