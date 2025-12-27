import streamlit as st
import pandas as pd
import requests
import matplotlib.pyplot as plt

# -----------------------------------------------------------------------------
# 1. CONFIGURACIÓN DE LA PÁGINA
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Establecimientos de Salud",
    layout="wide",
    initial_sidebar_state="expanded"
)

plt.style.use('ggplot')

# -----------------------------------------------------------------------------
# 2. CARGA DE DATOS
# -----------------------------------------------------------------------------
@st.cache_data(show_spinner=True)
def load_all_data():
    RESOURCE_ID = "2c44d782-3365-44e3-aefb-2c8b8363a1bc"
    URL = "https://datos.gob.cl/api/3/action/datastore_search"
    
    params = {"resource_id": RESOURCE_ID, "limit": 300000}
    
    try:
        response = requests.get(URL, params=params, timeout=30)
        response.raise_for_status()
        
        df = pd.DataFrame(response.json()["result"]["records"])
        
        # --- LIMPIEZA DE FORMATOS ---
        
        # 1. Limpieza de Urgencia
        if 'TieneServicioUrgencia' in df.columns:
            df['TieneServicioUrgencia'] = df['TieneServicioUrgencia'].astype(str).str.strip().str.upper()

        # 2. Limpieza de Textos
        df['TipoViaGlosa'] = df['TipoViaGlosa'].fillna('')
        df['NombreVia'] = df['NombreVia'].fillna('')
        df['Numero'] = df['Numero'].fillna('')
        df['Direccion_Completa'] = (df['TipoViaGlosa'] + " " + df['NombreVia'] + " " + df['Numero']).str.replace('  ', ' ').str.strip()
        
        # 3. Coordenadas
        df['Latitud'] = pd.to_numeric(df['Latitud'], errors='coerce')
        df['Longitud'] = pd.to_numeric(df['Longitud'], errors='coerce')
        
        # 4. Estado Operativo
        def determinar_estado(row):
            return "ABIERTO 24/7 (Urgencia)" if row['TieneServicioUrgencia'] == "SI" else "HORARIO HÁBIL (Verificar)"
        
        df['Estado_Operativo'] = df.apply(determinar_estado, axis=1)
        
        # 5. Genera enlace Google Maps
        def generar_link_google(row):
            base_url = "https://www.google.com/maps/search/?api=1&query="
            
            if row['Direccion_Completa'] and len(row['Direccion_Completa']) > 3:
                query = f"{row['EstablecimientoGlosa']}, {row['Direccion_Completa']}, {row['ComunaGlosa']}"
                return base_url + query.replace(" ", "+").replace("#", "")
            
            elif pd.notnull(row['Latitud']) and pd.notnull(row['Longitud']):
                return base_url + f"{row['Latitud']},{row['Longitud']}"
            
            else:
                return None

        df['Enlace_Maps'] = df.apply(generar_link_google, axis=1)
        
        return df

    except Exception as e:
        st.error(f"Error al cargar datos: {e}")
        return pd.DataFrame()

# Carga inicial
df_total = load_all_data()

# -----------------------------------------------------------------------------
# 3. BARRA LATERAL
# -----------------------------------------------------------------------------
st.title("Establecimientos Red Pública Sanitaria Nacional")
st.markdown("**Fuente de Datos:** API de Datos Abiertos del Gobierno de Chile.")

if df_total.empty:
    st.stop()

with st.sidebar:
    st.header("Filtros de búsqueda")
    st.info(f"Cantidad de establecimientos: **{len(df_total):,}**")
    
    # Filtro 1: Región
    lista_regiones = sorted(df_total['RegionGlosa'].unique())
    opciones_region = ["Todas las Regiones"] + lista_regiones
    region_sel = st.selectbox("Seleccionar Región", opciones_region, index=0)
    
    if region_sel == "Todas las Regiones":
        df_base = df_total.copy()
    else:
        df_base = df_total[df_total['RegionGlosa'] == region_sel]

    # Filtro 2: Comuna
    comunas = sorted(df_base['ComunaGlosa'].unique())
    comuna_sel = st.multiselect("Seleccionar Comuna", comunas, placeholder="Todas las comunas")
    
    # Filtro 3: Tipo
    tipos = sorted(df_base['TipoEstablecimientoGlosa'].unique())
    tipo_sel = st.multiselect("Tipo de Recinto", tipos, placeholder="Todos los tipos")

    # Filtro 4: Urgencia
    st.markdown("---")
    st.write("**¿Tiene Urgencia?**")
    urgencia_sel = st.radio("Filtro Urgencia", ["Todos", "SI", "NO"], index=0, horizontal=True, label_visibility="collapsed")

# -----------------------------------------------------------------------------
# 4. APLICACIÓN DE FILTROS LÓGICOS
# -----------------------------------------------------------------------------
df_final = df_base.copy()

