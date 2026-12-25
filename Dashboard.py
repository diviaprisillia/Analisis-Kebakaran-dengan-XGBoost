import streamlit as st
import pandas as pd
import numpy as np
import folium
from folium.plugins import MarkerCluster, HeatMap
from streamlit_folium import folium_static
from folium import IFrame
import plotly.express as px
import datetime
import os
import chardet
import re

st.set_page_config(page_title="🔥 Dashboard Kebakaran Surabaya", layout="wide")
st.title("🔥 Dashboard Kebakaran Surabaya 2024")
st.markdown("Dashboard interaktif untuk memantau kejadian kebakaran berdasarkan lokasi, subjenis, dan dampaknya.")

def extract_street_info(lokasi_text):
    """Extract street name and number from location text"""
    if pd.isna(lokasi_text) or lokasi_text == "":
        return None, None
    text = str(lokasi_text).upper()
    
    # Patterns to match street names
    jalan_patterns = [
        r'JL\.?\s*([A-Z\s\d\.]+?)(?:\s*NO\.?\s*\d+|,|$)',
        r'JALAN\s+([A-Z\s\d\.]+?)(?:\s*NO\.?\s*\d+|,|$)',
        r'JLN\.?\s*([A-Z\s\d\.]+?)(?:\s*NO\.?\s*\d+|,|$)',
    ]
    
    street_name = None
    for pattern in jalan_patterns:
        match = re.search(pattern, text)
        if match:
            street_name = match.group(1).strip()
            break
    
    # Extract street number
    no_pattern = r'NO\.?\s*(\d+[A-Z]?)'
    no_match = re.search(no_pattern, text)
    street_number = no_match.group(1) if no_match else None
    
    return street_name, street_number

@st.cache_data
def load_data(file_path='DataKebakaran2024.csv'):
    """Load data from CSV file with proper encoding detection"""
    if os.path.exists(file_path):
        try:
            # Detect encoding
            with open(file_path, 'rb') as f:
                raw_data = f.read()
                encoding = chardet.detect(raw_data)['encoding']
            
            # Load CSV
            df = pd.read_csv(file_path, encoding=encoding)

            # Buat kolom RESPON_DETIK dari 'WAKTU RESPON'
            if 'WAKTU RESPON' in df.columns:
                df['RESPON_DETIK'] = pd.to_timedelta(df['WAKTU RESPON'], errors='coerce').dt.total_seconds()
            else:
                df['RESPON_DETIK'] = None

            # Buat kolom LEVEL_RISIKO berdasarkan KORBAN TERDAMPAK
            def klasifikasi_risiko(jumlah_korban):
                if jumlah_korban == 0:
                    return 'Rendah'
                elif jumlah_korban <= 3:
                    return 'Sedang'
                else:
                    return 'Tinggi'

            if 'KORBAN TERDAMPAK' in df.columns:
                df['LEVEL_RISIKO'] = df['KORBAN TERDAMPAK'].apply(klasifikasi_risiko)

            # Process date column
            df['TANGGAL'] = pd.to_datetime(df['TANGGAL'], errors='coerce', dayfirst=True)

            # Fill missing values
            df.fillna({"LOKASI": "", "KELURAHAN": "", "KECAMATAN": "", "SUB JENIS": "LAINNYA"}, inplace=True)

            # Convert numeric columns
            numeric_cols = ['L', 'P', '0-5', '6-18', '19-44', '45-100',
                            'SURABAYA', 'NON SURABAYA', 'TIDAK DIKETAHUI',
                            'KORBAN TERDAMPAK', 'KORBAN LUKA', 'KORBAN MENINGGAL',
                            'latitude', 'longitude']
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

            return df
        except Exception as e:
            st.error(f"Error loading file: {str(e)}")
            return pd.DataFrame()
    else:
        st.error(f"File {file_path} tidak ditemukan.")
        return pd.DataFrame()


def process_coordinates(df):
    """Process coordinates and add validation"""
    df_result = df.copy()

    if 'latitude' in df_result.columns and 'longitude' in df_result.columns:
        df_result['LATITUDE'] = df_result['latitude']
        df_result['LONGITUDE'] = df_result['longitude']
        df_result['COORD_SOURCE'] = 'Data GPS'

        # Validasi koordinat
        surabaya_bounds = {
            'lat_min': -7.4, 'lat_max': -7.1,
            'lon_min': 112.5, 'lon_max': 112.9
        }

        invalid_coords = (
            (df_result['LATITUDE'] < surabaya_bounds['lat_min']) |
            (df_result['LATITUDE'] > surabaya_bounds['lat_max']) |
            (df_result['LONGITUDE'] < surabaya_bounds['lon_min']) |
            (df_result['LONGITUDE'] > surabaya_bounds['lon_max']) |
            (df_result['LATITUDE'] == 0) |
            (df_result['LONGITUDE'] == 0) |
            pd.isna(df_result['LATITUDE']) |
            pd.isna(df_result['LONGITUDE'])
        )

        df_result.loc[invalid_coords, 'COORD_SOURCE'] = 'Koordinat tidak valid'
    else:
        st.warning("Kolom latitude dan longitude tidak ditemukan dalam data")
        df_result['LATITUDE'] = -7.2575
        df_result['LONGITUDE'] = 112.7521
        df_result['COORD_SOURCE'] = 'Koordinat default'

    return df_result

    # File upload section
