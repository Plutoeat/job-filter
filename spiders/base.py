import asyncio
import random
import json
import re
from pathlib import Path
from typing import Tuple, Optional, Dict


def parse_salary(raw: str) -> Dict[str, str]:
    if not raw or not raw.strip():
        return {
            "salary_min": "",
            "salary_max": "",
            "salary_unit": "",
            "salary_remark": "",
        }
    text = raw.strip()

    if "面议" in text:
        return {
            "salary_min": "",
            "salary_max": "",
            "salary_unit": "",
            "salary_remark": "面议",
        }

    remark = ""
    remark_patterns = [
        r"[·\xb7]\s*(\d+薪)",
        r"[·\xb7]\s*(奖金[^\s]*)",
        r"[·\xb7]\s*(绩效[^\s]*)",
        r"(\d+薪)",
    ]
    for rp in remark_patterns:
        m = re.search(rp, text)
        if m:
            remark = m.group(1)
            break

    unit = ""
    if "万" in text:
        unit = "万"
    elif "k" in text.lower() or "K" in text:
        unit = "K"

    min_val = ""
    max_val = ""
    patterns = [
        r"(\d+\.?\d*)\s*[kK万千]\s*[-~至到]\s*(\d+\.?\d*)\s*[kK万千]?",
        r"(\d+\.?\d*)\s*[-~至到]\s*(\d+\.?\d*)\s*[kK万千]?",
        r"(\d+\.?\d*)\s*[-~至到]\s*(\d+\.?\d*)",
    ]
    for p in patterns:
        m = re.search(p, text)
        if m:
            min_val = m.group(1)
            max_val = m.group(2)
            break

    return {
        "salary_min": min_val,
        "salary_max": max_val,
        "salary_unit": unit,
        "salary_remark": remark,
    }
    text = raw.strip()

    remark = ""
    remark_patterns = [
        r"[·\xb7]\s*(\d+薪)",
        r"(\d+薪)",
        r"(奖金[^\s]*)",
        r"(绩效[^\s]*)",
    ]
    for rp in remark_patterns:
        m = re.search(rp, text)
        if m:
            remark = m.group(1)
            break

    unit = ""
    if "万" in text:
        unit = "万"
    elif "k" in text.lower() or "K" in text:
        unit = "K"
    else:
        unit = ""

    clean = text
    clean = re.sub(r"[·\xb7]", "-", clean)
    clean = re.sub(r"\s+", "", clean)

    min_val = ""
    max_val = ""
    patterns = [
        r"(\d+\.?\d*)\s*[-~]\s*(\d+\.?\d*)\s*[kK万千]",
        r"(\d+\.?\d*)\s*[-~]\s*(\d+\.?\d*)",
    ]
    for p in patterns:
        m = re.search(p, clean)
        if m:
            min_val = m.group(1)
            max_val = m.group(2)
            break

    return {
        "salary_min": min_val,
        "salary_max": max_val,
        "salary_unit": unit,
        "salary_remark": remark,
    }


def parse_tags_from_text(raw_tags: str) -> Tuple[str, str]:
    experience = ""
    education = ""
    if not raw_tags:
        return experience, education

    for tag in raw_tags.replace(",", "，").split("，"):
        tag = tag.strip()
        if not tag:
            continue
        if re.match(r"\d+[-~到至]\d+年", tag):
            experience = tag
        elif tag in ("不限", "经验不限"):
            experience = tag
        elif any(
            k in tag
            for k in ["本科", "硕士", "博士", "大专", "中专", "高中", "学历不限"]
        ):
            education = tag
        elif tag == "不限":
            if not education:
                education = tag

    return experience, education


STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Array;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_JSON;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Object;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Promise;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Symbol;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_Proxy;
delete window.cdc_adoQpoasnfa76pfcZLmcfl_String;
window.navigator.chrome = { runtime: {} };
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3]});
Object.defineProperty(navigator, 'platform', {get: () => 'Win32'});
"""

BOSS_ANTI_DETECT_JS = """
(() => {
    "use strict";
    if (location.pathname.includes("security") || location.pathname.includes("verify")) return;
    const nativeFunctionToString = Function.prototype.toString;
    const nativeSourceMap = new WeakMap();

    const registerNativeSource = (fn, source) => {
        try { nativeSourceMap.set(fn, source); } catch (_) {}
    };

    Object.defineProperty(Function.prototype, "toString", {
        configurable: true,
        writable: true,
        value: function toString() {
            if (nativeSourceMap.has(this)) {
                return nativeSourceMap.get(this);
            }
            return nativeFunctionToString.call(this);
        },
    });

    registerNativeSource(Function.prototype.toString, nativeFunctionToString.toString());

    const stealthify = (obj, prop, handler) => {
        const original = obj[prop];
        if (typeof original !== "function") return;

        const wrapped = function (...args) {
            return handler.call(this, original, args);
        };

        Object.defineProperty(wrapped, "name", {
            value: prop,
            configurable: true,
        });

        try {
            Object.setPrototypeOf(wrapped, Object.getPrototypeOf(original));
        } catch (_) {}

        registerNativeSource(wrapped, nativeFunctionToString.call(original));

        const desc = Object.getOwnPropertyDescriptor(obj, prop);
        Object.defineProperty(obj, prop, {
            ...desc,
            value: wrapped,
        });
    };

    const filterConsoleArgs = (args) =>
        args.map((arg) => {
            if (arg && typeof arg === "object") {
                return {};
            }
            return arg;
        });

    ["log", "debug", "info", "warn", "error", "dir", "table", "trace"].forEach(
        (name) => {
            stealthify(console, name, (original, args) => {
                return original.apply(console, filterConsoleArgs(args));
            });
        },
    );

    registerNativeSource(registerNativeSource, "function registerNativeSource() { [native code] }");

    const navStart = (typeof performance !== 'undefined' && performance.timing)
        ? performance.timing.navigationStart
        : Date.now();

    const origPerformanceNow = performance.now;
    performance.now = function () {
        return Date.now() - navStart;
    };
    registerNativeSource(performance.now, nativeFunctionToString.call(origPerformanceNow));

    const origConsoleTable = console.table;
    console.table = function () {};
    registerNativeSource(console.table, nativeFunctionToString.call(origConsoleTable));

    Object.defineProperty(HTMLIFrameElement.prototype, "contentWindow", {
        get: function () {
            const getter = Object.getOwnPropertyDescriptor(HTMLIFrameElement.prototype, "contentWindow").get;
            const iframeWindow = getter.apply(this);
            if (!iframeWindow) return iframeWindow;

            try {
                const hookedMethodNames = new Map();
                const methods = ['console.table', 'performance.now'];
                methods.forEach(path => {
                    let ref = window;
                    let parts = path.split('.');
                    try {
                        for (let i = 0; i < parts.length - 1; i++) {
                            ref = ref[parts[i]];
                            if (!ref) break;
                        }
                        if (ref) {
                            const fn = ref[parts[parts.length - 1]];
                            if (typeof fn === 'function') {
                                hookedMethodNames.set(path, fn);
                                hookedMethodNames.set(parts[parts.length - 1], fn);
                            }
                        }
                    } catch (e) {}
                });

                return new Proxy(iframeWindow, {
                    get: function (target, property) {
                        if (typeof property === 'string' && hookedMethodNames.has(property)) {
                            return hookedMethodNames.get(property);
                        }
                        const value = Reflect.get(target, property, target);
                        if (typeof value === 'function') {
                            return value.bind(target);
                        }
                        return value;
                    },
                });
            } catch (e) {
                return iframeWindow;
            }
        },
    });
})();
"""


class BaseSpider:
    def __init__(self, config: dict):
        self.config = config
        self.browser = None
        self.context = None
        self.page = None
        self.cookie_dir = Path(__file__).parent.parent / "data" / "cookies"
        self.cookie_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = None

    async def init_browser(self, headless: bool = False):
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        launch_options = {
            "headless": headless,
            "slow_mo": 50,
            "args": [
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
            ],
        }
        browser_path = self.config.get("crawl", {}).get("browser_path", "")
        if browser_path:
            launch_options["executable_path"] = browser_path
        self.browser = await self._playwright.chromium.launch(**launch_options)
        self.context = await self.browser.new_context(
            viewport=None,
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/135.0.0.0 Safari/537.36"
            ),
            locale="zh-CN",
        )
        await self.context.add_init_script(STEALTH_JS)
        await self.context.set_extra_http_headers(
            {
                "sec-ch-ua": '"Google Chrome";v="135", "Not-A.Brand";v="8", "Chromium";v="135"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
                "accept-language": "zh-CN,zh;q=0.9",
            }
        )
        self.page = await self.context.new_page()

    async def save_cookies(self, platform: str):
        if self.context:
            cookies = await self.context.cookies()
            cookie_file = self.cookie_dir / f"{platform}_cookies.json"
            with open(cookie_file, "w", encoding="utf-8") as f:
                json.dump(cookies, f)

    async def load_cookies(self, platform: str, domain: str = "") -> bool:
        cookie_file = self.cookie_dir / f"{platform}_cookies.json"
        if not cookie_file.exists():
            return False
        with open(cookie_file, "r", encoding="utf-8") as f:
            cookies = json.load(f)
        if domain:
            cookies = [c for c in cookies if domain in c.get("domain", "")]
        if self.context and cookies:
            await self.context.add_cookies(cookies)
        return len(cookies) > 0

    async def check_login(self, login_check_selector: str, timeout: int = 10) -> bool:
        if not self.page:
            return False
        try:
            await self.page.wait_for_selector(
                login_check_selector, timeout=timeout * 1000
            )
            return True
        except Exception:
            return False

    async def wait_for_login(
        self, login_check_selector: str, timeout: int = 120
    ) -> bool:
        if not self.page:
            return False
        print("请在浏览器中扫码登录...")
        try:
            await self.page.wait_for_selector(
                login_check_selector, timeout=timeout * 1000
            )
            print("登录成功!")
            return True
        except Exception:
            print(f"登录超时({timeout}s)")
            return False

    async def random_delay(self, min_seconds: float = 3, max_seconds: float = 8):
        crawl_config = self.config.get("crawl", {})
        min_s = min_seconds or crawl_config.get("delay_min", 3)
        max_s = max_seconds or crawl_config.get("delay_max", 8)
        delay = random.uniform(float(min_s), float(max_s))
        await asyncio.sleep(delay)

    async def human_like_scroll(self):
        if not self.page:
            return
        view_height = await self.page.evaluate("() => window.innerHeight")
        total_scroll = random.randint(2, 5)
        for i in range(total_scroll):
            scroll_px = random.randint(int(view_height * 0.3), int(view_height * 0.8))
            offset_x = random.randint(-5, 5)
            await self.page.evaluate(
                f"() => window.scrollBy({{x: {offset_x}, y: {scroll_px}}})"
            )
            await asyncio.sleep(random.uniform(0.8, 2.5))

    async def random_mouse_move(self):
        if not self.page:
            return
        viewport = await self.page.evaluate(
            "() => ({w: window.innerWidth, h: window.innerHeight})"
        )
        for _ in range(random.randint(1, 3)):
            x = random.randint(100, viewport["w"] - 100)
            y = random.randint(100, viewport["h"] - 100)
            steps = random.randint(3, 8)
            for step in range(steps):
                px = int(x * (step + 1) / steps + random.randint(-3, 3))
                py = int(y * (step + 1) / steps + random.randint(-3, 3))
                await self.page.mouse.move(px, py)
                await asyncio.sleep(random.uniform(0.02, 0.08))

    async def random_read_pause(self):
        await asyncio.sleep(random.uniform(2, 6))

    async def close(self):
        try:
            if self.page:
                await self.page.close()
        except Exception:
            pass
        self.page = None
        try:
            if self.context:
                await self.context.close()
        except Exception:
            pass
        self.context = None
        try:
            if self.browser:
                await self.browser.close()
        except Exception:
            pass
        self.browser = None
        try:
            if self._playwright:
                await self._playwright.stop()
        except Exception:
            pass
        self._playwright = None
