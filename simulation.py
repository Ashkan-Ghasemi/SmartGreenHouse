# -*- coding: utf-8 -*-
"""
Created on Thu Dec  3 23:51:52 2026

@author: Matin

Smart Greenhouse Simulator - adapted to fuzzy_logic.py
(Fuzzy-PI + LUT + Algorithm 1)

نکات کلیدی هماهنگ‌سازی با ماژول جدید:
- به‌جای get_fan_speed / get_humidity_fan / get_pump_speed / get_led_power
  از کلاس GreenhouseController استفاده می‌شود (چون توابع قدیمی حذف شده‌اند).
- کنترلر شیء stateful است (انتگرال‌گیر + PWM پمپ + پنجره) و در session_state
  نگه داشته می‌شود تا بین rerunها پایدار بماند.
- هر rerun استریملیت = STEP_SECONDS ثانیهٔ شبیه‌سازی (پیش‌فرض = ۵s، برابر
  کوچک‌ترین دورهٔ تطبیق در fuzzy_logic_1 یعنی LIGHT).
- فیزیک شبیه‌ساز نسبت به dt مقیاس می‌شود (scale = dt/60) تا رفتار «per-minute»
  قبلی حفظ شود.
- پنجره (window_open) از کنترلر جدید گرفته می‌شود و در فیزیک اعمال می‌شود.
- دستی→خودکار: کنترلر بازنشانی می‌شود تا از windup انتگرال‌گیر جلوگیری شود.
"""
import time
import streamlit as st
import matplotlib.pyplot as plt

import fuzzy_logic as fl   # ← اگر نام فایل را عوض کردید، این خط را تغییر دهید

import arabic_reshaper
from bidi.algorithm import get_display


def fa(text):
    """اصلاح اتصال حروف و جهت نوشتار فارسی برای Matplotlib."""
    return get_display(arabic_reshaper.reshape(str(text)))


# ---------- ثابت زمان‌بندی ------------------------------------------------------
# هر rerun استریملیت = STEP_SECONDS ثانیهٔ شبیه‌سازی.
# چرا ۵؟ چون LIGHT.period = 5s کوچک‌ترین دورهٔ تطبیق در fuzzy_logic_1 است.
# اگر dt بزرگ‌تر از کوچک‌ترین period باشد، `_advance` در GreenhouseController
# چند پریود را در یک فراخوانی می‌بلعد و رفتار کنترلر ناسازگار می‌شود.
STEP_SECONDS = 5.0

# =============================================================================
# تنظیمات اولیه صفحه
# =============================================================================
st.set_page_config(layout="wide", page_title="Smart Greenhouse")
st.title("🌱 شبیه‌ساز گلخانه هوشمند (کنترل فازی + IoT)")
st.write("این برنامه شبیه‌سازی نرم‌افزاری مقاله ما می باشد")

# =============================================================================
# پنل کناری
# =============================================================================
st.sidebar.header("🎯 مقادیر مطلوب (Setpoints)")
# مقدار پیش‌فرض دما از مقاله (بخش 6): 30.75 °C
target_temp = st.sidebar.slider("دمای مطلوب (°C)", 15.0, 40.0, 30.75)
target_rh = st.sidebar.slider("رطوبت مطلوب (%)", 20.0, 90.0, 60.0)
target_light = st.sidebar.slider("شدت روشنایی مطلوب (1-0)", 0.0, 1.0, 0.6)
target_soil = st.sidebar.slider("رطوبت خاک مطلوب (1-0)", 0.0, 1.0, 0.5)

st.sidebar.header("⚙️ کنترل دستی (۰ = خودکار)")
manual_fan = st.sidebar.slider("فن (%)", 0, 100, 0)
manual_pump = st.sidebar.slider("پمپ آب (%)", 0, 100, 0)
manual_led = st.sidebar.slider("روشنایی مصنوعی (%)", 0, 100, 0)

st.sidebar.header("🌤️ شرایط محیطی بیرون")
out_temp = st.sidebar.slider("دمای بیرون (°C)", 10.0, 40.0, 28.0)
out_rh = st.sidebar.slider("رطوبت بیرون (%)", 10.0, 100.0, 45.0)
sun_light = st.sidebar.slider("نور خورشید (1-0)", 0.0, 1.0, 0.2)

# =============================================================================
# حافظهٔ وضعیت (State) — شامل خود کنترلر برای ماندگاری انتگرال‌گیر/PWM/پنجره
# =============================================================================
if 'state' not in st.session_state:
    st.session_state.state = {
        # مقادیر اولیهٔ مطابق ToyGreenhouse (شکل‌های 22 و 23 مقاله)
        'temp': 43.0, 'rh': 75.0, 'light': 0.2, 'soil': 0.10,
        't_hist': [], 'temp_hist': [], 'rh_hist': [],
        'light_hist': [], 'soil_hist': [],
        'step': 0,
    }
if 'controller' not in st.session_state:
    st.session_state.controller = fl.GreenhouseController()
