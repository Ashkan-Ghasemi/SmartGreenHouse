# -*- coding: utf-8 -*-
"""
fuzzy_logic_1.py  --  نسخهٔ اصلاح‌شده و منطبق با روش مقالهٔ Thomopoulos et al. (2024)
"A small-scale smart greenhouse: fuzzy logic + IoT", Smart Agricultural Technology 8, 100446.

فقط به numpy نیاز دارد.   اجرا:   python fuzzy_logic_1.py            (آزمون + شبیه‌سازی)
                                  python fuzzy_logic_1.py selftest   (فقط آزمون)
                                  python fuzzy_logic_1.py plot       (ساخت نمودار fuzzy_logic_1_demo.png)

نگاشت بخش‌های کد به مقاله
---------------------------------------------------------------------------------------------
 بخش 1 و 2   trimf / trapmf / mamdani_fis           ->  §4.1 ، شکل‌های 11 تا 14 (مثال دما -> فن = 0.637)
 بخش 3        PI_MFS, RULE_TABLE                    ->  شکل‌های 17 و 18 و «جدول 3» (۲۵ قانون)
 بخش 4        LookupTableFIS                        ->  §4.2: پیاده‌سازی FIS با جدول جست‌وجو (نزدیک‌ترین مقدار)
 بخش 5        FuzzyPIController                     ->  شکل 16: ورودی‌ها e و Δe  ->  FIS  ->  Δu  ->  انتگرال‌گیر  ->  u (PWM)
 بخش 6        GreenhouseController                  ->  شکل 15 (چهار زیرسیستم) + الگوریتم 1 + «پنجره = on/off وابسته به فن»
                                                        + PWM پمپ = «مدت روشن بودن» + واسط IoT (publish / set_reference)
 بخش 7        ToyGreenhouse, run_algorithm1         ->  فقط برای آزمون حلقه‌بسته (شبیه شکل‌های 22 و 23)؛ مدل فیزیکی در مقاله نیست

آنچه از مقاله «استخراج» شده و آنچه «انتخاب مهندسی» است (صادقانه)
---------------------------------------------------------------------------------------------
 * ساختار روش (دو ورودی e/Δe، یک خروجی Δu، انتگرال‌گیر، ۲۵ قانون، LUT، چهار زیرسیستم، الگوریتم 1) از متن مقاله است.
 * پارامترهای عددی توابع عضویت از روی شکل‌های 12، 13، 17 و 18 خوانده شده‌اند (مقاله جدول عددی نداده). این خوانش با
   اندازه‌گیری مستقیم پیکسل‌های خود شکل‌ها راستی‌آزمایی شده است: همهٔ لبه‌ها تا کمتر از 0.02 واحد (زیر نیم‌پیکسل)
   می‌خوانند؛ تنها پای چپ مجموعهٔ High در شکل 12 حدود ±0.07 °C عدم‌قطعیت دارد (شکل: 38.32، مثال شکل 14: 38.25..38.28).
 * شکل 14 در MATLAB R2021a محاسبه شده (متن مقاله). ابزار MATLAB مرکز ثقل را روی 101 نقطهٔ نمونه‌برداری‌شدهٔ جهان خروجی
   می‌گیرد؛ با MATLAB_COMPAT=True (پیش‌فرض) همین روش و پای High = 38.28 به‌کار می‌رود و مثال 39.1 °C دقیقاً 0.637 می‌شود.
   با MATLAB_COMPAT=False مرکز ثقل پیوسته (2001 نقطه) و High = 38.25 (خروجی 0.6368) است.
 * ضرایب مقیاس (e_scale, de_scale, du_scale) و دورهٔ تطبیق هر زیرسیستم، و مقادیر مرجع رطوبت/خاک/نور،
   در مقاله نیامده‌اند و انتخاب مهندسی من‌اند. دمای مرجع 30.75 °C از متن مقاله (بخش 6) است.
 * اتصال واقعی به Arduino Cloud / سخت‌افزار در این فایل نیست؛ فقط واسط نرم‌افزاری (publisher / set_reference) هست.
"""
import math
import sys

import numpy as np


