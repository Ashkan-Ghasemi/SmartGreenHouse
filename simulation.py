# -*- coding: utf-8 -*-
"""
Created on Thu Dec  3 23:51:52 2026

@author: Matin
"""
import streamlit as st
import matplotlib.pyplot as plt
import time
import fuzzy_logic as fl

import arabic_reshaper
from bidi.algorithm import get_display

def fa(text):
    """اصلاح اتصال حروف و جهت نوشتار فارسی برای Matplotlib."""
    return get_display(arabic_reshaper.reshape(str(text)))

# ==========================================
# تنظیمات اولیه صفحه
# ==========================================
st.set_page_config(layout="wide", page_title="Smart Greenhouse")
st.title("🌱 شبیه‌ساز گلخانه هوشمند (کنترل فازی + IoT)")
st.write("این برنامه شبیه‌سازی نرم‌افزاری مقاله ما می باشد")

# ==========================================
# پنل کناری: ورودی‌های کاربر
# ==========================================
st.sidebar.header("🎯 مقادیر مطلوب (Setpoints)")
target_temp = st.sidebar.slider("دمای مطلوب (°C)", 15.0, 40.0, 25.0)
target_rh = st.sidebar.slider("رطوبت مطلوب (%)", 20.0, 90.0, 60.0)
target_light = st.sidebar.slider("شدت روشنایی مطلوب (1-0)", 0.0, 1.0, 0.6)
target_soil = st.sidebar.slider("رطوبت خاک مطلوب (1-0)", 0.0, 1.0, 0.5)

st.sidebar.header("⚙️ کنترل دستی (۰ = خودکار)")
manual_fan = st.sidebar.slider("فن (%)", 0, 100, 0)
manual_pump = st.sidebar.slider("پمپ آب (%)", 0, 100, 0)
manual_led = st.sidebar.slider("روشنایی مصنوعی (%)", 0, 100, 0)

st.sidebar.header("🌤️ شرایط محیطی بیرون")
out_temp = st.sidebar.slider("دمای بیرون (°C)", 10.0, 40.0, 22.0)
out_rh = st.sidebar.slider("رطوبت بیرون (%)", 10.0, 100.0, 50.0)
sun_light = st.sidebar.slider("نور خورشید (1-0)", 0.0, 1.0, 0.3)

# ==========================================
# حافظه وضعیت (State) — در طول اجرا حفظ می‌شود
# ==========================================
if 'state' not in st.session_state:
    st.session_state.state = {
        'temp': 32.0, 'rh': 70.0, 'light': 0.2, 'soil': 0.3,
        't_hist': [], 'temp_hist': [], 'rh_hist': [], 'light_hist': [], 'soil_hist': [],
        'step': 0
    }
if 'running' not in st.session_state:
    st.session_state.running = False

# ==========================================
# دکمه‌های شروع و توقف
# ==========================================
col_start, col_stop, col_status = st.columns([1, 1, 3])
with col_start:
    if st.button("▶️ شروع شبیه‌سازی", disabled=st.session_state.running,
                 use_container_width=True, type="primary"):
        st.session_state.running = True
        st.rerun()
with col_stop:
    if st.button("⏹️ توقف شبیه‌سازی", disabled=not st.session_state.running,
                 use_container_width=True):
        st.session_state.running = False
        st.rerun()
with col_status:
    if st.session_state.running:
        st.success(f"🟢 در حال اجرا... (دقیقه شبیه‌سازی‌شده: {st.session_state.state['step']})")
    else:
        st.info("⚪ شبیه‌سازی متوقف است. برای شروع دکمه «شروع» را بزنید.")

# ==========================================
# اجرای یک گام شبیه‌سازی (فقط اگر در حال اجرا باشد)
# ==========================================
if st.session_state.running:
    s = st.session_state.state

    # ۱. کنترل‌کننده‌های فازی
    if manual_fan > 0:
        fan = manual_fan / 100.0
    else:
        # قانون مقاله: اگر بیرون گرم‌تر است، فن روشن نمی‌شود
        fan = 0.0 if s['temp'] <= out_temp else fl.get_fan_speed(s['temp'], target_temp)

    hum_fan = manual_fan / 100.0 if manual_fan > 0 else fl.get_humidity_fan(s['rh'], target_rh)
    total_fan = max(fan, hum_fan)

    pump = manual_pump / 100.0 if manual_pump > 0 else fl.get_pump_speed(s['soil'], target_soil)
    led = manual_led / 100.0 if manual_led > 0 else fl.get_led_power(s['light'], target_light)

    # ۲. شبیه‌سازی فیزیک محیط (طبق قوانین طبیعی مقاله)
    cooling = total_fan * 0.5 * (s['temp'] - out_temp)
    heating = sun_light * 0.8 + led * 0.5
    s['temp'] = s['temp'] - cooling + heating - 0.1
    if s['temp'] < out_temp:  # فن نمی‌تواند دما را کمتر از بیرون کند
        s['temp'] = out_temp

    evap = 0.5 * (0.3 + 0.7 * s['soil'])
    exchange = total_fan * 0.5 * (s['rh'] - out_rh)
    s['rh'] = max(0.0, min(100.0, s['rh'] + evap - exchange))

    s['soil'] = max(0.0, min(1.0, s['soil'] + pump * 0.1 - evap * 0.05))
    target_light_val = max(0.0, min(1.0, sun_light + led * 0.5))
    s['light'] = s['light'] + 0.2 * (target_light_val - s['light'])   # اینرسی نور

    # ۳. ذخیره تاریخچه (فقط ۵۰ نقطه آخر)
    s['step'] += 1
    s['t_hist'].append(s['step'])
    s['temp_hist'].append(s['temp'])
    s['rh_hist'].append(s['rh'])
    s['light_hist'].append(s['light'])
    s['soil_hist'].append(s['soil'])
    if len(s['t_hist']) > 50:
        for k in ['t_hist', 'temp_hist', 'rh_hist', 'light_hist', 'soil_hist']:
            s[k] = s[k][-50:]

