import json
import random
import secrets
import winreg
from dataclasses import dataclass, asdict
from functools import lru_cache
from typing import Dict, Any, List, Tuple


_RNG = random.SystemRandom()

# Realistic Windows desktop screen profiles (width, height, realistic DPR choices)
SCREEN_PROFILES: List[Tuple[int, int, List[float]]] = [
    (1920, 1080, [1.0, 1.25]),
    (1536, 864, [1.25, 1.0]),
    (1440, 900, [1.0]),
    (1366, 768, [1.0]),
    (1600, 900, [1.0, 1.25]),
    (2560, 1440, [1.0, 1.25, 1.5]),
    (1680, 1050, [1.0]),
    (1280, 720, [1.0]),
]

# Realistic Windows Direct3D11 WebGL GPUs (vendor, renderer)
WEBGL_GPUS: List[Tuple[str, str]] = [
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce RTX 4060 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1660 SUPER Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce RTX 3070 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (AMD)", "ANGLE (AMD, AMD Radeon RX 6600 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (AMD)", "ANGLE (AMD, AMD Radeon(TM) Graphics (0x000015BF) Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (AMD)", "ANGLE (AMD, AMD Radeon RX 580 Series Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (Intel)", "ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (Intel)", "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)"),
]

LANGUAGE_SETS: List[List[str]] = [
    ["en-US", "en"],
    ["en-IN", "en-US", "en"],
    ["en-GB", "en-US", "en"],
    ["en-US", "en-IN", "en"],
]


@lru_cache(maxsize=1)
def _detect_installed_chrome_major() -> int:
    """Reads installed Chrome major version on Windows so UA matches V8 engine features."""
    reg_paths = [
        (winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\BLBeacon"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Google\Chrome\BLBeacon"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Google\Chrome\BLBeacon"),
    ]
    for root, subkey in reg_paths:
        try:
            with winreg.OpenKey(root, subkey) as k:
                ver, _ = winreg.QueryValueEx(k, "version")
                major = int(str(ver).split(".")[0])
                if major >= 120:
                    return major
        except Exception:
            pass
    return 158


@dataclass
class BrowserFingerprint:
    session_id: str
    user_agent: str
    chrome_major: int
    chrome_full_version: str
    windows_platform_version: str
    viewport_width: int
    viewport_height: int
    outer_width: int
    outer_height: int
    screen_width: int
    screen_height: int
    avail_width: int
    avail_height: int
    color_depth: int
    device_pixel_ratio: float
    hardware_concurrency: int
    device_memory: int
    max_touch_points: int
    webgl_vendor: str
    webgl_renderer: str
    languages: List[str]
    canvas_seed: int
    audio_seed: int
    font_jitter: float
    media_devices: List[Dict[str, str]]
    downlink: float
    rtt: int
    battery_level: float
    battery_charging: bool

    def summary(self) -> str:
        gpu_short = self.webgl_renderer.split(",")[1].split("Direct3D")[0].strip() if "," in self.webgl_renderer else self.webgl_renderer
        return (
            f"id={self.session_id} | Chrome/{self.chrome_full_version} | "
            f"Screen={self.screen_width}x{self.screen_height} (VP={self.viewport_width}x{self.viewport_height}, DPR={self.device_pixel_ratio}) | "
            f"CPU={self.hardware_concurrency}c RAM={self.device_memory}GB | GPU={gpu_short} | "
            f"Seeds=({self.canvas_seed},{self.audio_seed})"
        )


def generate_fingerprint() -> BrowserFingerprint:
    """Generates a completely fresh, internally consistent browser fingerprint for one launch."""
    screen_w, screen_h, dprs = _RNG.choice(SCREEN_PROFILES)
    dpr = _RNG.choice(dprs)
    taskbar_h = _RNG.choice([40, 48])
    avail_w = screen_w
    avail_h = screen_h - taskbar_h

    # Viewport smaller or near-full inside available screen bounds, with randomized jitter
    margin_w = _RNG.randint(20, max(24, min(220, avail_w - 1050)))
    margin_h = _RNG.randint(90, max(95, min(180, avail_h - 620)))
    vp_w = max(1024, avail_w - margin_w)
    vp_h = max(600, avail_h - margin_h)
    chrome_bar_h = _RNG.randint(84, 128)
    outer_w = min(avail_w, vp_w + _RNG.choice([0, 16]))
    outer_h = min(avail_h, vp_h + chrome_bar_h)

    major = _detect_installed_chrome_major()
    build = _RNG.randint(7100, 7499)
    patch = _RNG.randint(10, 180)
    full_ver = f"{major}.0.{build}.{patch}"
    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36"
    )

    gpu_vendor, gpu_renderer = _RNG.choice(WEBGL_GPUS)
    langs = _RNG.choice(LANGUAGE_SETS)

    # Randomized virtual media devices (1-2 mics, 0-1 cams, 1-2 speakers)
    devices: List[Dict[str, str]] = []
    for _ in range(_RNG.randint(1, 2)):
        devices.append({"kind": "audioinput", "deviceId": secrets.token_hex(32), "groupId": secrets.token_hex(32), "label": ""})
    if _RNG.random() < 0.7:
        devices.append({"kind": "videoinput", "deviceId": secrets.token_hex(32), "groupId": secrets.token_hex(32), "label": ""})
    for _ in range(_RNG.randint(1, 2)):
        devices.append({"kind": "audiooutput", "deviceId": secrets.token_hex(32), "groupId": secrets.token_hex(32), "label": ""})

    return BrowserFingerprint(
        session_id=secrets.token_hex(4),
        user_agent=ua,
        chrome_major=major,
        chrome_full_version=full_ver,
        windows_platform_version=_RNG.choice(["10.0.0", "14.0.0", "15.0.0"]),
        viewport_width=vp_w,
        viewport_height=vp_h,
        outer_width=outer_w,
        outer_height=outer_h,
        screen_width=screen_w,
        screen_height=screen_h,
        avail_width=avail_w,
        avail_height=avail_h,
        color_depth=_RNG.choice([24, 24, 24, 30]),
        device_pixel_ratio=dpr,
        hardware_concurrency=_RNG.choice([4, 6, 8, 12, 16]),
        device_memory=_RNG.choice([4, 8, 16]),
        max_touch_points=_RNG.choice([0, 0, 0, 0, 1, 5]),
        webgl_vendor=gpu_vendor,
        webgl_renderer=gpu_renderer,
        languages=langs,
        canvas_seed=_RNG.randint(100000, 99999999),
        audio_seed=_RNG.randint(100000, 99999999),
        font_jitter=round(_RNG.uniform(0.00008, 0.00085), 6),
        media_devices=devices,
        downlink=round(_RNG.uniform(2.5, 24.0), 1),
        rtt=_RNG.choice([50, 75, 100, 125, 150]),
        battery_level=round(_RNG.uniform(0.38, 0.99), 2),
        battery_charging=_RNG.choice([True, False]),
    )


def build_fingerprint_init_script(fp: BrowserFingerprint) -> str:
    """Builds the Playwright init_script applying the unique session fingerprint cleanly."""
    cfg_json = json.dumps(asdict(fp))
    return f"""
(() => {{
    const FP = {cfg_json};

    // Preserve [native code] appearance on overridden functions
    const nativeFns = new WeakMap();
    const origToString = Function.prototype.toString;
    Function.prototype.toString = function() {{
        if (nativeFns.has(this)) return nativeFns.get(this);
        return origToString.call(this);
    }};
    nativeFns.set(Function.prototype.toString, 'function toString() {{ [native code] }}');

    function maskAsNative(fn, name) {{
        nativeFns.set(fn, `function ${{name}}() {{ [native code] }}`);
        return fn;
    }}

    function defineGetter(obj, prop, value) {{
        try {{
            const getter = maskAsNative(function() {{ return value; }}, `get ${{prop}}`);
            Object.defineProperty(obj, prop, {{ get: getter, enumerable: true, configurable: true }});
        }} catch (e) {{}}
    }}

    // 1. Hide webdriver & normalize chrome runtime
    defineGetter(Navigator.prototype, 'webdriver', undefined);
    if (!window.chrome) window.chrome = {{}};
    if (!window.chrome.app) window.chrome.app = {{ isInstalled: false }};
    if (!window.chrome.runtime) window.chrome.runtime = {{}};

    // 2. Navigator hardware, languages & User-Agent / Client Hints
    defineGetter(Navigator.prototype, 'hardwareConcurrency', FP.hardware_concurrency);
    defineGetter(Navigator.prototype, 'deviceMemory', FP.device_memory);
    defineGetter(Navigator.prototype, 'maxTouchPoints', FP.max_touch_points);
    defineGetter(Navigator.prototype, 'language', FP.languages[0]);
    defineGetter(Navigator.prototype, 'languages', Object.freeze([...FP.languages]));

    if (navigator.userAgentData) {{
        const brands = [
            {{ brand: 'Chromium', version: String(FP.chrome_major) }},
            {{ brand: 'Not.A/Brand', version: '24' }},
            {{ brand: 'Google Chrome', version: String(FP.chrome_major) }},
        ];
        const fullBrands = [
            {{ brand: 'Chromium', version: FP.chrome_full_version }},
            {{ brand: 'Not.A/Brand', version: '24.0.0.0' }},
            {{ brand: 'Google Chrome', version: FP.chrome_full_version }},
        ];
        const uadProto = window.NavigatorUAData ? window.NavigatorUAData.prototype : Object.getPrototypeOf(navigator.userAgentData);
        defineGetter(uadProto, 'brands', Object.freeze(brands));
        defineGetter(uadProto, 'mobile', false);
        defineGetter(uadProto, 'platform', 'Windows');
        const origHighEntropy = uadProto.getHighEntropyValues;
        const patchedHighEntropy = maskAsNative(async function(hints) {{
            const base = origHighEntropy ? await origHighEntropy.call(this, hints).catch(() => ({{}})) : {{}};
            return Object.assign({{}}, base, {{
                brands,
                mobile: false,
                platform: 'Windows',
                platformVersion: FP.windows_platform_version,
                architecture: 'x86',
                bitness: '64',
                model: '',
                uaFullVersion: FP.chrome_full_version,
                fullVersionList: fullBrands,
            }});
        }}, 'getHighEntropyValues');
        try {{
            Object.defineProperty(uadProto, 'getHighEntropyValues', {{ value: patchedHighEntropy, writable: true, configurable: true }});
        }} catch (e) {{}}
    }}

    // 3. Screen, Window outer dimensions & DPR
    defineGetter(Screen.prototype, 'width', FP.screen_width);
    defineGetter(Screen.prototype, 'height', FP.screen_height);
    defineGetter(Screen.prototype, 'availWidth', FP.avail_width);
    defineGetter(Screen.prototype, 'availHeight', FP.avail_height);
    defineGetter(Screen.prototype, 'colorDepth', FP.color_depth);
    defineGetter(Screen.prototype, 'pixelDepth', FP.color_depth);
    defineGetter(window, 'devicePixelRatio', FP.device_pixel_ratio);
    defineGetter(window, 'outerWidth', FP.outer_width);
    defineGetter(window, 'outerHeight', FP.outer_height);

    // 4. WebGL & WebGL2 Vendor / Renderer spoofing
    function patchWebGL(proto) {{
        if (!proto || !proto.getParameter) return;
        const origGetParam = proto.getParameter;
        proto.getParameter = maskAsNative(function(param) {{
            if (param === 0x9245 || param === 0x1F00) return FP.webgl_vendor;   // UNMASKED_VENDOR_WEBGL / VENDOR
            if (param === 0x9246 || param === 0x1F01) return FP.webgl_renderer; // UNMASKED_RENDERER_WEBGL / RENDERER
            return origGetParam.call(this, param);
        }}, 'getParameter');
    }}
    if (window.WebGLRenderingContext) patchWebGL(WebGLRenderingContext.prototype);
    if (window.WebGL2RenderingContext) patchWebGL(WebGL2RenderingContext.prototype);

    // Deterministic fast PRNG for consistent noise within this launch
    function makePrng(seed) {{
        let s = seed >>> 0;
        return function() {{
            s = (Math.imul(1664525, s) + 1013904223) >>> 0;
            return s / 4294967296;
        }};
    }}

    // 5. Canvas 2D Fingerprint noise (clones to temp canvas on export so visible video/UI isn't mutated)
    function applyCanvasNoise(data, seed) {{
        const rng = makePrng(seed);
        const rDelta = rng() > 0.5 ? 1 : -1;
        const gDelta = rng() > 0.5 ? 1 : -1;
        const bDelta = rng() > 0.5 ? 1 : -1;
        const step = Math.max(4, Math.floor(data.length / 64));
        for (let i = 0; i < data.length; i += step * 4) {{
            if (data[i + 3] > 0) {{
                data[i] = Math.min(255, Math.max(0, data[i] + rDelta));
                data[i + 1] = Math.min(255, Math.max(0, data[i + 1] + gDelta));
                data[i + 2] = Math.min(255, Math.max(0, data[i + 2] + bDelta));
            }}
        }}
    }}

    const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = maskAsNative(function(...args) {{
        try {{
            const ctx = this.getContext('2d');
            if (ctx && this.width > 0 && this.height > 0 && this.width * this.height <= 4000000) {{
                const clone = document.createElement('canvas');
                clone.width = this.width;
                clone.height = this.height;
                const c2 = clone.getContext('2d');
                c2.drawImage(this, 0, 0);
                const img = c2.getImageData(0, 0, clone.width, clone.height);
                applyCanvasNoise(img.data, FP.canvas_seed ^ (this.width * 31 + this.height));
                c2.putImageData(img, 0, 0);
                return origToDataURL.apply(clone, args);
            }}
        }} catch (e) {{}}
        return origToDataURL.apply(this, args);
    }}, 'toDataURL');

    const origToBlob = HTMLCanvasElement.prototype.toBlob;
    if (origToBlob) {{
        HTMLCanvasElement.prototype.toBlob = maskAsNative(function(cb, ...args) {{
            try {{
                const ctx = this.getContext('2d');
                if (ctx && this.width > 0 && this.height > 0 && this.width * this.height <= 4000000) {{
                    const clone = document.createElement('canvas');
                    clone.width = this.width;
                    clone.height = this.height;
                    const c2 = clone.getContext('2d');
                    c2.drawImage(this, 0, 0);
                    const img = c2.getImageData(0, 0, clone.width, clone.height);
                    applyCanvasNoise(img.data, FP.canvas_seed ^ (this.width * 31 + this.height));
                    c2.putImageData(img, 0, 0);
                    return origToBlob.call(clone, cb, ...args);
                }}
            }} catch (e) {{}}
            return origToBlob.call(this, cb, ...args);
        }}, 'toBlob');
    }}

    const origGetImageData = CanvasRenderingContext2D.prototype.getImageData;
    CanvasRenderingContext2D.prototype.getImageData = maskAsNative(function(sx, sy, sw, sh, ...rest) {{
        const img = origGetImageData.call(this, sx, sy, sw, sh, ...rest);
        try {{
            if (img && img.data && sw * sh <= 4000000) {{
                applyCanvasNoise(img.data, FP.canvas_seed ^ (sw * 31 + sh));
            }}
        }} catch (e) {{}}
        return img;
    }}, 'getImageData');

    // 6. Font metrics subtle jitter on measureText
    const origMeasureText = CanvasRenderingContext2D.prototype.measureText;
    CanvasRenderingContext2D.prototype.measureText = maskAsNative(function(text) {{
        const metrics = origMeasureText.call(this, text);
        try {{
            const origW = metrics.width;
            const jittered = origW * (1 + FP.font_jitter);
            Object.defineProperty(metrics, 'width', {{ get: () => jittered, configurable: true }});
        }} catch (e) {{}}
        return metrics;
    }}, 'measureText');

    // 7. AudioContext fingerprint noise (idempotent per AudioBuffer)
    if (window.AudioBuffer && AudioBuffer.prototype.getChannelData) {{
        const patchedBuffers = new WeakSet();
        const origGetChannelData = AudioBuffer.prototype.getChannelData;
        AudioBuffer.prototype.getChannelData = maskAsNative(function(channel) {{
            const arr = origGetChannelData.call(this, channel);
            if (!patchedBuffers.has(this)) {{
                patchedBuffers.add(this);
                let s = (FP.audio_seed ^ (channel + 1)) >>> 0;
                for (let i = 0; i < arr.length; i += 4) {{
                    s = (Math.imul(1664525, s) + 1013904223) >>> 0;
                    arr[i] += ((s / 4294967296) - 0.5) * 2e-6;
                }}
            }}
            return arr;
        }}, 'getChannelData');
    }}

    // 8. MediaDevices enumerateDevices randomization
    if (navigator.mediaDevices && navigator.mediaDevices.enumerateDevices) {{
        navigator.mediaDevices.enumerateDevices = maskAsNative(async function() {{
            return FP.media_devices.map(d => Object.assign({{}}, d, {{ toJSON: () => d }}));
        }}, 'enumerateDevices');
    }}

    // 9. NetworkInformation & Battery randomization
    if (navigator.connection) {{
        defineGetter(navigator.connection, 'downlink', FP.downlink);
        defineGetter(navigator.connection, 'rtt', FP.rtt);
        defineGetter(navigator.connection, 'effectiveType', '4g');
    }}
    if (navigator.getBattery) {{
        navigator.getBattery = maskAsNative(async function() {{
            return {{
                charging: FP.battery_charging,
                chargingTime: FP.battery_charging ? 1800 : Infinity,
                dischargingTime: FP.battery_charging ? Infinity : 14400,
                level: FP.battery_level,
                addEventListener: () => {{}},
                removeEventListener: () => {{}},
            }};
        }}, 'getBattery');
    }}
}})();
"""
