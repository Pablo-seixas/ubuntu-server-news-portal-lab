import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

FONTES = (
    ("Brasil", "Agência Brasil", "https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml"),
    ("Mundo", "BBC News", "https://feeds.bbci.co.uk/news/world/rss.xml"),
)
MAX_BYTES = 1_000_000
cache = {}
status = {}


def data_publicacao(texto):
    try:
        data = parsedate_to_datetime(texto)
        if data.tzinfo is None:
            data = data.replace(tzinfo=timezone.utc)
        return data.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def coletar(url):
    pedido = Request(url, headers={"User-Agent": "PabloNoticiasLab/1.0"})
    with urlopen(pedido, timeout=8) as resposta:
        dados = resposta.read(MAX_BYTES + 1)
    if len(dados) > MAX_BYTES:
        raise ValueError("Feed acima do limite")
    xml = dados.decode("utf-8-sig")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise ValueError("Declaração XML não permitida")
    canal = ET.fromstring(xml).find("channel")
    if canal is None:
        raise ValueError("Canal RSS ausente")

    noticias = {}
    for item in canal.findall("item")[:40]:
        titulo = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        endereco = urlsplit(link)
        if titulo and endereco.scheme in {"http", "https"} and endereco.hostname:
            data = data_publicacao(item.findtext("pubDate"))
            noticias[link] = (titulo[:300], link, data)
    return list(noticias.values())


def atualizar():
    while True:
        for _, nome, url in FONTES:
            try:
                cache[nome] = coletar(url)
                agora = datetime.now(timezone.utc).strftime("%H:%M UTC")
                status[nome] = f"{len(cache[nome])} manchetes · atualizado às {agora}"
            except (OSError, ValueError, ET.ParseError) as erro:
                status[nome] = "Falha na coleta · exibindo dados anteriores, se houver"
                print(f"{nome}: {erro}", flush=True)
        time.sleep(300)


class Painel(BaseHTTPRequestHandler):
    def do_GET(self):
        rota = urlsplit(self.path)
        if rota.path == "/health":
            self.responder(200, "text/plain; charset=utf-8", "ok\n")
            return
        if rota.path != "/":
            self.send_error(404)
            return

        filtros = parse_qs(rota.query)
        regiao = filtros.get("regiao", [""])[0]
        busca = filtros.get("q", [""])[0][:100]
        linhas = []
        fontes = []
        for area, nome, _ in FONTES:
            situacao = status.get(nome, "aguardando primeira coleta")
            fontes.append(f"<li>{escape(nome)} — {escape(situacao)}</li>")
            if regiao and regiao != area:
                continue
            for titulo, link, data in cache.get(nome, ()):
                if busca.casefold() in titulo.casefold():
                    linhas.append((data, titulo, link, nome, area))

        linhas.sort(key=lambda linha: linha[0].timestamp() if linha[0] else 0, reverse=True)
        cards = []
        for data, titulo, link, nome, area in linhas:
            publicado = data.strftime("%d/%m/%Y às %H:%M UTC") if data else "Data indisponível"
            cards.append(
                f'<article><small>{escape(area)} · {escape(nome)} · {publicado}</small>'
                f'<h2><a href="{escape(link, quote=True)}">{escape(titulo)}</a></h2></article>'
            )
        opcoes = "".join(
            f'<option value="{valor}"{" selected" if regiao == valor else ""}>{rotulo}</option>'
            for valor, rotulo in (("", "Todas as regiões"), ("Brasil", "Brasil"), ("Mundo", "Mundo"))
        )
        resultado = "".join(cards) or "<p>Nenhuma manchete disponível para este filtro.</p>"
        pagina = f"""<!doctype html>
<html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Radar de Notícias</title>
<style>
body{{font:16px system-ui;background:#0f172a;color:#e2e8f0;margin:0}}
main{{max-width:960px;margin:auto;padding:28px 18px}}
h1{{font-size:2.5rem;margin:0 0 16px}}
form{{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}}
input,select,button{{font:inherit;padding:8px;border:1px solid #94a3b8;border-radius:6px}}
article{{background:#1e293b;border-radius:8px;padding:16px;margin:10px 0}}
h2{{font-size:1.2rem;margin:6px 0 0}}a{{color:#bae6fd}}small{{color:#cbd5e1}}
</style>
<main>
<h1>Radar de Notícias</h1>
<ul>{''.join(fontes)}</ul>
<form action="/" method="get">
<input name="q" value="{escape(busca, quote=True)}" aria-label="Buscar manchetes" placeholder="Buscar manchetes">
<select name="regiao" aria-label="Região">{opcoes}</select>
<button>Filtrar</button>
</form>
<p>{len(linhas)} manchetes</p>
{resultado}
</main></html>"""
        self.responder(200, "text/html; charset=utf-8", pagina)

    def responder(self, codigo, tipo, texto):
        corpo = texto.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; "
                         "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(corpo)


if __name__ == "__main__":
    Thread(target=atualizar, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), Painel).serve_forever()