if 'sim_time' not in st.session_state:
    st.session_state.sim_time = 0.0
if 'running' not in st.session_state:
    st.session_state.running = False
if 'was_manual' not in st.session_state:
    st.session_state.was_manual = False

# =============================================================================
# دکمه‌های شروع و توقف
# =============================================================================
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
        st.success(f"🟢 در حال اجرا... (زمان شبیه‌سازی: {st.session_state.sim_time:.0f} ثانیه)")
    else:
        st.info("⚪ شبیه‌سازی متوقف است. برای شروع دکمه «شروع» را بزنید.")

# =============================================================================
# اجرای یک گام شبیه‌سازی (فقط اگر در حال اجرا باشد)
# =============================================================================
if st.session_state.running:
    s = st.session_state.state
    ctrl = st.session_state.controller

    # ۱. همگام‌سازی مرجع‌ها با اسلایدرها (واسط IoT کنترلر جدید)
    ctrl.set_reference('temp', target_temp)
    ctrl.set_reference('hum', target_rh)
    ctrl.set_reference('soil', target_soil)
    ctrl.set_reference('light', target_light)

    # ۲. تشخیص گذار خودکار → دستی: کنترلر نو تا انتگرال‌گیر windup نکند
    manual_active = (manual_fan > 0) or (manual_pump > 0) or (manual_led > 0)
    if manual_active and not st.session_state.was_manual:
        st.session_state.controller = fl.GreenhouseController()
        ctrl = st.session_state.controller
        ctrl.set_reference('temp', target_temp)
        ctrl.set_reference('hum', target_rh)
        ctrl.set_reference('soil', target_soil)
        ctrl.set_reference('light', target_light)
    st.session_state.was_manual = manual_active

    # ۳. خواندن سنسورها و فراخوانی کنترلر
    sensors = {'temp': s['temp'], 'rh': s['rh'],
               'soil': s['soil'], 'light': s['light']}
    t_sim = st.session_state.sim_time
    cmd = ctrl.tick(t_sim, sensors)

    # ۴. اعمال override دستی روی خروجی
    fan = manual_fan / 100.0 if manual_fan > 0 else cmd['fan']
    led = manual_led / 100.0 if manual_led > 0 else cmd['led']
    pump_duty = manual_pump / 100.0 if manual_pump > 0 else cmd['pump_duty']
    window_open = cmd.get('window_open', False)

    # ۵. فیزیک محیط — مقیاس‌شده با dt/60 تا رفتار «per-minute» قبلی حفظ شود
    dt = STEP_SECONDS
    scale = dt / 60.0

    # دما
    cooling = fan * 0.5 * (s['temp'] - out_temp) * scale
    heating = (sun_light * 0.8 + led * 0.5) * scale
    s['temp'] = s['temp'] - cooling + heating - 0.1 * scale
    if s['temp'] < out_temp:
        s['temp'] = out_temp

    # اثر پنجره (طبق منطق on/off مبتنی بر وضعیت فن در §4.2 مقاله)
    if window_open:
        s['temp'] -= 0.2 * max(0.0, s['temp'] - out_temp) * scale
        s['rh'] += 0.2 * (out_rh - s['rh']) * scale

    # رطوبت نسبی
    evap = 0.5 * (0.3 + 0.7 * s['soil']) * scale
    exchange = fan * 0.5 * (s['rh'] - out_rh) * scale
    s['rh'] = max(0.0, min(100.0, s['rh'] + evap - exchange))

    # رطوبت خاک (pump_duty میانگین PWM است؛ در fuzzy_logic_1 «مدت روشن بودن» است)
    s['soil'] = max(0.0, min(1.0,
        s['soil'] + pump_duty * 0.1 * scale - evap * 0.05))

    # نور
    target_light_val = max(0.0, min(1.0, sun_light + led * 0.5))
    s['light'] = s['light'] + 0.2 * scale * (target_light_val - s['light'])

    # ۶. پیشروی زمان و ذخیرهٔ تاریخچه (۵۰ نقطهٔ آخر)
    st.session_state.sim_time += STEP_SECONDS
    s['step'] += 1
    s['t_hist'].append(st.session_state.sim_time / 60.0)   # دقیقه
    s['temp_hist'].append(s['temp'])
    s['rh_hist'].append(s['rh'])
    s['light_hist'].append(s['light'])
    s['soil_hist'].append(s['soil'])
    if len(s['t_hist']) > 50:
        for k in ['t_hist', 'temp_hist', 'rh_hist', 'light_hist', 'soil_hist']:
            s[k] = s[k][-50:]

# =============================================================================
# نمایش اعداد فعلی
# =============================================================================
s = st.session_state.state
st.subheader("📊 وضعیت فعلی")
col1, col2, col3, col4 = st.columns(4)
col1.metric("دمای داخل (°C)", f"{s['temp']:.1f}", f"هدف: {target_temp}")
col2.metric("رطوبت هوا (%)", f"{s['rh']:.1f}", f"هدف: {target_rh}")
col3.metric("شدت نور", f"{s['light']:.2f}", f"هدف: {target_light}")
col4.metric("رطوبت خاک", f"{s['soil']:.2f}", f"هدف: {target_soil}")