def clip(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


# حالت «سازگار با MATLAB» (توضیح در بالای فایل): 101 نقطه برای مرکز ثقل و پای High = 38.28
MATLAB_COMPAT = True
CENTROID_POINTS = 101 if MATLAB_COMPAT else 2001
HIGH_FOOT = 38.28 if MATLAB_COMPAT else 38.25


# ==========================================================================================
# 1) توابع عضویت پایه (معادلهٔ مثلثی و ذوزنقه‌ای؛ شانهٔ عمودی برای a==b یا c==d)
# ==========================================================================================
def _up(x, lo, hi):
    x = np.asarray(x, dtype=float)
    if hi <= lo:
        return (x >= lo).astype(float)
    return np.clip((x - lo) / (hi - lo), 0.0, 1.0)


def _down(x, lo, hi):
    x = np.asarray(x, dtype=float)
    if hi <= lo:
        return (x <= lo).astype(float)
    return np.clip((hi - x) / (hi - lo), 0.0, 1.0)


def trapmf(x, a, b, c, d):
    """ذوزنقه‌ای [a b c d] (روی آرایه هم کار می‌کند)."""
    return np.minimum(_up(x, a, b), _down(x, c, d))


def trimf(x, a, b, c):
    """مثلثی [a b c] (روی آرایه هم کار می‌کند)."""
    return np.minimum(_up(x, a, b), _down(x, b, c))


# ==========================================================================================
# 2) موتور ممدانی تک‌ورودی + مثال آموزشی §4.1  (دما -> فن؛ شکل‌های 12، 13، 14)
# ==========================================================================================
def mamdani_fis(value, input_mfs, output_mfs, rules, out_range=(0.0, 1.0), n_points=None):
    """
    ممدانی: AND/implication = min ، aggregation = max ، دیفازی‌سازی = مرکز ثقل (Centroid).
    value باید «اسکالر» باشد. n_points=None یعنی CENTROID_POINTS (101 نقطه مثل MATLAB یا 2001 نقطه؛ بالا را ببینید).
    """
    if n_points is None:
        n_points = CENTROID_POINTS
    mu = {name: float(f(value)) for name, f in input_mfs.items()}
    out_x = np.linspace(out_range[0], out_range[1], n_points)
    agg = np.zeros_like(out_x)
    for in_set, out_set in rules:
        s = mu[in_set]
        if s > 0.0:
            agg = np.maximum(agg, np.minimum(s, output_mfs[out_set](out_x)))
    area = float(agg.sum())
    return float((out_x * agg).sum() / area) if area > 0.0 else 0.0


TEMP_MFS = {
    'Low': lambda x: trapmf(x, 0, 0, 10, 18),
    'Desired': lambda x: trimf(x, 16, 22, 28),
    'Medium': lambda x: trimf(x, 26, 30, 34),
    'Medium_High': lambda x: trimf(x, 32, 36, 40),
    'High': lambda x: trapmf(x, HIGH_FOOT, 43.3, 50, 50),
}
FAN_MFS = {
    'Off': lambda x: trapmf(x, 0, 0, 0.025, 0.1),
    'Low': lambda x: trimf(x, 0, 0.2, 0.4),
    'Medium': lambda x: trimf(x, 0.3, 0.5, 0.7),
    'High': lambda x: trapmf(x, 0.6, 0.75, 1, 1),
}
TEMP_RULES = [('Low', 'Off'), ('Desired', 'Off'), ('Medium', 'Low'),
              ('Medium_High', 'Medium'), ('High', 'High')]


def get_fan_speed_example(temp):
    """مثال توضیحی §4.1 (فقط برای نمایش FIS تک‌ورودی؛ کنترلر اصلی مقاله Fuzzy-PI است). 39.1 °C -> 0.637."""
    return mamdani_fis(temp, TEMP_MFS, FAN_MFS, TEMP_RULES)


# ==========================================================================================
# 3) توابع عضویت شکل‌های 17/18 و جدول 3 (۲۵ قانون)  --  FIS دو‌ورودی e و Δe  ->  Δu
# ==========================================================================================
LEVELS = ("NL", "NS", "ZE", "PS", "PL")   # بزرگ‌منفی، کوچک‌منفی، صفر، کوچک‌مثبت، بزرگ‌مثبت

# ورودی‌ها (e, Δe) و خروجی Δu هر سه روی [-1, 1] و با همین توابع (مقاله: «normalized in [-1,1]»)
PI_MFS = {
    'NL': lambda x: trapmf(x, -1.0, -1.0, -0.7, -0.4),
    'NS': lambda x: trimf(x, -0.75, -0.4, -0.05),
    'ZE': lambda x: trapmf(x, -0.45, -0.15, 0.15, 0.45),
    'PS': lambda x: trimf(x, 0.05, 0.4, 0.75),
    'PL': lambda x: trapmf(x, 0.4, 0.7, 1.0, 1.0),
}

# جدول 3 مقاله: سطر = e ، ستون = Δe ، خانه = Δu
RULE_TABLE = {
    'NL': {'NL': 'NL', 'NS': 'NL', 'ZE': 'NL', 'PS': 'NS', 'PL': 'ZE'},
    'NS': {'NL': 'NL', 'NS': 'NL', 'ZE': 'NS', 'PS': 'ZE', 'PL': 'PS'},
    'ZE': {'NL': 'NL', 'NS': 'NS', 'ZE': 'ZE', 'PS': 'PS', 'PL': 'PL'},
    'PS': {'NL': 'NS', 'NS': 'ZE', 'ZE': 'PS', 'PS': 'PL', 'PL': 'PL'},
    'PL': {'NL': 'ZE', 'NS': 'PS', 'ZE': 'PL', 'PS': 'PL', 'PL': 'PL'},
}
PI_RULES = [((te, td), RULE_TABLE[te][td]) for te in LEVELS for td in LEVELS]   # 25 قانون

_Y = np.linspace(-1.0, 1.0, CENTROID_POINTS)                   # جهان گفتمان Δu
_OUT = {k: f(_Y) for k, f in PI_MFS.items()}


def fuzzy_du_batch(e, de):
    """
    موتور ممدانی دو‌ورودی (برداری): e و Δe نرمال‌شده در [-1,1] -> Δu در [-1,1].
    قانون: min(μ_e, μ_Δe) (AND) ، implication = min ، aggregation = max ، دیفازی‌سازی = centroid.
    """
    e = np.clip(np.atleast_1d(np.asarray(e, dtype=float)), -1.0, 1.0)
    de = np.clip(np.atleast_1d(np.asarray(de, dtype=float)), -1.0, 1.0)
    mu_e = {k: f(e) for k, f in PI_MFS.items()}
    mu_de = {k: f(de) for k, f in PI_MFS.items()}
    agg = np.zeros((e.size, _Y.size))
    for (te, td), cons in PI_RULES:
        w = np.minimum(mu_e[te], mu_de[td])                                  # قدرت قانون
        np.maximum(agg, np.minimum(w[:, None], _OUT[cons][None, :]), out=agg)
    return (agg * _Y).sum(axis=1) / agg.sum(axis=1)


def fuzzy_du(e, de):
    return float(fuzzy_du_batch(e, de)[0])


# ==========================================================================================
# 4) پیاده‌سازی FIS با «جدول جست‌وجو» (§4.2): ورودی‌ها به نزدیک‌ترین مقدار استاندارد وصل می‌شوند
# ==========================================================================================
class LookupTableFIS:
    """کل Fuzzification/Inference/Defuzzification یک‌بار offline محاسبه و در جدول n×n ذخیره می‌شود."""

    def __init__(self, step=0.02):
        n = int(round(2.0 / step)) + 1
        if step <= 0 or abs((n - 1) * step - 2.0) > 1e-9:
            raise ValueError("step must be a positive divisor of 2.0 (e.g. 0.02, 0.05, 0.1)")
        self.step, self.n = float(step), n
        self.grid = np.linspace(-1.0, 1.0, n)
        self.table = np.vstack([fuzzy_du_batch(np.full(n, ei), self.grid) for ei in self.grid])
        self._rows = self.table.tolist()

    def index(self, x):
        if not math.isfinite(x):
            raise ValueError("non-finite value passed to lookup table")
        i = int(math.floor((clip(x, -1.0, 1.0) + 1.0) / self.step + 0.5))   # نزدیک‌ترین گره
        return min(max(i, 0), self.n - 1)

    def __call__(self, e, de):
        return self._rows[self.index(e)][self.index(de)]


_LUT_CACHE = {}


def default_lut(step=0.02):
    if step not in _LUT_CACHE:
        _LUT_CACHE[step] = LookupTableFIS(step)
    return _LUT_CACHE[step]


# ==========================================================================================
# 5) کنترلر Fuzzy-PI (شکل 16)
# ==========================================================================================
class FuzzyPIController:
    """
        e(k)  = ref - meas            (برای عملگر «معکوس» مثل فن: e = meas - ref  ->  reverse=True)
        Δe(k) = e(k) - e(k-1)
        Δu    = FIS( e/e_scale , Δe/de_scale )  ∈ [-1,1]        (جدول جست‌وجو؛ ورودی‌ها در [-1,1] قطع می‌شوند)
        u(k)  = clip( u(k-1) + du_scale·Δu , 0 , 1 )            (انتگرال‌گیر + ضدّ windup)  ->  PWM
    """

    def __init__(self, e_scale, de_scale, du_scale, reverse=False, lut=None):
        for name, v in (("e_scale", e_scale), ("de_scale", de_scale), ("du_scale", du_scale)):
            if not (math.isfinite(v) and v > 0):
                raise ValueError(f"{name} must be a positive finite number")
        self.e_scale, self.de_scale, self.du_scale = float(e_scale), float(de_scale), float(du_scale)
        self.reverse = bool(reverse)
        self.lut = lut if lut is not None else default_lut()
        self.u = 0.0
        self._e_prev = None

    def reset(self, u=0.0):
        self.u = clip(float(u), 0.0, 1.0)
        self._e_prev = None

    def step(self, ref, meas):
        if not (math.isfinite(ref) and math.isfinite(meas)):
            return self.u                                  # سنسور خراب (NaN): خروجی قبلی حفظ می‌شود
        e = (meas - ref) if self.reverse else (ref - meas)
        de = 0.0 if self._e_prev is None else e - self._e_prev
        du = self.du_scale * self.lut(clip(e / self.e_scale, -1.0, 1.0),
                                      clip(de / self.de_scale, -1.0, 1.0))
        self.u = clip(self.u + du, 0.0, 1.0)
        self._e_prev = e
        return self.u


# ==========================================================================================
# 6) چهار زیرسیستم شکل 15 + الگوریتم 1 + پنجره + PWM پمپ + واسط IoT
# ==========================================================================================
class Tuning:
    """دورهٔ تطبیق (s) و ضرایب مقیاس یک زیرسیستم (انتخاب مهندسی، نه از مقاله)."""

    def __init__(self, period, e_scale, de_scale, du_scale):
        self.period, self.e_scale, self.de_scale, self.du_scale = period, e_scale, de_scale, du_scale


class GreenhouseConfig:
    def __init__(self):
        # مقادیر مرجع (الگوریتم 1، گام 1). دما از مقاله؛ بقیه انتخاب پیش‌فرض (قابل تغییر از داشبورد/ابر)
        self.refs = {"temp": 30.75, "hum": 60.0, "soil": 0.50, "light": 0.60}
        self.tuning = {
            "temp": Tuning(10.0, 8.0, 0.25, 0.12),    # °C    -> فن (reverse)
            "hum": Tuning(10.0, 20.0, 1.0, 0.10),     # %RH   -> فن (reverse)
            "soil": Tuning(30.0, 0.1, 0.005, 0.25),   # کسر   -> پمپ  (پلنت انتگرال‌گیر است؛ de_scale کوچک = ترمز زودتر)
            "light": Tuning(5.0, 0.1, 0.1, 0.10),     # کسر   -> LED
        }
        # پنجره: «on/off بر اساس وضعیت فن» (§4.2)؛ شمیت + حداقل زمان ماندگاری برای جلوگیری از لرزش سرو
        self.window_open_above = 0.10
        self.window_close_below = 0.02
        self.window_min_dwell = 60.0       # s
        self.lut_step = 0.02


SENSOR_KEYS = ("temp", "rh", "soil", "light")


class GreenhouseController:
    """
    الگوریتم 1:  (1) مرجع‌ها  (2) خواندن سنسورها  (3) تولید PWM از انحراف  (4) دورهٔ تطبیق  (5) سنسورها  (6) برو به 3.
    tick(t, sensors) هر بار که صدا زده شود فقط زیرسیستم‌هایی را به‌روز می‌کند که «دورهٔ تطبیق»شان تمام شده؛
    بین دو به‌روزرسانی، فرمان‌ها ثابت می‌مانند تا سیستم اثر آن‌ها را نشان دهد.

    زیرسیستم‌ها (شکل 15):
      دما  -> فن (PWM) + پنجره (on/off)        رطوبت هوا -> فن (PWM) + پنجره (on/off)   [فن مشترک: max دو خروجی]
      رطوبت خاک -> پمپ (PWM = «مدت روشن بودن» در هر چرخه)               نور -> LED (PWM)
    """

    def __init__(self, cfg=None, publisher=None):
        self.cfg = cfg or GreenhouseConfig()
        lut = default_lut(self.cfg.lut_step)
        t = self.cfg.tuning
        self.ctl = {
            "temp": FuzzyPIController(t["temp"].e_scale, t["temp"].de_scale, t["temp"].du_scale, True, lut),
            "hum": FuzzyPIController(t["hum"].e_scale, t["hum"].de_scale, t["hum"].du_scale, True, lut),
            "soil": FuzzyPIController(t["soil"].e_scale, t["soil"].de_scale, t["soil"].du_scale, False, lut),
            "light": FuzzyPIController(t["light"].e_scale, t["light"].de_scale, t["light"].du_scale, False, lut),
        }
        self.refs = dict(self.cfg.refs)
        self.publisher = publisher
        self.next_t = {k: 0.0 for k in self.ctl}      # گام 1-3 بلافاصله در t=0 اجرا می‌شود
        self.n_updates = {k: 0 for k in self.ctl}
        self.out = {"temp": 0.0, "hum": 0.0, "soil": 0.0, "light": 0.0}   # duty هر زیرسیستم
        self.window_open = False
        self._win_t = -1e18
        self._pump_cycle_start = 0.0
        self.last_sensors = {}
        self.last_cmd = {}

    # -- واسط IoT --------------------------------------------------------------------------
    def set_reference(self, name, value):
        """تغییر مرجع از داشبورد ابری (Fig. 20/21). مقدار نامعتبر رد می‌شود."""
        if name not in self.refs:
            raise KeyError(f"unknown reference '{name}' (valid: {sorted(self.refs)})")
        if not math.isfinite(value):
            raise ValueError("reference must be finite")
        self.refs[name] = float(value)

    def telemetry(self, t):
        c, s = self.last_cmd, self.last_sensors
        return {"t": t, "temp": s.get("temp"), "temp_d": self.refs["temp"],
                "hum": s.get("rh"), "hum_d": self.refs["hum"],
                "soil_hum": s.get("soil"), "soil_hum_d": self.refs["soil"],
                "light": s.get("light"), "light_d": self.refs["light"],
                "fan": 100.0 * c.get("fan", 0.0), "led": 100.0 * c.get("led", 0.0),
                "pump": 100.0 * c.get("pump_duty", 0.0), "window": int(c.get("window_open", False))}

    # -- الگوریتم 1 ---------------------------------------------------------------------------
    def _due(self, name, t):
        return t >= self.next_t[name] - 1e-9

    def _advance(self, name, t):
        p = self.cfg.tuning[name].period
        while self.next_t[name] <= t + 1e-9:
            self.next_t[name] += p
        self.n_updates[name] += 1

    def tick(self, t, sensors):
        """t: زمان (s). sensors: dict با کلیدهای temp, rh, soil, light. خروجی: dict فرمان عملگرها."""
        for k in SENSOR_KEYS:
            v = sensors.get(k, float("nan"))
            if math.isfinite(v):
                self.last_sensors[k] = v
        updated = False
        for name, key in (("temp", "temp"), ("hum", "rh"), ("soil", "soil"), ("light", "light")):
            if self._due(name, t):
                self._advance(name, t)
                self.out[name] = self.ctl[name].step(self.refs[name], sensors.get(key, float("nan")))
                if name == "soil":
                    self._pump_cycle_start = t           # شروع چرخهٔ PWM پمپ
                updated = True

        fan = max(self.out["temp"], self.out["hum"])     # فن مشترک بین دو زیرسیستم
        cfg = self.cfg
        want = self.window_open
        if fan >= cfg.window_open_above:
            want = True
        elif fan <= cfg.window_close_below:
            want = False
        if want != self.window_open and t - self._win_t >= cfg.window_min_dwell:
            self.window_open, self._win_t = want, t

        # PWM پمپ = مدت روشن بودن: در هر چرخه به‌اندازهٔ duty × دورهٔ چرخه روشن می‌ماند
        pump_period = cfg.tuning["soil"].period
        pump_on = (t - self._pump_cycle_start) < self.out["soil"] * pump_period - 1e-9
        self.last_cmd = {"fan": fan, "led": self.out["light"], "pump_duty": self.out["soil"],
                         "pump_on": bool(pump_on), "window_open": self.window_open,
                         "fan_temp": self.out["temp"], "fan_hum": self.out["hum"]}
        if updated and self.publisher is not None:
            self.publisher(self.telemetry(t))
        return dict(self.last_cmd)


# ==========================================================================================
# 7) مدل ساده برای آزمون حلقه‌بسته (مدل فیزیکی در مقاله نیست؛ فقط برای دیدن رفتار کنترلر)
# ==========================================================================================
class ToyGreenhouse:
    def __init__(self, temp=43.0, rh=75.0, soil=0.10, t_out=28.5, rh_out=45.0, sun_heat=2.8,
                 rh_gain=20.0, sun=0.2, drain=2e-5, pump_gain=1.2e-4, led_gain=0.8):
        self.temp, self.rh, self.soil, self.light = temp, rh, soil, 0.0
        self.t_out, self.rh_out, self.sun_heat, self.rh_gain = t_out, rh_out, sun_heat, rh_gain
        self.sun, self.drain, self.pump_gain, self.led_gain = sun, drain, pump_gain, led_gain
        self.light = clip(sun, 0.0, 1.0)

    def sensors(self):
        return {"temp": self.temp, "rh": self.rh, "soil": self.soil, "light": self.light}

    def step(self, dt, cmd):
        fan = cmd["fan"]
        self.temp += dt * ((self.t_out - self.temp) * (1 / 600.0 + fan / 150.0) + self.sun_heat / 600.0)
        self.rh += dt * ((self.rh_out - self.rh) * (1 / 900.0 + fan / 120.0) + self.rh_gain / 900.0)
        self.rh = clip(self.rh, 0.0, 100.0)
        self.soil = clip(self.soil + dt * (-self.drain + (self.pump_gain if cmd["pump_on"] else 0.0)), 0.0, 1.0)
        self.light = clip(self.sun + self.led_gain * cmd["led"], 0.0, 1.0)


def run_algorithm1(ctrl, plant, duration, dt=1.0):
    """حلقهٔ بستهٔ الگوریتم 1: هر dt ثانیه سنسور -> tick -> عملگر -> plant. خروجی: dict از آرایه‌ها."""
    keys = ("t", "temp", "rh", "soil", "light", "fan", "led", "pump_duty", "pump_on", "window")
    H = {k: [] for k in keys}
    n = int(round(duration / dt))
    for k in range(n):
        t = k * dt
        s = plant.sensors()
        cmd = ctrl.tick(t, s)
        for key, val in (("t", t), ("temp", s["temp"]), ("rh", s["rh"]), ("soil", s["soil"]),
                         ("light", s["light"]), ("fan", cmd["fan"]), ("led", cmd["led"]),
                         ("pump_duty", cmd["pump_duty"]), ("pump_on", float(cmd["pump_on"])),
                         ("window", float(cmd["window_open"]))):
            H[key].append(val)
        plant.step(dt, cmd)
    return {k: np.array(v) for k, v in H.items()}


# ==========================================================================================
# 8) آزمون‌های خودکار
# ==========================================================================================
def selftest(verbose=True):
    results = []

    def check(name, ok, detail=""):
        results.append(bool(ok))
        if verbose:
            print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))

    # --- §4.1 ---------------------------------------------------------------------------
    v = get_fan_speed_example(39.1)
    check("Sec 4.1 example: Temperature=39.1 -> Fan=0.637 (Fig. 14), 3 decimals", round(v, 3) == 0.637,
          f"{v:.5f}, MATLAB_COMPAT={MATLAB_COMPAT}")
    check("Sec 4.1: High foot consistent with pixel measurement of Fig. 12 (38.32 +- 0.08)",
          abs(HIGH_FOOT - 38.32) <= 0.08, f"{HIGH_FOOT}")
    check("Sec 4.1: 5 rules", len(TEMP_RULES) == 5)

    # --- شکل‌های 17/18 ----------------------------------------------------------------------
    xs = np.linspace(-1, 1, 2001)
    cover = np.max([PI_MFS[k](xs) for k in LEVELS], axis=0)
    check("Fig. 17/18: 5 sets cover [-1,1] (max membership >= 0.5 everywhere)", cover.min() >= 0.5, f"min={cover.min():.3f}")
    peaks = {k: xs[int(np.argmax(PI_MFS[k](xs)))] for k in LEVELS}
    check("Fig. 17/18: peak order NL<NS<ZE<PS<PL",
          peaks["NL"] < peaks["NS"] < peaks["ZE"] < peaks["PS"] < peaks["PL"])
    mirror = all(np.allclose(PI_MFS[a](xs), PI_MFS[b](-xs)) for a, b in (("NL", "PL"), ("NS", "PS"), ("ZE", "ZE")))
    check("Fig. 17/18: sets are mirror-symmetric", mirror)

    # --- جدول 3 ----------------------------------------------------------------------------
    formula_ok = all(RULE_TABLE[LEVELS[i]][LEVELS[j]] == LEVELS[min(max(i + j - 4, -2), 2) + 2]
                     for i in range(5) for j in range(5))
    check("Table 3: 25 rules, equals clip(i+j-4, -2, 2) pattern", len(PI_RULES) == 25 and formula_ok)
    check("Table 3: key cells (NL,NL)->NL, (ZE,ZE)->ZE, (PL,PL)->PL, (NL,PL)->ZE, (PS,NS)->ZE",
          RULE_TABLE["NL"]["NL"] == "NL" and RULE_TABLE["ZE"]["ZE"] == "ZE" and RULE_TABLE["PL"]["PL"] == "PL"
          and RULE_TABLE["NL"]["PL"] == "ZE" and RULE_TABLE["PS"]["NS"] == "ZE")

    # --- FIS دو‌ورودی -------------------------------------------------------------------------
    g = np.linspace(-1, 1, 41)
    E, DE = np.meshgrid(g, g, indexing="ij")
    D = fuzzy_du_batch(E.ravel(), DE.ravel()).reshape(E.shape)
    check("FIS: output within [-1,1]", D.min() >= -1 - 1e-12 and D.max() <= 1 + 1e-12, f"[{D.min():.3f},{D.max():.3f}]")
    check("FIS: antisymmetric  Du(-e,-de) = -Du(e,de)", np.max(np.abs(D + D[::-1, ::-1])) < 1e-9)
    check("FIS: Du(0,0) = 0", abs(fuzzy_du(0.0, 0.0)) < 1e-9)
    mono = np.all(np.diff(np.array([fuzzy_du(e, 0.0) for e in np.linspace(-1, 1, 81)])) >= -1e-9)
    check("FIS: Du non-decreasing in e (de=0)", mono)

    # --- LUT -------------------------------------------------------------------------------
    lut = default_lut(0.02)
    node_err = max(abs(lut.table[i, j] - fuzzy_du(lut.grid[i], lut.grid[j]))
                   for i in range(0, lut.n, 10) for j in range(0, lut.n, 10))
    check("LUT: equals direct Mamdani FIS at grid nodes", node_err < 1e-12, f"{node_err:.1e}")
    rng = np.random.default_rng(0)
    pts = rng.uniform(-1, 1, size=(400, 2))
    lut_err = max(abs(lut(e, de) - fuzzy_du(e, de)) for e, de in pts)
    check("LUT: nearest-node approximation error small", lut_err < 0.05, f"max|err|={lut_err:.4f}")
    check("LUT: snapping/clipping (out-of-range input -> edge node)", lut(5.0, -5.0) == lut(1.0, -1.0))

    # --- کنترلر Fuzzy-PI ---------------------------------------------------------------------
    c = FuzzyPIController(8.0, 0.25, 0.12, reverse=True)
    for _ in range(20):
        c.step(30.75, 40.0)
    hot = c.u
    for _ in range(300):
        c.step(30.75, 25.0)
    check("PI (cooling): hot -> fan rises ; cold -> fan returns to 0 ; stays in [0,1]", hot > 0.5 and c.u == 0.0,
          f"hot={hot:.2f}, cold={c.u:.2f}")
    c = FuzzyPIController(0.2, 0.02, 0.25, reverse=False)
    for _ in range(40):
        c.step(0.5, 0.1)
    dry = c.u
    for _ in range(400):
        c.step(0.5, 0.9)
    check("PI (irrigation): dry -> pump rises ; wet -> falls to 0", dry > 0.5 and c.u == 0.0, f"dry={dry:.2f}")
    c = FuzzyPIController(8.0, 0.25, 0.12, reverse=True)
    for _ in range(5000):
        c.step(30.75, 49.0)
    sat = c.u
    n_rec = 0
    while c.u > 0.0 and n_rec < 10000:
        c.step(30.75, 25.0)
        n_rec += 1
    check("PI anti-windup: after 5000 saturated steps, recovery to 0 in <= 100 steps",
          sat == 1.0 and n_rec <= 100, f"saturated u={sat}, steps={n_rec}")
    c = FuzzyPIController(8.0, 0.25, 0.12, reverse=True)
    c.step(30.75, 40.0)
    u0 = c.u
    check("PI: NaN sensor -> previous output held", c.step(30.75, float("nan")) == u0)

    # --- الگوریتم 1 / پنجره / PWM پمپ / IoT ------------------------------------------------------
    got = []
    gc = GreenhouseController(publisher=got.append)
    plant = ToyGreenhouse()
    run_algorithm1(gc, plant, 600.0)
    check("Algorithm 1: updates only at adaptation periods (600 s: temp 60, soil 20, light 120)",
          (gc.n_updates["temp"], gc.n_updates["soil"], gc.n_updates["light"]) == (60, 20, 120),
          str(gc.n_updates))
    check("IoT: telemetry published with all keys", len(got) > 0 and
          {"temp", "temp_d", "hum", "soil_hum", "light", "fan", "led", "pump", "window"} <= set(got[-1]))
    gc.set_reference("temp", 28.0)
    check("IoT: set_reference changes setpoint", gc.refs["temp"] == 28.0)
    try:
        gc.set_reference("temp", float("nan"))
        check("IoT: NaN reference rejected", False)
    except ValueError:
        check("IoT: NaN reference rejected", True)

    gc = GreenhouseController()
    gc.out["soil"] = 0.4
    gc.ctl["soil"].u = 0.4
    gc.next_t["soil"] = 0.0
    on = 0
    for k in range(30):
        cmd = gc.tick(float(k), {"temp": 30.0, "rh": 60.0, "soil": 0.5, "light": 0.6})
        if k == 0:
            duty0 = cmd["pump_duty"]
        on += cmd["pump_on"]
    check("Pump PWM: on-time per 30 s cycle = duty x period", abs(on - duty0 * 30.0) <= 1.0,
          f"duty={duty0:.3f}, on={on}s")

    gc = GreenhouseController()
    gc.cfg.window_min_dwell = 0.0
    gc.out["temp"] = 0.5
    gc.next_t["temp"] = 1e9
    c1 = gc.tick(0.0, {"temp": 30, "rh": 60, "soil": .5, "light": .6})["window_open"]
    gc.out["temp"] = 0.0
    c2 = gc.tick(1.0, {"temp": 30, "rh": 60, "soil": .5, "light": .6})["window_open"]
    check("Window: opens when fan on, closes when fan off (on/off from fan state)", c1 is True and c2 is False)

    # --- حلقهٔ بسته (شبیه شکل‌های 22 و 23) ----------------------------------------------------------
    gc = GreenhouseController()
    H = run_algorithm1(gc, ToyGreenhouse(temp=43.0, rh=75.0, soil=0.10), 7200.0)
    T, RH, S, L = H["temp"], H["rh"], H["soil"], H["light"]
    k_in = int(np.argmax(T <= 31.75))
    check("Closed loop (Fig. 22-like): 43 C -> within 1 C of 30.75 C in < 40 min",
          T[k_in] <= 31.75 and H["t"][k_in] < 2400, f"t={H['t'][k_in] / 60:.1f} min")
    check("Closed loop: last-hour mean |T - 30.75| < 0.5 C", np.mean(np.abs(T[3600:] - 30.75)) < 0.5,
          f"{np.mean(np.abs(T[3600:] - 30.75)):.2f}")
    # فن بین دما و رطوبت مشترک است (max): زیرسیستمی که تقاضای کمتری دارد «بیش‌ازحد» تأمین می‌شود؛ پس RH نباید بالاتر از مرجع بماند
    check("Closed loop: shared fan (max of two loops) -> RH not above ref+3 (here over-dried by the hotter loop)",
          RH[-1] <= 63.0, f"RH={RH[-1]:.1f}")
    cfg_h = GreenhouseConfig()
    cfg_h.refs["temp"] = 36.0                                   # دما نیاز به فن ندارد -> فقط حلقهٔ رطوبت فن را می‌راند
    Hh = run_algorithm1(GreenhouseController(cfg_h), ToyGreenhouse(temp=30.0, rh=75.0, soil=0.4), 7200.0)
    check("Closed loop: humidity loop alone: RH 75 -> 60 +-3 (last hour)",
          np.max(np.abs(Hh["rh"][3600:] - 60.0)) < 3.0, f"max|err|={np.max(np.abs(Hh['rh'][3600:] - 60.0)):.2f}")
    check("Closed loop (Fig. 23-like): dry soil 0.10 -> 0.50 +-0.03 (last 30 min; full pump needs ~67 min)",
          np.max(np.abs(S[5400:] - 0.5)) < 0.03, f"max|err|={np.max(np.abs(S[5400:] - 0.5)):.4f}")
    check("Closed loop: soil overshoot < 0.03", S.max() - 0.5 < 0.03, f"{S.max() - 0.5:+.4f}")
    check("Closed loop: light reaches 0.60 +-0.02", np.max(np.abs(L[3600:] - 0.6)) < 0.02,
          f"max|err|={np.max(np.abs(L[3600:] - 0.6)):.4f}")
    toggles = int(np.sum(np.abs(np.diff(H["window"])) > 0))
    check("Closed loop: window toggles <= 20 in 2 h", toggles <= 20, f"{toggles}")
    check("Closed loop: all duties within [0,1]",
          all(0 <= H[k].min() and H[k].max() <= 1 for k in ("fan", "led", "pump_duty")))

    ok = all(results)
    if verbose:
        print(f"\n{sum(results)}/{len(results)} checks passed" + ("  -> ALL OK" if ok else "  -> FAILURES"))
    return ok


