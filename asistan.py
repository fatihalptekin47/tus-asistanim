import streamlit as st
import sqlite3
import fitz  # PyMuPDF
import datetime
import time 
import pandas as pd
import numpy as np
from PIL import Image
import io
import random

# Bulut veritabanı (PostgreSQL) ve Yerel (SQLite) kilitlenme çözümü için gerekli kütüphaneler
try:
    from sqlalchemy import create_engine, text, event
    from sqlalchemy.engine import Engine
except ImportError:
    st.error("Lütfen terminale şunu yazın: python -m pip install sqlalchemy")

# Plotly kontrolü
try:
    import plotly.express as px
    import plotly.graph_objects as go
except ImportError:
    st.error("Sistemde 'plotly' eksik. Terminale şunları yazın: python -m pip install plotly")

# Cropper kontrolü
try:
    from streamlit_cropper import st_cropper
except ImportError:
    st.info("Gelişmiş kırpma aracı için terminale şunu yazın: python -m pip install streamlit-cropper")

# Takvim kontrolü
try:
    from streamlit_calendar import calendar
except ImportError:
    st.error("Terminale şunu yazıp kurun: python -m pip install streamlit-calendar")
# 
# ================== GENEL AYARLAR & YERELLEŞTİRME ==================
# DİKKAT: set_page_config her zaman sayfadaki İLK Streamlit komutu olmalıdır!
st.set_page_config(page_title="LUMINA TUS ULTIMATE v8.5", layout="wide", page_icon="🧠")