df = load_data()

# Cek apakah data tersedia
if df.empty:
    st.warning("Data tidak tersedia.")
    st.stop()

# Proses koordinat
df = process_coordinates(df)

st.success("✅ Data berhasil dimuat dan diproses!")

# Process coordinates
with st.spinner("🔄 Memproses koordinat..."):
    df = process_coordinates(df)
    
    # Count valid coordinates
    valid_coords_count = df[
        (df['LATITUDE'] != 0) & 
        (df['LONGITUDE'] != 0) & 
        (~pd.isna(df['LATITUDE'])) & 
        (~pd.isna(df['LONGITUDE'])) &
        (df['COORD_SOURCE'] != 'Koordinat tidak valid')
    ].shape[0]

# Sidebar filters
st.sidebar.header("🔍 Filter Data")

if not df.empty and 'TANGGAL' in df.columns:
    # Date filter
    df_with_date = df.dropna(subset=['TANGGAL'])
    if not df_with_date.empty:
        min_date = df_with_date['TANGGAL'].min().date()
        max_date = df_with_date['TANGGAL'].max().date()
        start_date = st.sidebar.date_input("📅 Tanggal Mulai", min_date)
        end_date = st.sidebar.date_input("📅 Tanggal Akhir", max_date)
    else:
        start_date = datetime.date.today()
        end_date = datetime.date.today()
    
    # Subjenis filter
    if 'SUB JENIS' in df.columns:
        subjenis_options = ['Semua'] + sorted(df['SUB JENIS'].dropna().unique().tolist())
        selected_subjenis = st.sidebar.selectbox("🔥 Subjenis Kebakaran", subjenis_options)
    else:
        selected_subjenis = 'Semua'
    
    # Kecamatan filter
    if 'KECAMATAN' in df.columns:
        kecamatan_options = ['Semua'] + sorted(df['KECAMATAN'].dropna().unique().tolist())
        selected_kecamatan = st.sidebar.selectbox("🏛️ Kecamatan", kecamatan_options)
    else:
        selected_kecamatan = 'Semua'
    
    # Apply filters
    filtered_df = df.copy()
    
    # Date filter
    if not df_with_date.empty:
        filtered_df = filtered_df[
            (filtered_df['TANGGAL'].dt.date >= start_date) & 
            (filtered_df['TANGGAL'].dt.date <= end_date)
        ]
    
    # Subjenis filter
    if selected_subjenis != 'Semua':
        filtered_df = filtered_df[filtered_df['SUB JENIS'] == selected_subjenis]
    
    # Kecamatan filter
    if selected_kecamatan != 'Semua':
        filtered_df = filtered_df[filtered_df['KECAMATAN'] == selected_kecamatan]
else:
    filtered_df = df

# Display summary statistics
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("📊 Total Kejadian", len(filtered_df))
with col2:
    total_korban = filtered_df['KORBAN TERDAMPAK'].sum() if 'KORBAN TERDAMPAK' in filtered_df.columns else 0
    st.metric("👥 Total Korban Terdampak", int(total_korban))
with col3:
    total_luka = filtered_df['KORBAN LUKA'].sum() if 'KORBAN LUKA' in filtered_df.columns else 0
    st.metric("🚑 Korban Luka", int(total_luka))
with col4:
    total_meninggal = filtered_df['KORBAN MENINGGAL'].sum() if 'KORBAN MENINGGAL' in filtered_df.columns else 0
    st.metric("⚰️ Korban Meninggal", int(total_meninggal))

# Create tabs
tab1, tab2, tab3, tab4 = st.tabs(["🗺️ Peta Kejadian", "🔥 Heatmap", "📊 Analisis Data", "📋 Tabel Data"])

