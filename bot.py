import json
import re
import time
import datetime
import cloudscraper
from bs4 import BeautifulSoup
import requests
import schedule

# -----------------------------------------------------------------------------
# 1. SCRAPING COM PRECISÃO DE PREÇO À VISTA
# -----------------------------------------------------------------------------
def capturar_menor_preco(url):
    try:
        scraper = cloudscraper.create_scraper(
            browser={'browser': 'chrome', 'platform': 'windows', 'mobile': False}
        )
        response = scraper.get(url, timeout=15)
        if response.status_code != 200:
            return None

        soup = BeautifulSoup(response.text, 'html.parser')

        # Estratégia 1: Meta Tags Oficiais
        meta_preco = (
            soup.find('meta', property='product:price:amount') or
            soup.find('meta', property='og:price:amount') or
            soup.find('meta', {'name': 'twitter:data1'})
        )
        if meta_preco and meta_preco.get('content'):
            try:
                val = float(meta_preco['content'].replace(',', '.'))
                if val > 50:
                    return val
            except ValueError:
                pass

        # Estratégia 2: JSON-LD
        for script in soup.find_all('script', type='application/ld+json'):
            if script.string:
                try:
                    data = json.loads(script.string)
                    if isinstance(data, dict):
                        offers = data.get('offers', {})
                        if isinstance(offers, dict) and 'price' in offers:
                            return float(offers['price'])
                        elif isinstance(offers, list) and len(offers) > 0 and 'price' in offers[0]:
                            return float(offers[0]['price'])
                except Exception:
                    continue

        # Estratégia 3: Limpeza de parcelas
        html_limpo = re.sub(r'\d{1,2}\s?x\s?de\s?R\$\s?\d{1,3}(?:\.\d{3})*,\d{2}', '', response.text, flags=re.IGNORECASE)
        soup_limpo = BeautifulSoup(html_limpo, 'html.parser')
        padrao_preco = re.compile(r'R\$\s?(\d{1,3}(?:\.\d{3})*,\d{2})')
        matches = padrao_preco.findall(soup_limpo.get_text())
        
        precos_validos = [float(m.replace('.', '').replace(',', '.')) for m in matches if float(m.replace('.', '').replace(',', '.')) > 250]
        return min(precos_validos) if precos_validos else None

    except Exception as e:
        print(f"Erro ao capturar {url}: {e}")
        return None

# -----------------------------------------------------------------------------
# 2. SISTEMA DE HISTÓRICO DE PREÇOS
# -----------------------------------------------------------------------------
def salvar_historico(nome_produto, preco):
    arquivo = "historico_precos.json"
    historico = {}
    
    try:
        with open(arquivo, "r", encoding="utf-8") as f:
            historico = json.load(f)
    except FileNotFoundError:
        historico = {}

    if nome_produto not in historico:
        historico[nome_produto] = []

    data_hoje = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    historico[nome_produto].append({"data": data_hoje, "preco": preco})

    # Mantém apenas os últimos 50 registros por produto para economizar memória
    historico[nome_produto] = historico[nome_produto][-50:]

    with open(arquivo, "w", encoding="utf-8") as f:
        json.dump(historico, f, indent=4, ensure_ascii=False)

# -----------------------------------------------------------------------------
# 3. NOTIFICAÇÕES COM COOLDOWN (ANTI-SPAM)
# -----------------------------------------------------------------------------
def enviar_notificacao_ntfy(canal_ntfy, titulo, mensagem, url):
    if not canal_ntfy:
        return
    try:
        requests.post(
            f"https://ntfy.sh/{canal_ntfy}",
            data=f"{mensagem}\n\nLink: {url}".encode('utf-8'),
            headers={"Title": titulo.encode('utf-8'), "Priority": "high", "Tags": "rotating_light,shopping"},
            timeout=10
        )
    except Exception as e:
        print(f"Erro ao enviar ntfy: {e}")

def pode_notificar(produto, preco_final):
    """Regra de Cooldown: Evita spam no celular"""
    agora = time.time()
    ultimo_envio = produto.get("ultimo_envio_timestamp", 0)
    ultimo_preco = produto.get("ultimo_preco_notificado", 0.0)

    # Condição A: Passaram 24 horas (86400 segundos) desde a última notificação
    passou_24h = (agora - ultimo_envio) > 86400
    
    # Condição B: O preço caiu AINDA MAIS em relação ao último alerta enviado
    preco_caiu_mais = (ultimo_preco > 0) and (preco_final < ultimo_preco)

    if ultimo_envio == 0 or passou_24h or preco_caiu_mais:
        produto["ultimo_envio_timestamp"] = agora
        produto["ultimo_preco_notificado"] = preco_final
        return True
    
    return False

# -----------------------------------------------------------------------------
# 4. EXECUÇÃO DO MONITORAMENTO
# -----------------------------------------------------------------------------
def verificar_produtos():
    print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] Checando preços...")
    try:
        with open("produtos.json", "r", encoding="utf-8") as f:
            dados = json.load(f)
    except FileNotFoundError:
        return

    produtos = dados.get("produtos", [])
    canal_ntfy = dados.get("canal_ntfy", "")

    for p in produtos:
        preco_capturado = capturar_menor_preco(p["url"])
        
        if preco_capturado:
            p["preco_atual"] = preco_capturado
            salvar_historico(p["nome"], preco_capturado)
            
            cupom = p.get("desconto_cupom", 0.0)
            preco_final = preco_capturado - cupom

            if preco_final <= p["preco_alvo"]:
                if pode_notificar(p, preco_final):
                    print(f"🚨 OFERTA: {p['nome']} -> R$ {preco_final:.2f}")
                    if canal_ntfy:
                        msg = (
                            f"Produto: {p['nome']}\n"
                            f"Preço Encontrado: R$ {preco_capturado:,.2f}\n"
                            f"Cupom Abatido: R$ {cupom:,.2f}\n"
                            f"PREÇO FINAL: R$ {preco_final:,.2f}\n"
                            f"Preço Alvo: R$ {p['preco_alvo']:,.2f}"
                        ).replace(",", "X").replace(".", ",").replace("X", ".")
                        enviar_notificacao_ntfy(canal_ntfy, "🚨 PROMOÇÃO NO RADAR!", msg, p["url"])

    with open("produtos.json", "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)

# Loop de Agendamento (Roda em segundo plano a cada 30 minutos)
def iniciar_agendador():
    schedule.every(30).minutes.do(verificar_produtos)
    verificar_produtos() # Executa uma vez ao iniciar
    while True:
        schedule.run_pending()
        time.sleep(1)

if __name__ == "__main__":
    iniciar_agendador()