# ==========================================
# نمایش اعداد فعلی (همیشه، چه در حال اجرا چه متوقف)
# ==========================================
s = st.session_state.state
st.subheader("📊 وضعیت فعلی")
col1, col2, col3, col4 = st.columns(4)
col1.metric("دمای داخل (°C)", f"{s['temp']:.1f}", f"هدف: {target_temp}")
col2.metric("رطوبت هوا (%)", f"{s['rh']:.1f}", f"هدف: {target_rh}")
col3.metric("شدت نور", f"{s['light']:.2f}", f"هدف: {target_light}")
col4.metric("رطوبت خاک", f"{s['soil']:.2f}", f"هدف: {target_soil}")

# ==========================================
# رسم ۴ نمودار با Matplotlib (هماهنگ با تم روشن/تیره Streamlit)
# ==========================================
if len(s['t_hist']) > 1:
    
    try:
        is_dark = st.context.theme.type == "dark"
    except Exception:
        is_dark = st.get_option("theme.base") == "dark"

    if is_dark:
        fig_bg = "#0e1117"
        ax_bg = "#161b22"
        text_color = "#f0f2f6"
        grid_color = "#64748b"
        spine_color = "#64748b"
        legend_bg = "#202938"
        series_colors = {
            "temp": "#ff6b6b",
            "rh": "#60a5fa",
            "soil": "#4ade80",
            "light": "#facc15",
            "reference": "#a1a1aa",
        }
    else:
        fig_bg = "#ffffff"
        ax_bg = "#ffffff"
        text_color = "#262730"
        grid_color = "#9ca3af"
        spine_color = "#9ca3af"
        legend_bg = "#ffffff"
        series_colors = {
            "temp": "#e53935",
            "rh": "#1565c0",
            "soil": "#2e7d32",
            "light": "#d4a900",
            "reference": "#777777",
        }

    fig, axs = plt.subplots(2, 2, figsize=(12, 8), facecolor=fig_bg)
    fig.tight_layout(pad=4.0)

    # ظاهر مشترک تمام نمودارها
    for ax in axs.flat:
        ax.set_facecolor(ax_bg)
        ax.tick_params(axis="both", colors=text_color)
        ax.xaxis.label.set_color(text_color)
        ax.yaxis.label.set_color(text_color)
        ax.title.set_color(text_color)
        for spine in ax.spines.values():
            spine.set_color(spine_color)
        ax.grid(True, color=grid_color, alpha=0.25)

    # نمودار دما
    axs[0, 0].plot(s['t_hist'], s['temp_hist'], color=series_colors["temp"],
                   linewidth=2, label=fa('دمای داخل'))
    axs[0, 0].axhline(target_temp, color=series_colors["temp"],
                      linestyle='--', label=fa('دمای مطلوب'))
    axs[0, 0].axhline(out_temp, color=series_colors["reference"],
                      linestyle=':', label=fa('دمای بیرون'))
    axs[0, 0].set_title(fa("دما (°C)"))

    # نمودار رطوبت هوا
    axs[0, 1].plot(s['t_hist'], s['rh_hist'], color=series_colors["rh"],
                   linewidth=2, label=fa('رطوبت داخل'))
    axs[0, 1].axhline(target_rh, color=series_colors["rh"],
                      linestyle='--', label=fa('رطوبت مطلوب'))
    axs[0, 1].axhline(out_rh, color=series_colors["reference"],
                      linestyle=':', label=fa('رطوبت بیرون'))
    axs[0, 1].set_title(fa("رطوبت هوا (%)"))

    # نمودار رطوبت خاک
    axs[1, 0].plot(s['t_hist'], s['soil_hist'], color=series_colors["soil"],
                   linewidth=2, label=fa('رطوبت خاک'))
    axs[1, 0].axhline(target_soil, color=series_colors["soil"],
                      linestyle='--', label=fa('هدف'))
    axs[1, 0].set_title(fa("رطوبت خاک"))

    # نمودار شدت نور
    axs[1, 1].plot(s['t_hist'], s['light_hist'], color=series_colors["light"],
                   linewidth=2, label=fa('شدت نور'))
    axs[1, 1].axhline(target_light, color=series_colors["light"],
                      linestyle='--', label=fa('هدف'))
    axs[1, 1].axhline(sun_light, color=series_colors["reference"],
                      linestyle=':', label=fa('نور خورشید'))
    axs[1, 1].set_title(fa("شدت نور"))

    # هماهنگ‌کردن رنگ متن و کادر راهنمای نمودارها با تم
    for ax in axs.flat:
        legend = ax.legend(loc='upper left', facecolor=legend_bg,
                           edgecolor=spine_color, framealpha=0.95)
        for label in legend.get_texts():
            label.set_color(text_color)

    st.pyplot(fig, use_container_width=True)
    plt.close(fig)  # جلوگیری از نشتی حافظه

if st.session_state.running:
    time.sleep(1)
    st.rerun()