with tab1:
    st.subheader("🗺️ Peta Sebaran Kebakaran")
    
    # Map controls
    col1, col2 = st.columns(2)
    with col1:
        map_style = st.selectbox("🎨 Style Peta", 
                                 ['OpenStreetMap', 'CartoDB positron', 'CartoDB dark_matter'])
    with col2:
        cluster_markers = st.checkbox("📍 Cluster Markers", value=True)
    
    # Create map
    center_lat = filtered_df['LATITUDE'].median() if not filtered_df.empty else -7.2575
    center_lon = filtered_df['LONGITUDE'].median() if not filtered_df.empty else 112.7521
    
    m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles=map_style)
    
    # Tentukan container marker: pakai cluster atau langsung ke map
    marker_container = MarkerCluster().add_to(m) if cluster_markers else m

    # Warna berdasarkan subjenis kebakaran
    subjenis_colors = {
        'KEBAKARAN RUMAH': 'red',
        'KEBAKARAN KENDARAAN': 'blue', 
        'KEBAKARAN TEMPAT USAHA': 'green',
        'KEBAKARAN LAHAN': 'orange',
        'KEBAKARAN HUTAN': 'darkgreen',
        'KEBAKARAN GUDANG': 'purple',
        'KEBAKARAN PABRIK': 'darkred'
    }
    
    valid_coords = 0
    for _, row in filtered_df.iterrows():
        lat, lon = row['LATITUDE'], row['LONGITUDE']
        
        # Hanya untuk koordinat yang valid
        if pd.notnull(lat) and pd.notnull(lon) and lat != 0 and lon != 0 and row.get('COORD_SOURCE') != 'Koordinat tidak valid':
            valid_coords += 1
            subjenis = row.get('SUB JENIS', 'LAINNYA')
            color = subjenis_colors.get(subjenis, 'gray')
            coord_source = row.get('COORD_SOURCE', 'Unknown')
            
            # Isi popup tanpa info jalan
            popup_content = f"""
            <div style="width: 300px; font-family: Arial;">
                <b>🔥 {row.get('JENIS KEJADIAN', 'Kebakaran')}</b><br>
                <b>📍 Lokasi:</b> {str(row.get('LOKASI', 'Tidak ada info'))[:60]}{'...' if len(str(row.get('LOKASI', ''))) > 60 else ''}<br>
                <b>🏘️ Kelurahan:</b> {row.get('KELURAHAN', '-')}<br>
                <b>🏛️ Kecamatan:</b> {row.get('KECAMATAN', '-')}<br>
                <b>📅 Tanggal:</b> {row['TANGGAL'].strftime('%d-%m-%Y') if pd.notnull(row.get('TANGGAL')) else '-'}<br>
                <b>🔥 Subjenis:</b> {subjenis}<br>
                <b>👥 Korban Terdampak:</b> {int(row.get('KORBAN TERDAMPAK', 0))}<br>
                <b>🚑 Korban Luka:</b> {int(row.get('KORBAN LUKA', 0))}<br>
                <b>⚰️ Korban Meninggal:</b> {int(row.get('KORBAN MENINGGAL', 0))}<br>
                <b>🎯 Koordinat:</b> {coord_source}<br>
                <small>Lat: {lat:.6f}, Lon: {lon:.6f}</small>
            </div>
            """
            
            iframe = IFrame(popup_content, width=300, height=280)
            popup = folium.Popup(iframe, max_width=350)

            folium.Marker(
                location=[lat, lon],
                popup=popup,
                tooltip=f"🔥 {subjenis} - {row.get('KELURAHAN', 'Unknown')}",
                icon=folium.Icon(color=color, icon='fire', prefix='fa')
            ).add_to(marker_container)
    
    st.success(f"✅ Menampilkan {valid_coords} lokasi kejadian dari {len(filtered_df)} total data")
    folium_static(m, width=1200, height=600)
with tab2:
    st.subheader("🔥 Heatmap Sebaran Kebakaran")
    
    # heatmap
    heat_data = []
    for _, row in filtered_df.iterrows():
        lat, lon = row['LATITUDE'], row['LONGITUDE']
        
        if (pd.notnull(lat) and pd.notnull(lon) and 
            lat != 0 and lon != 0 and 
            row.get('COORD_SOURCE', '') != 'Koordinat tidak valid'):
            weight = max(1, int(row.get('KORBAN TERDAMPAK', 1)))
            heat_data.append([lat, lon, weight])
    
    if heat_data:
        heat_map = folium.Map(
            location=[center_lat, center_lon], 
            zoom_start=12, 
            tiles='CartoDB positron'
        )
        
        HeatMap(heat_data, radius=15, blur=10, max_zoom=1).add_to(heat_map)
        
        st.info(f"🌡️ Heatmap berdasarkan {len(heat_data)} titik kejadian dengan bobot jumlah korban terdampak")
        folium_static(heat_map, width=1200, height=600)
    else:
        st.warning("Tidak ada data dengan koordinat valid untuk heatmap")

