import streamlit as st
import pandas as pd
from supabase import create_client, Client
import urllib.parse

# 1. CONEXÃO COM SUPABASE (BUSCANDO DOS SECRETS)
@st.cache_resource
def init_connection():
    url = st.secrets["supabase"]["url"]
    key = st.secrets["supabase"]["key"]
    return create_client(url, key)

supabase = init_connection()

# 2. FUNÇÕES DE DADOS
def get_data():
    # Busca dados da preventiva e faz join com a frota
    response = supabase.table("preventivas").select("*, frota(placa, motorista, km_atual)").execute()
    return pd.json_normalize(response.data)

def update_maintenance(placa, descricao, novo_km, km_registro):
    # Atualiza a próxima troca
    supabase.table("preventivas").update({"km_proxima_troca": novo_km}).match({"placa_vinculo": placa, "descricao": descricao}).execute()
    # Atualiza o KM atual do veículo
    supabase.table("frota").update({"km_atual": km_registro}).match({"placa": placa}).execute()
    st.cache_resource.clear()

# 3. INTERFACE E SEGURANÇA
st.set_page_config(page_title="MS Transportes - Preventivas", layout="wide")
st.title("🚛 Gestão de Preventivas MS")

if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

# Sidebar de Login
with st.sidebar:
    if not st.session_state.autenticado:
        st.subheader("Acesso Oficina")
        senha = st.text_input("Senha", type="password")
        if st.button("Login"):
            if senha == "MS123":
                st.session_state.autenticado = True
                st.rerun()
            else:
                st.error("Senha inválida")
    else:
        if st.button("Sair/Bloquear"):
            st.session_state.autenticado = False
            st.rerun()

# 4. DASHBOARD PRINCIPAL
try:
    df = get_data()
    
    if df.empty:
        st.warning("⚠️ O banco de dados está conectado, mas não encontramos nenhum dado cadastrado nas tabelas.")
    else:
        # Verifica se as colunas esperadas existem para evitar KeyError
        colunas_necessarias = ['frota.placa', 'frota.km_atual', 'frota.motorista', 'descricao', 'km_proxima_troca']
        if all(col in df.columns for col in colunas_necessarias):
            
            placa_list = df['frota.placa'].unique()
            placa_sel = st.selectbox("Selecione o Veículo", placa_list)
            
            view = df[df['frota.placa'] == placa_sel]
            km_v = view['frota.km_atual'].iloc[0]
            mot_v = view['frota.motorista'].iloc[0]

            col1, col2 = st.columns(2)
            col1.metric("KM Atual", f"{int(km_v):,}".replace(",", "."))
            col2.metric("Motorista", mot_v)

            # Lógica de Cores
            def color_row(row):
                falta = row['km_proxima_troca'] - km_v
                if falta < 0: color = '#ff4b4b' # Vermelho
                elif falta < 1000: color = '#ffeb3b' # Amarelo
                else: color = '#4caf50' # Verde
                return [f'background-color: {color}; color: {"black" if falta < 1000 else "white"}'] * len(row)

            st.subheader("Itens de Manutenção")
            st.dataframe(view[['descricao', 'km_proxima_troca']].style.apply(color_row, axis=1), use_container_width=True)

            # 5. AÇÕES (WHATSAPP E BAIXA)
            vencidos = view[view['km_proxima_troca'] - km_v < 0]
            if not vencidos.empty:
                txt = f"🚨 *MANUTENÇÃO VENCIDA - {placa_sel}*\n" + "\n".join([f"- {r['descricao']}" for _, r in vencidos.iterrows()])
                st.link_button("📲 Notificar via WhatsApp", f"https://wa.me/5567999999999?text={urllib.parse.quote(txt)}")

            if st.session_state.autenticado:
                st.divider()
                st.subheader("🛠️ Dar Baixa em Serviço")
                item_sel = st.selectbox("Peça trocada:", view['descricao'])
                km_servico = st.number_input("KM da Troca:", value=int(km_v))
                if st.button("Confirmar Realização"):
                    update_maintenance(placa_sel, item_sel, km_servico + 20000, km_servico)
                    st.success("Dados atualizados!")
                    st.rerun()
        else:
            st.error(f"Erro de colunas no banco. Colunas encontradas: {list(df.columns)}")

except Exception as e:
    st.error(f"Erro de Conexão ou Dados: {e}") # Isso vai nos mostrar o erro real agora