aylar = {1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan", 5: "Mayıs", 6: "Haziran", 
         7: "Temmuz", 8: "Ağustos", 9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"}

# ================== GÜVENLİK VE GİRİŞ SİSTEMİ ==================
def check_password():
    """Kullanıcı girişini kontrol eder ve session_state'de tutar."""
    def password_entered():
        # Kullanıcı adı ve şifre doğrulaması
        if st.session_state["username"] == "doktor" and st.session_state["password"] == "tus2026":
            st.session_state["password_correct"] = True
            del st.session_state["password"]  # Güvenlik için şifreyi bellekten sil
            del st.session_state["username"]
        else:
            st.session_state["password_correct"] = False

    if "password_correct" not in st.session_state:
        # Giriş ekranı tasarımı
        st.markdown("<h1 style='text-align: center;'>🧠 LUMINA TUS ULTIMATE</h1>", unsafe_allow_html=True)
        st.markdown("<p style='text-align: center;'>Hekim Komuta Merkezi Giriş Paneli</p>", unsafe_allow_html=True)
        
        with st.container(border=True):
            st.text_input("Kullanıcı Adı", key="username")
            st.text_input("Şifre", type="password", key="password")
            st.button("Giriş Yap", on_click=password_entered, use_container_width=True)
        return False
    elif not st.session_state["password_correct"]:
        st.error("❌ Kullanıcı adı veya şifre hatalı!")
        # Hata durumunda formu tekrar göster
        st.text_input("Kullanıcı Adı", key="username")
        st.text_input("Şifre", type="password", key="password")
        st.button("Giriş Yap", on_click=password_entered, use_container_width=True)
        return False
    else:
        return True

# Uygulamayı sadece giriş yapıldıysa çalıştır
if not check_password():
    st.stop()
#
# CSS: Modern ve Profesyonel Arayüz (Balon efektlerini dengelemek için daha sade)
st.markdown("""
    <style>
    .stButton > button { width: 100%; border-radius: 8px; height: 3em; font-weight: bold; }
    .stProgress > div > div > div > div { background-color: #2ecc71; }
    [data-testid="stExpander"] { border: 1px solid #f0f2f6; border-radius: 10px; background-color: #fafafa; }
    .stMetric { background-color: #ffffff; padding: 15px; border-radius: 12px; border: 1px solid #eeeeee; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    /* Takvim font ayarı */
    .fc-header-title { font-size: 1.2em !important; }
    </style>
""", unsafe_allow_html=True)

# ================== YARDIMCI FONKSİYONLAR ==================
def compress_image(image_bytes, quality=80):
    """Görsel boyutunu kaliteyi bozmadan optimize eder (Veritabanı sağlığı için)."""
    if image_bytes is None:
        return None
    try:
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue()
    except Exception as e:
        st.error(f"Görsel sıkıştırma hatası: {e}")
        return None

# ================== VERİTABANI MOTORU (MERKEZİ YAPI) ==================
from sqlalchemy import create_engine, text, event
from sqlalchemy.engine import Engine

# Eski DB_URL satırını sil ve bunu yapıştır:
DB_URL = "postgresql://postgres.tdrgftminduzvhktbmfu:Alptekin1453.@aws-1-eu-central-1.pooler.supabase.com:5432/postgres"
@st.cache_resource
def get_engine():
    """Bulut veritabanı (PostgreSQL) için sadeleştirilmiş bağlantı motoru."""
    return create_engine(DB_URL, pool_pre_ping=True)
engine = get_engine()

# SQLite için WAL (Write-Ahead Logging) modunu otomatik açan tetikleyici (KİLİTLENME ÇÖZÜMÜ)
@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if DB_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

# Merkezi sorgu fonksiyonu (Kodun geri kalanında hayatını kurtaracak)
def query_db(query, params=None, is_change=False):
    """Sorguları SQLAlchemy üzerinden güvenli bir şekilde çalıştırır."""
    with engine.connect() as conn:
        result = conn.execute(text(query), params or {})
        if is_change:
            conn.commit()
            return None
        return result.fetchall()

def init_db():
    """Tabloları PostgreSQL uyumlu şekilde oluşturur (Eski migration kodları temizlendi)."""
    with engine.begin() as conn:
        # 1. Ana Kart Tablosu
        conn.execute(text("""CREATE TABLE IF NOT EXISTS cards (
            id SERIAL PRIMARY KEY, 
            brans TEXT, ders TEXT, konu TEXT, soru TEXT, cevap TEXT, 
            image BYTEA, ef REAL DEFAULT 2.5, interval INTEGER DEFAULT 0, 
            repetition INTEGER DEFAULT 0, next_review DATE, lapses INTEGER DEFAULT 0,
            img_pos TEXT DEFAULT 'Soru', card_type TEXT DEFAULT 'Klasik',
            opt_a TEXT, opt_b TEXT, opt_c TEXT, opt_d TEXT, opt_e TEXT, correct_opt TEXT,
            wrong_A INTEGER DEFAULT 0, wrong_B INTEGER DEFAULT 0, wrong_C INTEGER DEFAULT 0, 
            wrong_D INTEGER DEFAULT 0, wrong_E INTEGER DEFAULT 0)"""))
        
        # 2. Deneme Geçmişi
        conn.execute(text("""CREATE TABLE IF NOT EXISTS exam_history (
            id SERIAL PRIMARY KEY, tarih TEXT, deneme_adi TEXT, brans_dagilimi TEXT,
            toplam_soru INTEGER, dogru_sayisi INTEGER, yanlis_sayisi INTEGER, 
            bos_sayisi INTEGER, sure_sn INTEGER)"""))
        
        # 3. Günlük Notlar & Süre
        conn.execute(text("""CREATE TABLE IF NOT EXISTS daily_notes (
            tarih DATE PRIMARY KEY, icerik TEXT, 
            calisma_suresi_dk INTEGER DEFAULT 0, odak_seviyesi INTEGER DEFAULT 3)"""))
        
        # 4. Görev Listesi (Todos)
        conn.execute(text("""CREATE TABLE IF NOT EXISTS todos (
            id SERIAL PRIMARY KEY, tarih DATE, gorev TEXT, tamamlandi INTEGER DEFAULT 0)"""))

        # 5. Takvim Etkinlikleri
        conn.execute(text("""CREATE TABLE IF NOT EXISTS events (
            id SERIAL PRIMARY KEY, title TEXT, event_type TEXT, 
            start_date TEXT, end_date TEXT, color TEXT)"""))
            
        # 6. Rutinler
        conn.execute(text("""CREATE TABLE IF NOT EXISTS routines (
            id SERIAL PRIMARY KEY, task_name TEXT, is_active INTEGER DEFAULT 1)"""))
            
        # 7. Rutin Logları
        conn.execute(text("""CREATE TABLE IF NOT EXISTS routine_logs (
            routine_id INTEGER, tarih TEXT, tamamlandi INTEGER, 
            PRIMARY KEY (routine_id, tarih))"""))
            
        # 8. Çoktan Seçmeli Bankası
        conn.execute(text("""CREATE TABLE IF NOT EXISTS multiple_choice (
            id SERIAL PRIMARY KEY, brans TEXT, konu TEXT, soru TEXT, 
            a TEXT, b TEXT, c TEXT, d TEXT, e TEXT, 
            dogru_sik TEXT, aciklama TEXT, tarih TEXT)"""))         
#

# Veritabanını Başlat
init_db()
bugun = datetime.date.today()
# ================== SESSION STATE ==================
if "img_bytes" not in st.session_state: 
    st.session_state.img_bytes = None

if "selected_date" not in st.session_state: 
    st.session_state.selected_date = bugun

if "exam_pool" not in st.session_state: 
    st.session_state.exam_pool = None

if "exam_results_tmp" not in st.session_state: 
    st.session_state.exam_results_tmp = {}

# Sayfa yenilendiğinde To-Do giriş kutusunu temizlemek için
if "todo_input" not in st.session_state:
    st.session_state.todo_input = ""

# Çalışma süresini manuel girmek istemezsen bir 'Başlat/Durdur' sayacı için alt yapı
if "study_start_time" not in st.session_state:
    st.session_state.study_start_time = None

# ================== SM-2 ALGORİTMASI (TUS OPTİMİZE) ==================
def advanced_sm2(grade, ef, rep, interval, lapses):
    # Fuzz: Aynı gün yığılmayı önlemek için %5'lik rastgele kaydırma
    fuzz = random.uniform(0.95, 1.05)
    
    # DURUM 1: HATIRLANMADI VEYA YANLIŞ
    if grade in ["Tekrar", "Yanlış / Hatırlamadım"]:
        lapses += 1
        new_ef = max(1.3, ef - 0.20)
        return new_ef, 1, 0, lapses
    
    # DURUM 2: ZOR (Doğru ama çok düşündürdü)
    if grade == "Zor":
        new_ef = max(1.3, ef - 0.15)
        new_interval = max(interval + 1, int(interval * 1.2 * fuzz))
    
    # DURUM 3: İYİ (Tam zamanında hatırlandı)
    elif grade == "İyi":
        new_ef = ef
        if rep == 0: 
            new_interval = 1
        elif rep == 1: 
            new_interval = 6
        else: 
            new_interval = int(interval * ef * fuzz)
    
    # DURUM 4: KOLAY (Gözü kapalı bilindi)
    elif grade == "Kolay":
        new_ef = ef + 0.15
        if rep == 0: 
            new_interval = 4
        else: 
            new_interval = int(interval * ef * 1.3 * fuzz)
            
    return new_ef, max(1, new_interval), rep + 1, lapses

# ================== GÖRSEL OPTİMİZASYONU ==================
def compress_image(image_bytes, quality=85):
    """Görsel boyutunu optimize eder."""
    if image_bytes is None:
        return None
    try:
        img = Image.open(io.BytesIO(image_bytes))
        
        # RGBA (şeffaf) ise RGB'ye çevir
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue()
    except Exception as e:
        st.error(f"Görsel işlenirken hata oluştu: {e}")
        return None

# ================== SEKME YAPISI (TANIMLAMA) ==================
tabs = st.tabs(["📅 AJANDA", "🧠 AKILLI TEKRAR", "➕ KART EKLE", "📝 DENEME", "📊 ANALİZ","🗂️ KÜTÜPHANE", "📝 MCQ BANKASI", "⚙️ AYARLAR"])

# =================================================
# 1️⃣ TUS AJANDASI VE KOMUTA MERKEZİ (TAKVİM & NÖBET)
# =================================================
with tabs[0]:
    if "cal_date" not in st.session_state:
        st.session_state.cal_date = bugun.strftime("%Y-%m-%d")

    cal_col, detail_col = st.columns([2.5, 1.5], gap="large")

    with cal_col:
        st.subheader("🗓️ Planlama Ekranı")
        
        with st.expander("➕ Takvime Etkinlik/Nöbet Ekle", expanded=False):
            with st.form("event_form", clear_on_submit=True):
                ec1, ec2, ec3 = st.columns([2, 1, 1])
                e_title = ec1.text_input("Etkinlik Adı (Örn: Acil Nöbeti)")
                e_type = ec2.selectbox("Tür", ["Nöbet", "Deneme Sınavı", "Kişisel Hedef"])
                e_date = ec3.date_input("Tarih", value=datetime.datetime.strptime(st.session_state.cal_date, "%Y-%m-%d").date())
                
                color_map = {"Nöbet": "#FF4B4B", "Deneme Sınavı": "#3498db", "Kişisel Hedef": "#2ecc71"}
                
                if st.form_submit_button("Takvime Ekle", use_container_width=True):
                    if e_title:
                        query_db("""INSERT INTO events (title, event_type, start_date, end_date, color) 
                                 VALUES (:t, :et, :sd, :ed, :c)""",
                                 {"t": e_title, "et": e_type, "sd": e_date.strftime("%Y-%m-%d"), 
                                  "ed": e_date.strftime("%Y-%m-%d"), "c": color_map[e_type]}, is_change=True)
                        st.rerun()

        # Takvimi Çiz
        db_events = query_db("SELECT id, title, start_date, end_date, color FROM events")
        calendar_events = [
            {"id": str(e[0]), "title": e[1], "start": e[2], "end": e[3], "backgroundColor": e[4], "borderColor": e[4]}
            for e in db_events
        ]
        
        cal_options = {
            "headerToolbar": {"left": "prev,next today", "center": "title", "right": "dayGridMonth,timeGridWeek"},
            "initialView": "dayGridMonth",
            "selectable": True,
            "height": 600
        }
        
        cal_data = calendar(events=calendar_events, options=cal_options, key="tus_calendar")
        
        if cal_data.get("dateClick"):
            clicked_date = cal_data["dateClick"]["date"][:10]
            if clicked_date != st.session_state.cal_date:
                st.session_state.cal_date = clicked_date
                st.rerun()

    # --- SAĞ PANEL: SEÇİLEN GÜNÜN DETAYLARI ---
    with detail_col:
        st.subheader(f"📍 {st.session_state.cal_date} Detayları")
        secilen_tarih = st.session_state.cal_date
        
        # 1. GÜNLÜK RUTİNLER
        st.markdown("**🔄 Günlük Rutinler**")
        active_routines = query_db("SELECT id, task_name FROM routines WHERE is_active=1")
        
        if not active_routines:
            st.caption("Ayarlar sekmesinden rutin ekleyebilirsiniz.")
        
        for rid, rname in active_routines:
            status = query_db("SELECT tamamlandi FROM routine_logs WHERE routine_id=:rid AND tarih=:t", 
                              {"rid": rid, "t": secilen_tarih})
            is_done_db = bool(status[0][0]) if status else False
            
            check = st.checkbox(rname, value=is_done_db, key=f"rut_{rid}_{secilen_tarih}")
            # Kilitlenme Çözümü 1: Sadece değer değiştiyse veritabanına yaz
            if check != is_done_db:
                query_db("""INSERT INTO routine_logs (routine_id, tarih, tamamlandi) 
                         VALUES (:rid, :t, :st) 
                         ON CONFLICT(routine_id, tarih) DO UPDATE SET tamamlandi = :st""",
                         {"rid": rid, "t": secilen_tarih, "st": int(check)}, is_change=True)

        st.divider()

        # 2. TEK SEFERLİK GÖREVLER (To-Do)
        st.markdown("**📌 O Güne Özel Hedefler**")
        nt = st.text_input("Yeni hedef...", key="new_todo_input", label_visibility="collapsed", placeholder="Sadece bu gün için...")
        if st.button("Hedef Ekle", key="add_t_btn"):
            if nt:
                query_db("INSERT INTO todos (tarih, gorev, tamamlandi) VALUES (:t, :g, 0)", 
                         {"t": secilen_tarih, "g": nt}, is_change=True)
                st.rerun()
        
        for tid, t_gor, t_dur in query_db("SELECT id, gorev, tamamlandi FROM todos WHERE tarih=:t", {"t": secilen_tarih}):
            tc1, tc2 = st.columns([0.85, 0.15]) 
            is_done_todo = bool(t_dur)
            new_check = tc1.checkbox(t_gor, value=is_done_todo, key=f"tcheck_{tid}")
            
            # Kilitlenme Çözümü 2: Sadece değer değiştiyse veritabanına yaz (Eski if/else yapısı kaldırıldı)
            if new_check != is_done_todo:
                query_db("UPDATE todos SET tamamlandi=:durum WHERE id=:id", {"durum": int(new_check), "id": tid}, is_change=True)
                
            if tc2.button("🗑️", key=f"tdel_{tid}"):
                query_db("DELETE FROM todos WHERE id=:id", {"id": tid}, is_change=True)
                st.rerun()

        st.divider()

        # 3. GÜNLÜK ETÜT VE NOTLAR
        res = query_db("SELECT icerik, calisma_suresi_dk FROM daily_notes WHERE tarih=:t", {"t": secilen_tarih})
        cur_txt, cur_dk = (res[0][0], res[0][1]) if res else ("", 0)
        
        st.metric("⏱️ Kayıtlı Çalışma", f"{cur_dk // 60}sa {cur_dk % 60}dk")
        
        with st.expander("📚 Etüt/Çalışma Süresi Ekle"):
            e_name = st.text_input("Ders/Konu", key=f"etut_{secilen_tarih}")
            e_dk = st.number_input("Dakika", 0, 300, 50, key=f"etutdk_{secilen_tarih}")
            if st.button("Süreyi Kaydet", use_container_width=True):
                yeni_not = f"• {e_name} ({e_dk} dk)\n"
                query_db("""INSERT INTO daily_notes (tarih, icerik, calisma_suresi_dk) 
                         VALUES (:t, :i, :dk) 
                         ON CONFLICT(tarih) DO UPDATE SET 
                         calisma_suresi_dk = daily_notes.calisma_suresi_dk + :dk, 
                         icerik = daily_notes.icerik || :i""",
                         {"t": secilen_tarih, "i": yeni_not, "dk": e_dk}, is_change=True)
                st.toast("Süre kaydedildi! ✅")
                st.rerun()
# =================================================
# 2️⃣ AKILLI TEKRAR (HİBRİT + KARANTİNA + CONFIDENCE MCQ)
# =================================================
with tabs[1]:
    # 1. KARANTİNA KONTROLÜ (5 ve üzeri hata)
    leech_res = query_db("SELECT COUNT(*) FROM cards WHERE lapses >= 5")
    leech_count = leech_res[0][0] if leech_res else 0
    
    if leech_count > 0:
        with st.expander(f"⚠️ KARANTİNA KOĞUŞU ({leech_count} Riskli Kart) - Lütfen Tedavi Et!", expanded=False):
            st.error("Bu kartları 5'ten fazla kez yanlış yaptın. Öğrenmek için bir KODLAMA (Mnemonic) eklemeden normal döngüye dönemezler!")
            leech_cards = query_db("SELECT id, brans, konu, soru, cevap FROM cards WHERE lapses >= 5 LIMIT 5")
            
            for l_card in leech_cards:
                with st.container(border=True):
                    st.warning(f"🚩 {l_card[1]} - {l_card[2]}")
                    st.write(f"**Soru:** {l_card[3]}")
                    with st.form(key=f"recover_{l_card[0]}"):
                        new_mnemonic = st.text_input("💡 Bu konu için yeni bir kodlama/mnemonic yaz:")
                        col1, col2 = st.columns(2)
                        if col1.form_submit_button("✅ Kodlamayı Ekle ve Karantinadan Çıkar"):
                            updated_answer = f"{l_card[4]}\n\n⭐ MNEMONIC / NOT: {new_mnemonic}"
                            query_db("""UPDATE cards SET cevap=:cvp, lapses=0, interval=1, repetition=0, next_review=:nr 
                                     WHERE id=:id""", 
                                     {"cvp": updated_answer, "nr": bugun.strftime('%Y-%m-%d'), "id": l_card[0]}, is_change=True)
                            st.toast("Kart tedavi edildi! 🏥")
                            st.rerun()
                        if col2.form_submit_button("🗑️ Kartı Sil"):
                            query_db("DELETE FROM cards WHERE id=:id", {"id": l_card[0]}, is_change=True)
                            st.rerun()
            st.divider()

    # 2. NORMAL AKILLI TEKRAR AKIŞI
    # BULUT UYUMU: julianday yerine ORDER BY next_review ASC kullanıldı (En eski tarihli, yani en çok geciken kartı önce getirir)
    rep_cards = query_db("""
        SELECT * FROM cards 
        WHERE (next_review <= :b OR next_review IS NULL) AND lapses < 5
        ORDER BY next_review ASC, RANDOM() LIMIT 50
    """, {"b": bugun.strftime('%Y-%m-%d')})
    
    if not rep_cards:
         st.success("Bugünkü tüm tekrarlar bitti! 🎉 Kahve molası zamanı. ☕")
    else:
        card = rep_cards[0]
        # card tuple indeksleri: id(0), brans(1), ders(2), konu(3), soru(4), cevap(5), image(6), ef(7), int(8), rep(9), next_rev(10), lapses(11), img_pos(12), card_type(13), ...
        st.caption(f"📍 {card[1]} > {card[3]} | Hata: {card[11]}")
        st.markdown(f"### {card[4]}")
        
        if card[6] and card[12] == "Soru": 
           st.image(bytes(card[6]), use_container_width=True)

        # ÇOKTAN SEÇMELİ KART (MCQ)
        if card[13] == "Çoktan Seçmeli":
            opts = [f"A) {card[14]}", f"B) {card[15]}", f"C) {card[16]}", f"D) {card[17]}", f"E) {card[18]}"]
            choice = st.radio("Şıkkı Seçin:", opts, index=None, key=f"mcq_{card[0]}")
            
            if choice:
                is_right = choice[0] == card[19]
                st.write("---")
                # GÜVEN SORGUSU (CONFIDENCE)
                conf = st.segmented_control("Bu cevaptan ne kadar eminsin?", 
                                            options=["Salladım / Tahmin", "Eledim", "Kesin Biliyordum"], key=f"conf_{card[0]}")
                if conf:
                    if is_right:
                        st.success(f"✅ DOĞRU! Cevap: {card[19]}")
                        grade = "Zor" if conf == "Salladım / Tahmin" else ("İyi" if conf == "Eledim" else "Kolay")
                    else:
                        st.error(f"❌ YANLIŞ! Doğru Cevap: {card[19]}")
                        grade = "Tekrar"
                        try: # Yanlış şıkkı kaydet
                            query_db(f"UPDATE cards SET wrong_{choice[0]} = wrong_{choice[0]} + 1 WHERE id=:id", 
                                     {"id": card[0]}, is_change=True)
                        except: pass

                    with st.expander("📖 Çözüm Detayı", expanded=True):
                        st.write(card[5])
                        if card[6] and card[12] == "Cevap":  
                            st.image(bytes(card[6]))
                    
                    if st.button("Sonraki Soru ➡️", use_container_width=True, type="primary"):
                        n_ef, n_int, n_rep, n_lap = advanced_sm2(grade, card[7], card[9], card[8], card[11])
                        next_date = (bugun + datetime.timedelta(days=n_int)).strftime('%Y-%m-%d')
                        query_db("""UPDATE cards SET ef=:ef, interval=:int, repetition=:rep, next_review=:nr, lapses=:lap 
                                 WHERE id=:id""", 
                                 {"ef": n_ef, "int": n_int, "rep": n_rep, "nr": next_date, "lap": n_lap, "id": card[0]}, is_change=True)
                        st.rerun()
                        
        # KLASİK KART
        else:
            if st.button("Cevabı Gör", use_container_width=True, key=f"show_{card[0]}"):
                st.session_state[f"ans_{card[0]}"] = True
            
            if st.session_state.get(f"ans_{card[0]}"):
                st.success(card[5])
                if card[6] and card[12] == "Cevap": st.image(bytes(card[6]))
                
                cols = st.columns(4)
                for i, l in enumerate(["Tekrar", "Zor", "İyi", "Kolay"]):
                    if cols[i].button(l, key=f"gr_{card[0]}_{l}"):
                        n_ef, n_int, n_rep, n_lap = advanced_sm2(l, card[7], card[9], card[8], card[11])
                        next_date = (bugun + datetime.timedelta(days=n_int)).strftime('%Y-%m-%d')
                        query_db("""UPDATE cards SET ef=:ef, interval=:int, repetition=:rep, next_review=:nr, lapses=:lap 
                                 WHERE id=:id""", 
                                 {"ef": n_ef, "int": n_int, "rep": n_rep, "nr": next_date, "lap": n_lap, "id": card[0]}, is_change=True)
                        st.rerun()
# =================================================
# =================================================
# =================================================
# =================================================
# 3️⃣ KART EKLE (KLASİK + ÇOKTAN SEÇMELİ + ESNEK GÖRSEL)
# =================================================
# 3️⃣ KART EKLE (KLASİK + ÇOKTAN SEÇMELİ + ESNEK GÖRSEL)
# =================================================
with tabs[2]:
    source = st.radio("Kaynak", ["PDF Kırp", "Galeri", "Kamera"], horizontal=True, key="upload_source")
    
    # --- GÖRSEL HAZIRLAMA MANTIĞI ---
    if source == "PDF Kırp":
        pf = st.file_uploader("PDF Soru Bankası", type="pdf", key="pdf_uploader")
        if pf:
            doc = fitz.open(stream=pf.read(), filetype="pdf")
            p_idx = st.number_input("Sayfa", 1, len(doc), 1, key="pdf_pg") - 1
            pix = doc[p_idx].get_pixmap(matrix=fitz.Matrix(2, 2))
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            
            c_crop, c_prev = st.columns([1, 1])
            with c_crop:
                cropped_img = st_cropper(img, realtime_update=True, box_color='#FF4B4B', aspect_ratio=None, key="cropper")
            with c_prev:
                st.write("🖼️ **Önizleme**")
                if cropped_img:
                    st.image(cropped_img, use_container_width=True)
                    buf = io.BytesIO()
                    cropped_img.save(buf, format="PNG")
                    st.session_state.img_bytes = buf.getvalue()

    elif source == "Galeri":
        uf = st.file_uploader("Resim Yükle", type=["png", "jpg", "jpeg"], key="gallery_up")
        if uf: 
            st.session_state.img_bytes = uf.getvalue()
            st.image(st.session_state.img_bytes, width=300)

    elif source == "Kamera":
        cam = st.camera_input("Fotoğraf Çek", key="cam_in")
        if cam: st.session_state.img_bytes = cam.getvalue()

    st.divider()
    
    # DÜZELTME: Kart tipi formu kitlemesin diye formun dışına (üstüne) alındı!
    c_type = st.radio("Kart Tipi Seçiniz", ["Klasik", "Çoktan Seçmeli"], horizontal=True)

    # --- FORM BAŞLANGICI ---
    with st.form("card_form_final_v3", clear_on_submit=True):
        img_pos_choice = st.radio("🖼️ Görsel Nerede?", ["Soru", "Cevap"], horizontal=True)

        f1, f2, f3 = st.columns(3)
        in_br = f1.text_input("Branş (Örn: DAHİLİYE)")
        in_dr = f2.text_input("Ders (Örn: Kardiyoloji)")
        in_ko = f3.text_input("Konu (Örn: Kapak Hastalıkları)")
        
        in_so = st.text_area("Soru Metni / Vaka Öncülü")
        
        # MCQ Şıkları
        opt_a = opt_b = opt_c = opt_d = opt_e = c_opt = None
        if c_type == "Çoktan Seçmeli":
            st.markdown("---")
            o1, o2, o3, o4, o5 = st.columns(5)
            opt_a = o1.text_input("A Şıkkı")
            opt_b = o2.text_input("B Şıkkı")
            opt_c = o3.text_input("C Şıkkı")
            opt_d = o4.text_input("D Şıkkı")
            opt_e = o5.text_input("E Şıkkı")
            c_opt = st.selectbox("Doğru Cevap", ["A", "B", "C", "D", "E"])
        
        in_ce = st.text_area("Cevap / Çözüm Açıklaması")
        
        submitted = st.form_submit_button("📥 KARTI LÜMİNA'YA EKLE", type="primary", use_container_width=True)
        
        if submitted:
            if not in_br.strip() or not in_dr.strip() or not in_ce.strip():
                st.error("⚠️ Branş, Ders ve Cevap alanları boş bırakılamaz!")
            elif c_type == "Çoktan Seçmeli" and not all([opt_a.strip(), opt_b.strip(), opt_c.strip(), opt_d.strip(), opt_e.strip()]):
                st.error("⚠️ Çoktan seçmeli kartlarda tüm şıkları doldurmalısınız!")
            else:
                optimized_img = None
                if st.session_state.get("img_bytes"):
                    with st.spinner("Görsel optimize ediliyor..."):
                        optimized_img = compress_image(st.session_state.img_bytes)

                query_db("""INSERT INTO cards 
                    (brans, ders, konu, soru, cevap, image, img_pos, card_type, 
                     opt_a, opt_b, opt_c, opt_d, opt_e, correct_opt, 
                     next_review, ef, interval, repetition, lapses) 
                    VALUES (:br, :dr, :ko, :so, :ce, :img, :ipos, :ctype, 
                            :oa, :ob, :oc, :od, :oe, :copt, :nr, 2.5, 0, 0, 0)""", 
                {
                    "br": in_br.upper().strip(), "dr": in_dr.strip(), "ko": in_ko.strip(),
                    "so": in_so.strip(), "ce": in_ce.strip(), "img": optimized_img,
                    "ipos": img_pos_choice, "ctype": c_type,
                    "oa": opt_a, "ob": opt_b, "oc": opt_c, "od": opt_d, "oe": opt_e,
                    "copt": c_opt, "nr": bugun.strftime('%Y-%m-%d')
                }, is_change=True)
            
                st.session_state.img_bytes = None 
                st.success(f"✅ {in_br.upper()} kartı başarıyla kütüphaneye eklendi!")
                time.sleep(1)
                st.rerun()
# =================================================
# 4️⃣ DENEME (GELİŞMİŞ ANALİZ VE KARNE SİSTEMİ)
# =================================================
with tabs[3]:
    st.header("🏆 Gelişmiş Deneme Merkezi")
    
    # --- AYARLAR VE DENEME OLUŞTURMA ---
    if "exam_active" not in st.session_state:
        st.session_state.exam_active = False

    if not st.session_state.exam_active:
        with st.expander("🛠️ Deneme Ayarlarını Yap", expanded=True):
            d_adi = st.text_input("Deneme Adı", value=f"Deneme_{bugun.strftime('%d%m_%H%M')}", key="input_exam_name")
            mode = st.radio("Deneme Modu", ["Karışık Deneme", "Branş Odaklı"], horizontal=True, key="input_exam_mode")
            
            zorluk = st.select_slider("Zorluk Seviyesi (EF Değerine Göre)", 
                                      options=["Hepsi", "Kolay", "Orta", "Zor"], 
                                      value="Hepsi", 
                                      key="input_exam_difficulty")
            
            # Branşlara göre soru sayılarını belirleme
            # BULUT UYUMU: query_db kullanımı ve boş branşları filtreleme
            all_br_results = query_db("SELECT DISTINCT brans FROM cards WHERE brans IS NOT NULL AND brans != ''")
            all_br = [r[0] for r in all_br_results]
            
            br_counts = {}
            if all_br:
                st.write("📊 **Soru Sayılarını Belirle:**")
                cols = st.columns(3)
                for i, b in enumerate(all_br):
                    with cols[i % 3]:
                        # Eğer Branş Odaklı ise başlangıç değeri 0, Karışık ise 5 olsun
                        default_val = 0 if mode=="Branş Odaklı" else 5
                        br_counts[b] = st.number_input(f"{b}", 0, 100, default_val, key=f"exam_num_{b}")
            else:
                st.warning("Henüz hiç kart eklememişsiniz. Deneme oluşturmak için önce kart ekleyin.")

            if st.button("🚀 DENEMEYİ BAŞLAT", use_container_width=True, type="primary", key="btn_start_exam"):
                pool = []
                for b, count in br_counts.items():
                    if count > 0:
                        z_query = ""
                        if zorluk == "Kolay": z_query = " AND ef > 2.5"
                        elif zorluk == "Orta": z_query = " AND ef BETWEEN 2.0 AND 2.5"
                        elif zorluk == "Zor": z_query = " AND ef < 2.0"
                        
                        # BULUT UYUMU: String formatlama ile güvenli sorgu inşası ve limit kullanımı
                        q_str = f"SELECT * FROM cards WHERE brans=:br {z_query} ORDER BY RANDOM() LIMIT :limit"
                        res = query_db(q_str, {"br": b, "limit": count})
                        pool.extend(res)
                
                if pool:
                    random.shuffle(pool) 
                    st.session_state.exam_pool = pool
                    st.session_state.exam_start_time = time.time()
                    st.session_state.exam_active = True
                    st.session_state.exam_results_tmp = {}
                    st.session_state.current_exam_name = d_adi
                    st.rerun()
                else:
                    st.error("Seçilen kriterlere uygun soru bulunamadı!")

    # --- AKTİF DENEME EKRANI ---
    else:
        elapsed = int(time.time() - st.session_state.exam_start_time)
        
        c1, c2, c3 = st.columns([2, 1, 1])
        c1.subheader(f"✍️ {st.session_state.current_exam_name}")
        c2.metric("⏱️ Süre", f"{elapsed // 60:02d}:{elapsed % 60:02d}")
        if c3.button("🛑 Vazgeç", type="secondary", key="btn_abort_exam"):
            st.session_state.exam_active = False
            st.rerun()

        st.divider()

        # Soruları Göster
        for i, card in enumerate(st.session_state.exam_pool):
            with st.container(border=True):
                st.markdown(f"**Soru {i+1}** | {card[1]} > {card[3]}")
                st.info(card[4])
                
                # Görsel Soru mu?
                if card[6] and (len(card) < 13 or card[12] == "Soru"): 
                    st.image(bytes(card[6]), use_container_width=True)
                
                # Çoktan Seçmeli mi?
                if len(card) >= 14 and card[13] == "Çoktan Seçmeli":
                    opts = [f"A) {card[14]}", f"B) {card[15]}", f"C) {card[16]}", f"D) {card[17]}", f"E) {card[18]}"]
                    res = st.radio("Cevabınız:", ["Boş"] + opts, key=f"active_ex_q_{card[0]}_{i}", horizontal=False)
                    st.session_state.exam_results_tmp[card[0]] = res
                else:
                    res = st.radio("Durum:", ["Boş", "Doğru", "Yanlış"], key=f"active_ex_q_{card[0]}_{i}", horizontal=True)
                    st.session_state.exam_results_tmp[card[0]] = res
                
                with st.expander("📖 Çözüm / Açıklama"):
                    st.write(card[5])
                    if card[6] and (len(card) >= 13 and card[12] == "Cevap"):
                            st.image(bytes(card[6]))

        if st.button("🏁 DENEMEYİ TAMAMLA VE KAYDET", use_container_width=True, type="primary", key="btn_finish_exam"):
            dogru, yanlis, bos = 0, 0, 0
            
            for card in st.session_state.exam_pool:
                user_res = st.session_state.exam_results_tmp.get(card[0], "Boş")
                
                if len(card) >= 14 and card[13] == "Çoktan Seçmeli":
                    if user_res == "Boş": bos += 1
                    elif user_res[0] == card[19]: dogru += 1
                    else: yanlis += 1
                else:
                    if user_res == "Doğru": dogru += 1
                    elif user_res == "Yanlış": yanlis += 1
                    else: bos += 1

            # BULUT UYUMU: query_db ile veritabanına kayıt işlemi
            e_name = st.session_state.get('current_exam_name', 'Adsız Deneme')
            query_db("""INSERT INTO exam_history 
                         (tarih, deneme_adi, toplam_soru, dogru_sayisi, yanlis_sayisi, bos_sayisi, sure_sn) 
                         VALUES (:trh, :ad, :toplam, :d, :y, :b, :sn)""",
                     {
                         "trh": bugun.strftime('%Y-%m-%d'), "ad": e_name, "toplam": len(st.session_state.exam_pool),
                         "d": dogru, "y": yanlis, "b": bos, "sn": elapsed
                     }, is_change=True)
            
            st.session_state.exam_active = False
            st.success(f"✅ {e_name} başarıyla kaydedildi!")
            time.sleep(1)
            st.rerun()

#
# =================================================
# 5️⃣ ANALİZ (DERİNLEMESİNE TUS PERFORMANSI)
# =================================================
with tabs[4]:
    st.markdown("### 📊 Derinlemesine Performans Analizi")
    
    # Veri Çekme (Pandas ve SQLAlchemy Engine ile)
    try:
        # BULUT UYUMU: conn yerine doğrudan engine kullanıyoruz
        df_res = pd.read_sql("SELECT * FROM exam_history", engine)
        # DİKKAT: wrong sütunları küçük harfle yazıldı
        df_cards = pd.read_sql("SELECT brans, konu, lapses, wrong_a, wrong_b, wrong_c, wrong_d, wrong_e FROM cards", engine)
        df_notes = pd.read_sql("SELECT tarih, calisma_suresi_dk, odak_seviyesi FROM daily_notes", engine)
        df_todos = pd.read_sql("SELECT tamamlandi FROM todos", engine)
    except Exception as e:
        st.error(f"Veri tabloları okunurken bir hata oluştu: {e}")
        st.stop()

    if not df_res.empty or not df_notes.empty:
        # --- ÜST METRİKLER (KPIs) ---
        c1, c2, c3, c4 = st.columns(4)
        
        # Genel Başarı (Net bazlı)
        total_d = df_res['dogru_sayisi'].sum() if not df_res.empty else 0
        total_y = df_res['yanlis_sayisi'].sum() if not df_res.empty else 0
        total_q = df_res['toplam_soru'].sum() if not df_res.empty else 0
        net_genel = total_d - (total_y / 4)
        basari_yuzde = (total_d / total_q * 100) if total_q > 0 else 0
        
        c1.metric("Genel Başarı", f"%{basari_yuzde:.1f}")
        
        # Toplam Çalışma Süresi
        toplam_dk = df_notes['calisma_suresi_dk'].sum() if not df_notes.empty else 0
        c2.metric("Toplam Çalışma", f"{int(toplam_dk // 60)}sa {int(toplam_dk % 60)}dk")
        
        # Riskli Kartlar (Leech Detection) - Karantina Sınırı (5 Hata) olarak revize edildi
        leech_count = len(df_cards[df_cards['lapses'] >= 5]) if not df_cards.empty else 0
        c3.metric("🚨 Karantina Kartları", leech_count, help="5'ten fazla hata yapılan (unutulan) kartlar")
        
        # Görev Sadakati
        todo_basari = (df_todos['tamamlandi'].sum() / len(df_todos)) * 100 if not df_todos.empty else 0
        c4.metric("Görev Sadakati", f"%{todo_basari:.0f}")

        st.divider()

        # --- ORTA PANEL: TRENDLER ---
        cl, cr = st.columns(2)

        with cl:
            st.subheader("📈 Net Gelişim Trendi")
            if not df_res.empty:
                df_res['tarih'] = pd.to_datetime(df_res['tarih'])
                df_res['net'] = df_res['dogru_sayisi'] - (df_res['yanlis_sayisi'] / 4)
                fig_net = px.area(df_res, x='tarih', y='net', title="Deneme Netleri",
                                  markers=True, color_discrete_sequence=['#3498DB'])
                st.plotly_chart(fig_net, use_container_width=True)

        with cr:
            st.subheader("🧬 Branş Dağılımı")
            if not df_cards.empty:
                br_dist = df_cards['brans'].value_counts().reset_index()
                br_dist.columns = ['Branş', 'Soru Sayısı']
                fig_br = px.pie(br_dist, values='Soru Sayısı', names='Branş', hole=0.4,
                                title="Kütüphane İçeriği", color_discrete_sequence=px.colors.sequential.Teal)
                st.plotly_chart(fig_br, use_container_width=True)

        # --- ALT PANEL: RİSK, ODAK VE ÇELDİRİCİ ---
        st.divider()
        bl, bc, br = st.columns([1, 1, 1]) # 3 sütuna çıkardık

        with bl:
            st.subheader("🚩 En Riskli Branşlar")
            if not df_cards.empty:
                risk_br = df_cards.groupby('brans')['lapses'].sum().sort_values(ascending=False).head(5)
                st.bar_chart(risk_br, color="#E74C3C")

        with bc:
            st.subheader("🧠 Odak vs Süre")
            if not df_notes.empty:
                fig_scatter = px.scatter(df_notes, x="calisma_suresi_dk", y="odak_seviyesi", 
                                         size="calisma_suresi_dk", color="odak_seviyesi",
                                         labels={'calisma_suresi_dk':'Çalışma (dk)', 'odak_seviyesi':'Odak'})
                st.plotly_chart(fig_scatter, use_container_width=True)

        with br:
            # YENİ EKLENEN: Çeldirici Analizi
            st.subheader("🎯 Düştüğün Çeldiriciler")
            if not df_cards.empty:
                # Toplam yanlış şık sayılarını al (Küçük harfe çevrildi)
                wrong_sums = [
                    df_cards['wrong_a'].sum(), df_cards['wrong_b'].sum(), 
                    df_cards['wrong_c'].sum(), df_cards['wrong_d'].sum(), 
                    df_cards['wrong_e'].sum()
                ]
                if sum(wrong_sums) > 0:
                    fig_opts = px.bar(x=["A", "B", "C", "D", "E"], y=wrong_sums, 
                                      labels={'x':'Şıklar', 'y':'Düşme Sayısı'}, 
                                      color_discrete_sequence=['#F39C12'])
                    st.plotly_chart(fig_opts, use_container_width=True)
                else:
                    st.caption("Henüz çeldirici verisi oluşmadı.")

        # Geçmiş Tablosu
        with st.expander("📂 Tüm Deneme Geçmişini Gör"):
            if not df_res.empty:
                st.dataframe(df_res.sort_values(by='tarih', ascending=False), use_container_width=True)

    else:
        st.info("Analiz için yeterli veri yok. Biraz deneme çözdüğünde veya çalışma süresi eklediğinde burada harika grafikler göreceksin! 🚀")
# 
# 
# =================================================
# 6️⃣ KART KÜTÜPHANESİ (MANUEL GÖRÜNTÜLEME VE DÜZENLEME)
# =================================================
with tabs[5]:
    st.subheader("🗂️ Kart Kütüphanesi")
    
    # Verileri Çek (BULUT UYUMU: conn yerine engine kullanıyoruz)
    try:
        df_all_cards = pd.read_sql("SELECT * FROM cards", engine)
    except Exception as e:
        st.error(f"Veriler çekilirken bir hata oluştu: {e}")
        df_all_cards = pd.DataFrame() # Hata durumunda boş dataframe oluştur
    
    if not df_all_cards.empty:
        # Filtreleme Arayüzü
        c1, c2, c3 = st.columns([1, 1, 2])
        # dropna() ekledik: Eğer veritabanında branşı boş bir satır varsa sistem çökmesin diye
        f_brans = c1.multiselect("Branş", options=sorted(df_all_cards['brans'].dropna().unique()))
        f_ders = c2.multiselect("Ders", options=sorted(df_all_cards['ders'].dropna().unique()))
        f_ara = c3.text_input("🔍 İçerikte Ara (Soru, Cevap, Konu)", placeholder="Örn: 'Feokromositoma' veya 'Hipertansiyon'...")

        # Dinamik Filtreleme
        filtered_df = df_all_cards.copy()
        if f_brans:
            filtered_df = filtered_df[filtered_df['brans'].isin(f_brans)]
        if f_ders:
            filtered_df = filtered_df[filtered_df['ders'].isin(f_ders)]
        if f_ara:
            filtered_df = filtered_df[
                filtered_df['soru'].str.contains(f_ara, case=False, na=False) | 
                filtered_df['cevap'].str.contains(f_ara, case=False, na=False) |
                filtered_df['konu'].str.contains(f_ara, case=False, na=False)
            ]

        st.caption(f"Bulunan Kayıt: {len(filtered_df)}")

        # Kartları Expanders İçinde Göster
        for _, row in filtered_df.iterrows():
            # Başlıkta kart tipini belirtelim (Klasik / Çoktan Seçmeli)
            c_type_label = "📝" if row.get('card_type') == "Çoktan Seçmeli" else "🃏"
            with st.expander(f"{c_type_label} {row['brans']} | {row['konu']}"):
                col_text, col_img = st.columns([2, 1])
                
                with col_text:
                    with st.form(key=f"lib_edit_{row['id']}"):
                        # Düzenlenebilir alanlar
                        e_br = st.text_input("Branş", value=row['brans'])
                        e_ko = st.text_input("Konu", value=row['konu'])
                        e_so = st.text_area("Soru", value=row['soru'], height=150)
                        e_ce = st.text_area("Cevap/Açıklama", value=row['cevap'], height=150)
                        
                        eb1, eb2 = st.columns(2)
                        if eb1.form_submit_button("💾 Güncelle", use_container_width=True):
                            # BULUT UYUMU: query_db ve named params kullanıldı
                            query_db("""UPDATE cards SET brans=:br, konu=:ko, soru=:so, cevap=:ce 
                                         WHERE id=:id""", 
                                     {"br": e_br.upper(), "ko": e_ko, "so": e_so, "ce": e_ce, "id": row['id']}, 
                                     is_change=True)
                            st.success("Kart başarıyla güncellendi!")
                            time.sleep(1)
                            st.rerun()
                        
                        if eb2.form_submit_button("🗑️ Sil", use_container_width=True):
                            # BULUT UYUMU: query_db ve named params kullanıldı
                            query_db("DELETE FROM cards WHERE id=:id", {"id": row['id']}, is_change=True)
                            st.toast("Kart silindi! 🗑️")
                            time.sleep(1)
                            st.rerun()
                
                with col_img:
                    if row['image']:
                        st.image(bytes(row['image']), use_container_width=True)
                        st.caption("Mevcut Görsel")
                    else:
                        st.info("Görsel yok.")
    else:
        st.info("Kütüphane henüz boş. Kart ekleyerek başlayın.")
# =================================================
# 
# =================================================
# =================================================
# 7️⃣ ÇOKTAN SEÇMELİ SORU SEKME (MCQ BANKASI)
# =================================================
with tabs[6]:
    st.subheader("📝 MCQ Soru Bankası Editörü")
    st.info("Buraya eklenen sorular 'multiple_choice' tablosuna kaydedilir ve denemelerden bağımsız bir havuz oluşturur.")
    
    with st.form("css_form_v2", clear_on_submit=True):
        c1, c2 = st.columns(2)
        css_br = c1.text_input("Branş (Örn: PEDİATRİ)")
        css_ko = c2.text_input("Konu (Örn: Yenidoğan)")
        
        css_soru = st.text_area("Soru Kökü ve Öncüller", height=150)
        
        st.write("🔹 **Seçenekler**")
        s1, s2 = st.columns(2)
        in_a = s1.text_input("A Şıkkı")
        in_b = s2.text_input("B Şıkkı")
        s3, s4 = st.columns(2)
        in_c = s3.text_input("C Şıkkı")
        in_d = s4.text_input("D Şıkkı")
        in_e = st.text_input("E Şıkkı")
        
        st.divider()
        c_ans, c_ref = st.columns([1, 3])
        css_dogru = c_ans.selectbox("Doğru Şık", ["A", "B", "C", "D", "E"])
        css_aciklama = st.text_area("Detaylı Soru Açıklaması & Spot Bilgiler")
        
        if st.form_submit_button("📥 SORUYU BANKAYA EKLE", type="primary", use_container_width=True):
            if not css_br.strip() or not css_soru.strip() or not css_aciklama.strip():
                st.warning("⚠️ Lütfen Branş, Soru metni ve Açıklama kısımlarını eksiksiz doldurun.")
            elif not (in_a and in_b and in_c and in_d and in_e):
                st.warning("⚠️ Tüm şıkları doldurmalısınız.")
            else:
                try:
                    query_db("""INSERT INTO multiple_choice 
                                 (brans, konu, soru, a, b, c, d, e, dogru_sik, aciklama, tarih) 
                                 VALUES (:br, :ko, :so, :a, :b, :c, :d, :e, :ds, :ac, :tr)""",
                             {
                                 "br": css_br.upper().strip(), "ko": css_ko.strip(), "so": css_soru.strip(),
                                 "a": in_a.strip(), "b": in_b.strip(), "c": in_c.strip(), 
                                 "d": in_d.strip(), "e": in_e.strip(), "ds": css_dogru, 
                                 "ac": css_aciklama.strip(), "tr": bugun.strftime('%Y-%m-%d')
                             }, is_change=True)
                    st.success("Soru başarıyla Soru Bankasına eklendi! 🚀")
                    time.sleep(1)
                    st.rerun()
                except Exception as e:
                    st.error(f"Hata oluştu: {e}")

    # --- DÜZELTME: BANKADAKİ SORULARI GÖSTERME EKRANI EKLENDİ ---
    st.divider()
    st.subheader("📂 Bankadaki Sorularım")
    try:
        mcq_df = pd.read_sql("SELECT * FROM multiple_choice ORDER BY id DESC", engine)
        if not mcq_df.empty:
            st.caption(f"Bankada toplam {len(mcq_df)} adet kayıtlı soru bulunuyor.")
            for _, m_row in mcq_df.iterrows():
                with st.expander(f"📌 {m_row['brans']} | {m_row['konu']} (Tarih: {m_row['tarih']})"):
                    st.write(f"**Soru:** {m_row['soru']}")
                    st.markdown(f"- **A)** {m_row['a']}")
                    st.markdown(f"- **B)** {m_row['b']}")
                    st.markdown(f"- **C)** {m_row['c']}")
                    st.markdown(f"- **D)** {m_row['d']}")
                    st.markdown(f"- **E)** {m_row['e']}")
                    
                    if st.button("Cevabı ve Çözümü Göster", key=f"mcq_show_{m_row['id']}"):
                        st.success(f"✅ Doğru Cevap: **{m_row['dogru_sik']}**")
                        st.info(f"**Açıklama:** {m_row['aciklama']}")
                        
                    if st.button("🗑️ Soruyu Sil", key=f"mcq_del_{m_row['id']}", type="secondary"):
                        query_db("DELETE FROM multiple_choice WHERE id=:id", {"id": m_row['id']}, is_change=True)
                        st.toast("Soru bankadan silindi! 🗑️")
                        time.sleep(1)
                        st.rerun()
        else:
            st.info("Soru bankası henüz boş.")
    except Exception as e:
        st.error(f"Sorular yüklenirken hata oluştu: {e}")# =================================================
# 8️⃣ AYARLAR VE RUTİN YÖNETİMİ
# =================================================
with tabs[7]:
    st.header("⚙️ Uygulama Ayarları ve Rutinler")
    st.info("Buraya eklediğiniz rutinler (örn: 'Her gün 50 soru', '20 paragraf oku') ajandada seçtiğiniz her gün otomatik olarak karşınıza çıkar.")
    
    col_set1, col_set2 = st.columns(2)
    
    with col_set1:
        st.subheader("🔁 Yeni Rutin Ekle")
        with st.form("routine_form", clear_on_submit=True):
            r_name = st.text_input("Rutin Adı", placeholder="Örn: 1 Saat Dahiliye Ses Kaydı")
            if st.form_submit_button("Ekle", type="primary", use_container_width=True):
                if r_name.strip():
                    # BULUT UYUMU: query_db ve isimli parametreler
                    query_db("INSERT INTO routines (task_name) VALUES (:rn)", 
                             {"rn": r_name.strip()}, is_change=True)
                    st.toast("Rutin eklendi! 🔁")
                    time.sleep(1)
                    st.rerun()
                else:
                    st.warning("Lütfen bir rutin adı girin.")
                    
    with col_set2:
        st.subheader("📋 Mevcut Rutinler")
        # BULUT UYUMU: query_db kullanımı
        routines = query_db("SELECT id, task_name FROM routines WHERE is_active=1")
        
        if routines:
            for rid, rname in routines:
                # Mobilde butonun alt satıra kaymaması için [0.85, 0.15] oranları
                rc1, rc2 = st.columns([0.85, 0.15]) 
                rc1.write(f"• {rname}")
                if rc2.button("🗑️", key=f"del_rut_{rid}"):
                    # BULUT UYUMU: Soft delete işlemi
                    query_db("UPDATE routines SET is_active=0 WHERE id=:id", {"id": rid}, is_change=True)
                    st.rerun()
        else:
            st.caption("Henüz aktif bir rutininiz yok.")
# =================================================