# ردیف دوم: خروجی کنترلر (فن / پمپ / LED / پنجره)
ctrl_now = st.session_state.controller
last_cmd = getattr(ctrl_now, 'last_cmd', None)
if last_cmd:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("فن (%)", f"{100 * last_cmd.get('fan', 0):.0f}")
    c2.metric("پمپ duty (%)", f"{100 * last_cmd.get('pump_duty', 0):.0f}")
    c3.metric("LED (%)", f"{100 * last_cmd.get('led', 0):.0f}")
    c4.metric("پنجره", "باز" if last_cmd.get('window_open') else "بسته")

# =============================================================================
# رسم ۴ نمودار با Matplotlib
# =============================================================================
if len(s['t_hist']) > 1:
    try:
        is_dark = st.context.theme.type == "dark"
    except Exception:
        is_dark = st.get_option("theme.base") == "dark"

    if is_dark:
        fig_bg, ax_bg = "#0e1117", "#161b22"
        text_color, grid_color, spine_color = "#f0f2f6", "#64748b", "#64748b"
        legend_bg = "#202938"
        series_colors = {"temp": "#ff6b6b", "rh": "#60a5fa",
                         "soil": "#4ade80", "light": "#facc15",
                         "reference": "#a1a1aa"}
    else:
        fig_bg = ax_bg = "#ffffff"
        text_color, grid_color, spine_color = "#262730", "#9ca3af", "#9ca3af"
        legend_bg = "#ffffff"
        series_colors = {"temp": "#e53935", "rh": "#1565c0",
                         "soil": "#2e7d32", "light": "#d4a900",
                         "reference": "#777777"}

    fig, axs = plt.subplots(2, 2, figsize=(12, 8), facecolor=fig_bg)
    fig.tight_layout(pad=4.0)

    for ax in axs.flat:
        ax.set_facecolor(ax_bg)
        ax.tick_params(axis="both", colors=text_color)
        ax.xaxis.label.set_color(text_color)
        ax.yaxis.label.set_color(text_color)
        ax.title.set_color(text_color)
        for spine in ax.spines.values():
            spine.set_color(spine_color)
        ax.grid(True, color=grid_color, alpha=0.25)

    # دما
    axs[0, 0].plot(s['t_hist'], s['temp_hist'], color=series_colors["temp"],
                   linewidth=2, label=fa('دمای داخل'))
    axs[0, 0].axhline(target_temp, color=series_colors["temp"],
                      linestyle='--', label=fa('دمای مطلوب'))
    axs[0, 0].axhline(out_temp, color=series_colors["reference"],
                      linestyle=':', label=fa('دمای بیرون'))
    axs[0, 0].set_title(fa("دما (°C)"))
    axs[0, 0].set_xlabel(fa("زمان (دقیقه)"))

    # رطوبت هوا
    axs[0, 1].plot(s['t_hist'], s['rh_hist'], color=series_colors["rh"],
                   linewidth=2, label=fa('رطوبت داخل'))
    axs[0, 1].axhline(target_rh, color=series_colors["rh"],
                      linestyle='--', label=fa('رطوبت مطلوب'))
    axs[0, 1].axhline(out_rh, color=series_colors["reference"],
                      linestyle=':', label=fa('رطوبت بیرون'))
    axs[0, 1].set_title(fa("رطوبت هوا (%)"))
    axs[0, 1].set_xlabel(fa("زمان (دقیقه)"))

    # رطوبت خاک
    axs[1, 0].plot(s['t_hist'], s['soil_hist'], color=series_colors["soil"],
                   linewidth=2, label=fa('رطوبت خاک'))
    axs[1, 0].axhline(target_soil, color=series_colors["soil"],
                      linestyle='--', label=fa('هدف'))
    axs[1, 0].set_title(fa("رطوبت خاک"))
    axs[1, 0].set_xlabel(fa("زمان (دقیقه)"))

    # شدت نور
    axs[1, 1].plot(s['t_hist'], s['light_hist'], color=series_colors["light"],
                   linewidth=2, label=fa('شدت نور'))
    axs[1, 1].axhline(target_light, color=series_colors["light"],
                      linestyle='--', label=fa('هدف'))
    axs[1, 1].axhline(sun_light, color=series_colors["reference"],
                      linestyle=':', label=fa('نور خورشید'))
    axs[1, 1].set_title(fa("شدت نور"))
    axs[1, 1].set_xlabel(fa("زمان (دقیقه)"))

    for ax in axs.flat:
        legend = ax.legend(loc='upper left', facecolor=legend_bg,
                           edgecolor=spine_color, framealpha=0.95)
        for label in legend.get_texts():
            label.set_color(text_color)

    st.pyplot(fig, use_container_width=True)
    plt.close(fig)

if st.session_state.running:
    time.sleep(1)
    st.rerun()