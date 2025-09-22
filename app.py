
import streamlit as st
import pandas as pd
import sqlite3
from io import BytesIO
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
import plotly.express as px

st.set_page_config(page_title="Folha & DRE v7.13", layout="wide")
DB = "folha_v7_13.db"

def get_conn():
    return sqlite3.connect(DB, check_same_thread=False)

def init_db():
    conn = get_conn(); c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS employees (
                 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, cpf TEXT, role TEXT,
                 admission TEXT, salary_bruto REAL, dependents INTEGER DEFAULT 0, benefits REAL DEFAULT 0, other_deductions REAL DEFAULT 0)""")
    c.execute("""CREATE TABLE IF NOT EXISTS services (
                 id INTEGER PRIMARY KEY AUTOINCREMENT, description TEXT, value REAL, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS products (
                 id INTEGER PRIMARY KEY AUTOINCREMENT, description TEXT, quantity INTEGER DEFAULT 0, unit_value REAL DEFAULT 0, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS sales (
                 id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, ref TEXT, qty INTEGER, unit_value REAL, total REAL,
                 icms REAL, pis REAL, cofins REAL, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS costs (
                 id INTEGER PRIMARY KEY AUTOINCREMENT, description TEXT, amount REAL, kind TEXT, created_at TEXT)""")
    conn.commit(); conn.close()

init_db()

# Tax rates (example Lucro Real)
ALIQUOTAS = {"ICMS":0.18,"PIS":0.0165,"COFINS":0.076,"IRPJ":0.15,"IRPJ_AD":0.10,"CSLL":0.09}

def money(v):
    try: return f"R$ {v:,.2f}".replace(',', 'X').replace('.', ',').replace('X','.')
    except: return "R$ 0,00"

def generate_dre():
    conn=get_conn()
    sales=pd.read_sql_query("SELECT * FROM sales",conn)
    costs=pd.read_sql_query("SELECT * FROM costs",conn)
    conn.close()
    receita_bruta=sales["total"].sum() if not sales.empty else 0
    icms=sales["icms"].sum() if not sales.empty else 0
    pis=sales["pis"].sum() if not sales.empty else 0
    cofins=sales["cofins"].sum() if not sales.empty else 0
    receita_liquida=receita_bruta-(icms+pis+cofins)
    custos=costs["amount"].sum() if not costs.empty else 0
    lucro_bruto=receita_liquida-custos
    despesas=0 # simplificado: custos = despesas
    lucro_operacional=lucro_bruto-despesas
    irpj=lucro_operacional*ALIQUOTAS["IRPJ"]
    if lucro_operacional>20000: irpj+=(lucro_operacional-20000)*ALIQUOTAS["IRPJ_AD"]
    csll=lucro_operacional*ALIQUOTAS["CSLL"]
    lucro_liquido=lucro_operacional-(irpj+csll)
    dre={"Receita Bruta":receita_bruta,"(-) ICMS":-icms,"(-) PIS":-pis,"(-) COFINS":-cofins,
         "Receita Líquida":receita_liquida,"(-) Custos":-custos,"Lucro Bruto":lucro_bruto,
         "Despesas Operacionais":-despesas,"Lucro Operacional":lucro_operacional,
         "(-) IRPJ":-irpj,"(-) CSLL":-csll,"Lucro Líquido do Exercício":lucro_liquido}
    return dre

def generate_dre_pdf(dre):
    buffer=BytesIO()
    doc=SimpleDocTemplate(buffer,pagesize=A4,rightMargin=12*mm,leftMargin=12*mm,topMargin=12*mm,bottomMargin=12*mm)
    elems=[Paragraph("DRE - Demonstração do Resultado do Exercício", ParagraphStyle('title',fontSize=14,alignment=1,textColor=colors.HexColor("#0B5FFF"))),Spacer(1,6)]
    rows=[["Item","Valor"]]
    for k,v in dre.items():
        rows.append([k,money(v)])
    t=Table(rows,colWidths=[100*mm,60*mm])
    t.setStyle(TableStyle([("GRID",(0,0),(-1,-1),0.25,colors.grey),("BACKGROUND",(0,0),(1,0),colors.HexColor("#0B5FFF")),("TEXTCOLOR",(0,0),(1,0),colors.white)]))
    elems.append(t)
    doc.build(elems); buffer.seek(0); return buffer

st.title("Folha & DRE - v7.13 (Lucro Real)")

tabs=st.tabs(["🛒 Vendas","⚙ Custos","📘 DRE","📊 Indicadores"])

with tabs[0]:
    st.header("Registrar venda com impostos")
    with st.form("f_sale",clear_on_submit=True):
        kind=st.selectbox("Tipo",["Produto","Serviço"])
        ref=st.text_input("Descrição")
        qty=st.number_input("Qtd",min_value=1,step=1)
        unit=st.number_input("Valor unitário",min_value=0.0,step=0.01)
        if st.form_submit_button("Salvar"):
            total=qty*unit
            icms=total*ALIQUOTAS["ICMS"]
            pis=total*ALIQUOTAS["PIS"]
            cofins=total*ALIQUOTAS["COFINS"]
            conn=get_conn();c=conn.cursor()
            c.execute("INSERT INTO sales(kind,ref,qty,unit_value,total,icms,pis,cofins,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                      (kind,ref,qty,unit,total,icms,pis,cofins,datetime.now().strftime('%Y-%m-%d')))
            conn.commit(); conn.close(); st.success("Venda registrada")
    df=pd.read_sql_query("SELECT * FROM sales",get_conn())
    st.dataframe(df)

with tabs[1]:
    st.header("Custos")
    with st.form("f_cost",clear_on_submit=True):
        desc=st.text_input("Descrição")
        val=st.number_input("Valor",min_value=0.0,step=0.01)
        if st.form_submit_button("Salvar Custo"):
            conn=get_conn();c=conn.cursor();c.execute("INSERT INTO costs(description,amount,kind,created_at) VALUES (?,?,?,?)",(desc,val,"Fixo",datetime.now().strftime('%Y-%m-%d')));conn.commit();conn.close();st.success("Custo salvo")
    st.dataframe(pd.read_sql_query("SELECT * FROM costs",get_conn()))

with tabs[2]:
    st.header("DRE")
    dre=generate_dre()
    for k,v in dre.items():
        st.write(f"**{k}**: {money(v)}")
    pdf=generate_dre_pdf(dre)
    st.download_button("📥 Baixar DRE (PDF)",data=pdf.getvalue(),file_name="dre.pdf",mime="application/pdf")

with tabs[3]:
    st.header("Indicadores")
    dre=generate_dre()
    receita=dre["Receita Líquida"]
    lucro=dre["Lucro Líquido do Exercício"]
    margem=(lucro/receita*100) if receita>0 else 0
    st.metric("Margem de Lucro",f"{margem:.2f}%")
    investimento=st.number_input("Investimento inicial",min_value=0.0,step=100.0)
    if investimento>0 and lucro>0:
        payback=investimento/lucro
        st.metric("Payback simples (anos)",f"{payback:.1f}")