# ==========================================================================================
# 9) شبیه‌سازی نمایشی و نمودار
# ==========================================================================================
def demo(plot=False):
    gc = GreenhouseController()
    H = run_algorithm1(gc, ToyGreenhouse(temp=43.0, rh=75.0, soil=0.10), 7200.0)
    print("\nDemo (2 h): start T=43 C, RH=75 %, soil=0.10 | refs: T=30.75 C, RH=60 %, soil=0.50, light=0.60")
    print(f"{'min':>5} {'T[C]':>7} {'RH[%]':>7} {'soil':>6} {'light':>6} {'fan%':>6} {'pump%':>6} {'led%':>6} {'win':>4}")
    for k in range(0, len(H["t"]), 600):
        print(f"{H['t'][k] / 60:5.0f} {H['temp'][k]:7.2f} {H['rh'][k]:7.1f} {H['soil'][k]:6.3f} {H['light'][k]:6.3f} "
              f"{100 * H['fan'][k]:6.1f} {100 * H['pump_duty'][k]:6.1f} {100 * H['led'][k]:6.1f} {int(H['window'][k]):4d}")
    if plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
        t = H["t"] / 60.0
        for a, (y, ref, yl, u, ul) in zip(ax.ravel(), (
                ("temp", gc.refs["temp"], "Temperature [C]", "fan", "Fan duty"),
                ("rh", gc.refs["hum"], "Relative humidity [%]", "fan", "Fan duty"),
                ("soil", gc.refs["soil"], "Soil moisture [-]", "pump_duty", "Pump duty (PWM)"),
                ("light", gc.refs["light"], "Light [-]", "led", "LED duty"))):
            a.plot(t, H[y], label=yl)
            a.axhline(ref, ls="--", c="k", lw=0.8, label="reference")
            b = a.twinx()
            b.plot(t, H[u], c="tab:red", lw=0.9, alpha=0.7, label=ul)
            b.set_ylim(-0.05, 1.05)
            b.set_ylabel(ul)
            a.set_xlabel("time [min]")
            a.set_ylabel(yl)
            a.legend(loc="upper right", fontsize=8)
        fig.suptitle("Fuzzy-PI greenhouse (four subsystems, Algorithm 1) - toy plant")
        fig.savefig("fuzzy_logic_1_demo.png", dpi=130)
        print("saved fuzzy_logic_1_demo.png")


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    mode = argv[0] if argv else "all"
    ok = True
    if mode in ("all", "selftest"):
        ok = selftest()
    if mode in ("all", "demo", "plot"):
        demo(plot=(mode == "plot"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
