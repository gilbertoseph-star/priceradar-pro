import streamlit as st
import json
import os
import plotly.graph_objects as go
import pandas as pd
from bot import capturar_menor_preco, verificar_produtos

st.set_page_config(page_title="PriceRadar PRO", page_icon="⚡", layout="wide")

def carregar_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, "r", encoding="utf-8") as f:
        return json.load(f)

def salvar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=4, ensure_ascii=False)

dados = carregar_json("produtos.json", {"canal_ntfy": "", "produtos": []})
historico = carregar_json("historico_precos.json", {})

# CSS PRO
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;800&display=swap');
    html, body, [class*="css"] { font-family: 'Plus Jakarta Sans', sans-serif; }
    .stApp { background-color: #F8FAFC; color: #0F172A; }
    .navbar-container {
        background: #0F172A; padding: 18px 32px; border-radius: 16px;
        display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px;
    }
    .navbar-title { color: #FFFFFF; font-size: 22px; font-weight: 800; }
    .kpi-card { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px; padding: 18px; }
    .product-box { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 16px; padding: 20px; margin-bottom: 15px; }
    .product-box-promo { border: 1px solid #10B981 !important; background: #ECFDF5 !important; }
    </style>
""", unsafe_allow_html=True)

st.markdown('<div class="navbar-container"><div class="navbar-title">⚡ PriceRadar PRO</div></div>', unsafe_allow_html=True)

# KPIs
produtos = dados.get("produtos", [])
promos = sum(1 for p in produtos if (p.get("preco_atual", 0) - p.get("desconto_cupom", 0)) > 0 and (p.get("preco_atual", 0) - p.get("desconto_cupom", 0)) <= p["preco_alvo"])

k1, k2, k3 = st.columns(3)
k1.markdown(f'<div class="kpi-card"><b>Monitored Items</b><h2>{len(produtos)}</h2></div>', unsafe_allow_html=True)
k2.markdown(f'<div class="kpi-card"><b>Active Deals</b><h2 style="color:#059669">{promos}</h2></div>', unsafe_allow_html=True)
with k3:
    if st.button("🚀 Checar Preços Agora", use_container_width=True, type="primary"):
        with st.spinner("Atualizando..."):
            verificar_produtos()
            st.rerun()

st.write("")

tab1, tab2, tab3, tab4 = st.tabs(["📊 Monitoramento", "📈 Histórico & Gráficos", "➕ Adicionar Produto", "⚙️ Configurações Mobile"])

# ABA 1: MONITORAMENTO
with tab1:
    if not produtos:
        st.info("Nenhum produto cadastrado.")
    else:
        for idx, p in enumerate(produtos):
            p_atual = p.get("preco_atual", 0.0)
            cupom = p.get("desconto_cupom", 0.0)
            p_final = p_atual - cupom if p_atual else 0.0
            atingiu = p_final > 0 and p_final <= p["preco_alvo"]

            style = "product-box-promo" if atingiu else "product-box"
            st.markdown(f"""
                <div class="{style}">
                    <h4>{p['nome']}</h4>
                    <p>Meta: <b>R$ {p['preco_alvo']:,.2f}</b> | Atual à Vista: <b>R$ {p_atual:,.2f}</b> | Final com Cupom: <b style="color:#059669">R$ {p_final:,.2f}</b></p>
                </div>
            """.replace(",", "X").replace(".", ",").replace("X", "."), unsafe_allow_html=True)

            c1, c2 = st.columns([4, 1])
            with c1: st.link_button("🔗 Ir para Loja", p["url"])
            with c2:
                if st.button("🗑️ Remover", key=f"del_{idx}"):
                    dados["produtos"].pop(idx)
                    salvar_json("produtos.json", dados)
                    st.rerun()

# ABA 2: GRÁFICOS DE HISTÓRICO DE PREÇO
with tab2:
    st.subheader("📈 Análise e Histórico de Cotações")
    if not historico:
        st.info("Os dados do gráfico serão gerados conforme as checagens forem sendo executadas.")
    else:
        prod_selecionado = st.selectbox("Selecione o produto para analisar:", list(historico.keys()))
        if prod_selecionado and historico[prod_selecionado]:
            df = pd.DataFrame(historico[prod_selecionado])
            
            # Gráfico Plotly
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=df['data'], y=df['preco'], mode='lines+markers', name='Preço à vista', line=dict(color='#2563EB', width=3)))
            fig.update_layout(title=f"Variação de Preço: {prod_selecionado}", xaxis_title="Data/Hora", yaxis_title="Preço (R$)", template="plotly_white")
            st.plotly_chart(fig, use_container_width=True)

# ABA 3: ADICIONAR
with tab3:
    with st.form("form_add"):
        nome = st.text_input("Nome")
        url = st.text_input("URL")
        alvo = st.number_input("Preço Alvo", min_value=1.0, value=1000.0)
        cupom = st.number_input("Cupom R$", min_value=0.0, value=0.0)
        if st.form_submit_button("Salvar"):
            dados["produtos"].append({"nome": nome, "url": url, "preco_alvo": alvo, "desconto_cupom": cupom, "preco_atual": 0.0})
            salvar_json("produtos.json", dados)
            st.success("Adicionado!")
            st.rerun()

# ABA 4: CONFIG NTFY
with tab4:
    canal = st.text_input("Canal ntfy", value=dados.get("canal_ntfy", ""))
    if st.button("Salvar Canal"):
        dados["canal_ntfy"] = canal
        salvar_json("produtos.json", dados)
        st.success("Salvo!")