with tab3:
    st.markdown("---")
    st.markdown("### \U0001F50D Analisis Visual dari Data Kebakaran")

    if not filtered_df.empty:
        import seaborn as sns
        import matplotlib.pyplot as plt
        from sklearn.metrics import classification_report, confusion_matrix
        from sklearn.preprocessing import LabelEncoder

        # st.set_option('deprecation.showPyplotGlobalUse', False)

        # Histogram waktu respon
        st.subheader("Respon Detik")
        if 'RESPON_DETIK' in df.columns:
            fig, ax = plt.subplots(figsize=(8, 5))
            sns.histplot(df["RESPON_DETIK"], kde=True, ax=ax)
            ax.set_title("Distribusi Waktu Respon (detik)")
            ax.set_xlabel("Waktu Respon")
            ax.set_ylabel("Jumlah Kejadian")
            ax.grid(True)
            st.pyplot(fig)
        else:
            st.warning("Kolom 'RESPON_DETIK' tidak tersedia dalam data.")

        # Countplot kecamatan
        if 'KECAMATAN' in filtered_df.columns:
            st.subheader("Jumlah Kejadian per Kecamatan")
            fig, ax = plt.subplots(figsize=(10, 4))
            sns.countplot(data=filtered_df, y='KECAMATAN', order=filtered_df['KECAMATAN'].value_counts().index, ax=ax)
            ax.set_title("Jumlah Kejadian per Kecamatan")
            ax.set_xlabel("Jumlah Kejadian")
            ax.set_ylabel("Kecamatan")
            st.pyplot(fig)

        # Countplot subjenis
        if 'SUB JENIS' in filtered_df.columns:
            st.subheader("Jumlah Kejadian per Sub Jenis")
            fig, ax = plt.subplots(figsize=(8, 5))
            sns.countplot(data=filtered_df, y='SUB JENIS', palette="pastel", ax=ax)
            ax.set_title("Jumlah Kejadian per Sub Jenis")
            st.pyplot(fig)

        # Barplot waktu respon per level risiko
        if 'RESPON_DETIK' in filtered_df.columns and 'LEVEL_RISIKO' in filtered_df.columns:
            st.subheader("Rata-rata Waktu Respon per Level Risiko")
            fig, ax = plt.subplots(figsize=(10, 6))
            sns.barplot(data=filtered_df, x='RESPON_DETIK', y='LEVEL_RISIKO', palette="Set2", ci="sd", ax=ax)
            ax.set_title("Rata-rata Waktu Respon per Level Risiko")
            st.pyplot(fig)
        else:
            st.warning("Kolom 'RESPON_DETIK' dan/atau 'LEVEL_RISIKO' tidak tersedia.")


        # Heatmap korelasi
        st.subheader("Peta Korelasi antar Variabel Numerik (Korban Saja)")

        # Daftar kolom yang akan ditampilkan di heatmap
        columns_for_corr = [
            'L', 'P', '0-5', '6-18', '19-44', '45-100',
            'SURABAYA', 'NON SURABAYA', 'TIDAK DIKETAHUI',
            'KORBAN TERDAMPAK', 'KORBAN LUKA', 'KORBAN MENINGGAL'
        ]

        # Pastikan kolom-kolom ini ada di dataframe
        available_columns = [col for col in columns_for_corr if col in filtered_df.columns]

        # Buat heatmap
        if available_columns:
            fig, ax = plt.subplots(figsize=(10, 6))
            sns.heatmap(
                filtered_df[available_columns].corr(),
                annot=True,
                cmap='coolwarm',
                fmt=".2f",
                ax=ax
            )
            ax.set_title("Peta Korelasi antar Variabel Numerik (Korban Saja)")
            st.pyplot(fig)
        else:
            st.warning("Tidak ada kolom numerik yang sesuai untuk ditampilkan dalam korelasi.")

with tab4:
    st.subheader("📋 Tabel Data Kejadian")
    
    if not filtered_df.empty:
        # Display options
        show_all_columns = st.checkbox("Tampilkan semua kolom", value=False)
        
        if show_all_columns:
            display_df = filtered_df
        else:
            # Select key columns to display
            key_columns = ['TANGGAL', 'JENIS KEJADIAN', 'SUB JENIS', 'KECAMATAN', 
                          'KELURAHAN', 'LOKASI', 'KORBAN TERDAMPAK', 'KORBAN LUKA', 
                          'KORBAN MENINGGAL', 'COORD_SOURCE']
            available_columns = [col for col in key_columns if col in filtered_df.columns]
            display_df = filtered_df[available_columns]
        
        st.dataframe(
            display_df.reset_index(drop=True), 
            use_container_width=True,
            height=400
        )
        
        # Download button
        csv = filtered_df.to_csv(index=False)
        st.download_button(
            label="📥 Download Data sebagai CSV",
            data=csv,
            file_name=f"kebakaran_surabaya_filtered_{datetime.date.today()}.csv",
            mime="text/csv"
        )
    else:
        st.warning("Tidak ada data untuk ditampilkan")