if comuna_sel:
    df_final = df_final[df_final['ComunaGlosa'].isin(comuna_sel)]

if tipo_sel:
    df_final = df_final[df_final['TipoEstablecimientoGlosa'].isin(tipo_sel)]

if urgencia_sel != "Todos":
    df_final = df_final[df_final['TieneServicioUrgencia'] == urgencia_sel]

# -----------------------------------------------------------------------------
# 5. DASHBOARD
# -----------------------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)
total_v = len(df_final)
total_u = len(df_final[df_final['TieneServicioUrgencia'] == 'SI'])
pct_u = (total_u / total_v * 100) if total_v > 0 else 0

k1.metric("Recintos en Vista (Global)", f"{total_v:,}")
k2.metric("Con Urgencia (24/7)", f"{total_u} ({pct_u:.1f}%)")
k3.metric("Comunas Cubiertas", df_final['ComunaGlosa'].nunique())
label_region = "Chile" if region_sel == "Todas las Regiones" else region_sel
k4.metric("Zona Geográfica", label_region)

st.divider()

tab_mapa, tab_graficos, tab_datos = st.tabs([
    "Geolocalización en Mapa", 
    "Análisis Estadístico", 
    "Base de Datos Completa"
])

def highlight_estado(val):
    color = ''
    if 'ABIERTO' in str(val):
        color = 'background-color: #d4edda; color: #155724'
    elif 'HORARIO' in str(val):
        color = 'background-color: #fff3cd; color: #856404'
    return color

# --- PESTAÑA 1: MAPA ---
with tab_mapa:
    st.subheader(f"Mapa de Infraestructura: {label_region}")
    
    map_data = df_final.dropna(subset=['Latitud', 'Longitud'])
    map_data_clean = map_data[
        (map_data['Latitud'] <= -17.0) & (map_data['Latitud'] >= -60.0) & 
        (map_data['Longitud'] <= -66.0) & (map_data['Longitud'] >= -76.0)
    ]
    
    registros_ocultos = len(df_final) - len(map_data_clean)
    
    if not map_data_clean.empty:
        map_data_clean = map_data_clean.rename(columns={'Latitud': 'latitude', 'Longitud': 'longitude'})
        
        st.map(map_data_clean, zoom=None)
        
        if registros_ocultos > 0:
            st.info(f"Nota: El mapa muestra la zona continental. {registros_ocultos} recintos (insulares o sin GPS) están disponibles en la tabla inferior.")
        
        st.markdown("Los enlaces a continuación buscan la **dirección exacta** en Google Maps para mayor precisión.")
        
        st.dataframe(
            map_data_clean[['EstablecimientoGlosa', 'Direccion_Completa', 'ComunaGlosa', 'Estado_Operativo', 'Enlace_Maps']].style.map(highlight_estado, subset=['Estado_Operativo']),
            column_config={
                "Enlace_Maps": st.column_config.LinkColumn("Ubicación", display_text="Google Maps"),
                "Estado_Operativo": "Estado Estimado",
                "EstablecimientoGlosa": "Nombre Oficial",
                "Direccion_Completa": "Dirección",
                "ComunaGlosa": "Comuna"
            },
            hide_index=True
        )
    else:
        st.warning("No hay coordenadas GPS válidas dentro de Chile Continental para los filtros actuales.")

# --- PESTAÑA 2: GRÁFICOS ---
with tab_graficos:
    col_g1, col_g2 = st.columns(2)
    
    with col_g1:
        st.markdown("##### Nivel de Complejidad")
        counts_comp = df_final['NivelComplejidadEstabGlosa'].value_counts()
        if not counts_comp.empty:
            fig1, ax1 = plt.subplots(figsize=(6, 5))
            ax1.pie(counts_comp, labels=None, autopct='%1.1f%%', startangle=140, pctdistance=0.85, colors=plt.cm.Pastel1.colors)
            fig1.gca().add_artist(plt.Circle((0,0),0.70,fc='white'))
            ax1.legend(counts_comp.index, loc="center", bbox_to_anchor=(0.5, -0.1))
            st.pyplot(fig1)
        else:
            st.info("Sin datos.")

    with col_g2:
        st.markdown("##### Top 10 Comunas")
        counts_com = df_final['ComunaGlosa'].value_counts().head(10)
        if not counts_com.empty:
            fig2, ax2 = plt.subplots(figsize=(6, 5))
            counts_com.plot(kind='bar', color='#3498db', ax=ax2)
            ax2.set_xlabel("Comuna")
            ax2.tick_params(axis='x', rotation=45)
            plt.tight_layout()
            st.pyplot(fig2)
        else:
            st.info("Sin datos.")

# --- PESTAÑA 3: DATOS ---
with tab_datos:
    st.subheader("Explorador de Datos Completo")
    st.dataframe(df_final)