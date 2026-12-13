# -*- coding: utf-8 -*-
"""
@author: Ali
"""

import numpy as np

# ==========================================
# توابع عضویت پایه (مطابق شکل‌های ۱۲ و ۱۳ مقاله)
# ==========================================
def trimf(x, a, b, c):
    """تابع عضویت مثلثی (با مدیریت حالت‌های خاص)"""
    if b == a and c == b:
        return np.where(x == b, 1.0, 0.0)
    elif b == a:
        return np.clip((c - x) / (c - b), 0, 1)
    elif c == b:
        return np.clip((x - a) / (b - a), 0, 1)
    else:
        return np.minimum(
            np.clip((x - a) / (b - a), 0, 1),
            np.clip((c - x) / (c - b), 0, 1)
        )

def trapmf(x, a, b, c, d):
    """تابع عضویت ذوزنقه‌ای (با مدیریت شانه‌های عمودی a==b یا c==d)"""
    # شانه سمت چپ
    if b == a:
        left = np.where(x >= a, 1.0, 0.0)
    else:
        left = np.clip((x - a) / (b - a), 0, 1)
    
    # شانه سمت راست
    if d == c:
        right = np.where(x <= c, 1.0, 0.0)
    else:
        right = np.clip((d - x) / (d - c), 0, 1)
    
    return np.minimum(left, right)

# ==========================================
# موتور استنتاج فازی ممدانی (Mamdani FIS)
# ==========================================
def mamdani_fis(value, input_mfs, output_mfs, rules, out_range=(0.0, 1.0)):
    # ۱. فازی‌سازی
    memberships = {name: mf(value) for name, mf in input_mfs.items()}
    
    # ۲. استنتاج و تجمیع
    out_x = np.linspace(out_range[0], out_range[1], 100)
    aggregated = np.zeros_like(out_x)
    
    for in_set, out_set in rules:
        strength = memberships[in_set]
        if strength > 0:
            clipped = np.minimum(strength, [output_mfs[out_set](x) for x in out_x])
            aggregated = np.maximum(aggregated, clipped)
            
    # ۳. دیفازی‌سازی (مرکز ثقل)
    area = np.sum(aggregated)
    if area == 0:
        return 0.0
    return np.sum(out_x * aggregated) / area

# ==========================================
# کنترل‌کننده دما (منطبق بر شکل ۱۲، ۱۳، ۱۴ و جدول ۳ مقاله)
# ==========================================
TEMP_MFS = {
    'Low': lambda x: trapmf(x, 0, 0, 10, 18),
    'Desired': lambda x: trimf(x, 16, 22, 28),
    'Medium': lambda x: trimf(x, 26, 30, 34),
    'Medium_High': lambda x: trimf(x, 32, 36, 40),
    'High': lambda x: trapmf(x, 38.25, 43.3, 50, 50)
}

FAN_MFS = {
    'Off': lambda x: trapmf(x, 0, 0, 0.025, 0.1),
    'Low': lambda x: trimf(x, 0, 0.2, 0.4),
    'Medium': lambda x: trimf(x, 0.3, 0.5, 0.7),
    'High': lambda x: trapmf(x, 0.6, 0.75, 1, 1)
}

TEMP_RULES = [
    ('Low', 'Off'), ('Desired', 'Off'), ('Medium', 'Low'),
    ('Medium_High', 'Medium'), ('High', 'High')
]

def get_fan_speed(temp):
    """محاسبه قدرت فن (۰ تا ۱) بر اساس دمای فعلی گلخانه"""
    return mamdani_fis(temp, TEMP_MFS, FAN_MFS, TEMP_RULES)

# ==========================================
# کنترل‌کننده‌های ساده برای سایر پارامترها
# ==========================================
ERR_MFS = {
    'Neg': lambda x: trapmf(x, -1, -1, -0.3, 0),
    'Zero': lambda x: trimf(x, -0.2, 0, 0.2),
    'Pos': lambda x: trapmf(x, 0, 0.3, 1, 1)
}

OUT_MFS = {
    'Off': lambda x: trapmf(x, 0, 0, 0.05, 0.1),
    'Low': lambda x: trimf(x, 0.05, 0.25, 0.5),
    'High': lambda x: trapmf(x, 0.5, 0.7, 1, 1)
}

RULES = [
    ('Neg', 'Off'),     # اگر در محدوده هدف یا بالاتر بود، عملگر خاموش
    ('Zero', 'Off'),    # اگر دقیقاً روی هدف بود، خاموش
    ('Pos', 'High'),    # اگر پایین‌تر از هدف بود، عملگر روشن
]

def generic_fuzzy(error, scale):
    norm_err = np.clip(error / scale, -1.0, 1.0)
    return mamdani_fis(norm_err, ERR_MFS, OUT_MFS, RULES)

# ---- توابع عمومی (همه خطا-محور) ----
def get_fan_speed(temp, target):
    """فن خنک‌کننده: خطا = (دمای فعلی - دمای هدف). مثبت = گرم است."""
    return generic_fuzzy(temp - target, 5.0)  # ۵ درجه خطا = حداکثر فن

def get_humidity_fan(rh, target):
    """فن تخلیه رطوبت: خطا = (رطوبت فعلی - هدف). مثبت = مرطوب است."""
    return generic_fuzzy(rh - target, 20.0)

def get_pump_speed(soil, target):
    """پمپ آب: خطا = (هدف - خاک). مثبت = خشک است."""
    return generic_fuzzy(target - soil, 0.3)

def get_led_power(light, target):
    """LED: خطا = (هدف - نور). مثبت = تاریک است."""
    return generic_fuzzy(target - light, 0.3)
