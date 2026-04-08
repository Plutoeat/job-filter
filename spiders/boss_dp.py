import time
import re
import random
import json
from pathlib import Path
from typing import List, Dict
from .base import parse_salary, parse_tags_from_text


class BossSpiderDrission:
    BASE_URL = "https://www.zhipin.com"
    SEARCH_URL = "https://www.zhipin.com/web/geek/job"

    CITY_CODES = {
        "北京": "101010100",
        "上海": "101020100",
        "广州": "101280100",
        "深圳": "101190100",
        "杭州": "101210100",
        "成都": "101270100",
        "南京": "101110100",
        "武汉": "101170100",
        "西安": "101110100",
        "重庆": "101040100",
        "苏州": "101190400",
        "天津": "101030100",
        "郑州": "101180100",
        "长沙": "101250100",
    }

    def __init__(self, config: dict):
        self.config = config
        self.platform = "boss"
        self.cookie_dir = Path(__file__).parent.parent / "data" / "cookies"
        self.cookie_dir.mkdir(parents=True, exist_ok=True)
        self.browser_path = config.get("crawl", {}).get("browser_path", "")

    def _get_city_code(self, city: str) -> str:
        return self.CITY_CODES.get(city, "101010100")

    def _kill_edge(self):
        import subprocess

        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", "msedge.exe"], capture_output=True, timeout=10
            )
            time.sleep(2)
        except Exception:
            pass

    def _create_browser(self):
        from DrissionPage import Chromium, ChromiumOptions

        self._kill_edge()

        co = ChromiumOptions()
        if self.browser_path:
            co.set_browser_path(self.browser_path)
        co.set_argument("--start-maximized")
        co.set_argument("--disable-blink-features=AutomationControlled")
        co.set_argument(
            "--user-data-dir="
            + str(
                Path(__file__).resolve().parent.parent
                / "data"
                / "browser_data"
                / "boss_drission"
            )
        )
        co.headless(False)
        browser = Chromium(co)
        return browser

    def _load_cookies(self, tab, platform: str):
        cookie_file = self.cookie_dir / f"{platform}_cookies.json"
        if not cookie_file.exists():
            return False
        with open(cookie_file, "r", encoding="utf-8") as f:
            cookies = json.load(f)
        if cookies:
            tab.set.cookies(cookies)
        return len(cookies) > 0

    def _save_cookies(self, tab, platform: str):
        if tab:
            cookies = tab.cookies()
            if cookies:
                cookie_file = self.cookie_dir / f"{platform}_cookies.json"
                with open(cookie_file, "w", encoding="utf-8") as f:
                    json.dump(cookies, f, ensure_ascii=False, indent=2)

    def _random_delay(self, min_s=3, max_s=8):
        cfg = self.config.get("crawl", {})
        lo = min_s or cfg.get("delay_min", 3)
        hi = max_s or cfg.get("delay_max", 8)
        time.sleep(random.uniform(float(lo), float(hi)))

    def _wait_for_login(self, tab):
        login_check = tab.ele(".nav-figure", timeout=5)
        if login_check:
            return True
        print("未检测到登录状态，请在浏览器中扫码登录...")
        try:
            login_btn = tab.ele("li.nav-sign a", timeout=5)
            if login_btn:
                login_btn.click()
                time.sleep(2)
        except Exception:
            pass
        for _ in range(60):
            time.sleep(5)
            try:
                if tab.ele(".nav-figure", timeout=2):
                    print("登录成功!")
                    return True
            except Exception:
                continue
        print("登录超时")
        return False

    def _check_security(self, tab, url):
        current_url = tab.url
        if "security" in current_url or "verify-slider" in current_url:
            print("触发安全验证，请在浏览器中手动完成...")
            for _ in range(48):
                time.sleep(5)
                new_url = tab.url
                if "security" not in new_url and "verify-slider" not in new_url:
                    print("验证通过，重新导航到搜索页...")
                    time.sleep(5)
                    tab.get(url)
                    time.sleep(8)
                    return True
            print("安全验证超时")
            return False
        return True

    def crawl(self, keyword: str, city: str, pages: int = 5) -> List[Dict]:
        self.browser = self._create_browser()
        tab = self.browser.latest_tab
        tab.get(self.BASE_URL)
        time.sleep(3)

        self._load_cookies(tab, self.platform)
        tab.get(self.BASE_URL)
        time.sleep(3)

        if not self._wait_for_login(tab):
            self.browser.quit()
            return []

        self._save_cookies(tab, self.platform)
        time.sleep(2)

        jobs = []
        city_code = self._get_city_code(city)
        seen_urls = set()

        url = f"{self.SEARCH_URL}?query={keyword}&city={city_code}&page=1"
        print(f"正在爬取: {keyword} - {city}")
        for nav_try in range(3):
            try:
                tab.get(url)
                break
            except Exception as e:
                print(f"导航失败 (尝试 {nav_try + 1}/3): {e}")
                if nav_try < 2:
                    time.sleep(5)
                else:
                    self.browser.quit()
                    return []

        try:
            tab.wait.ele(".job-card-box", timeout=20)
        except Exception:
            pass
        time.sleep(3)

        if not self._check_security(tab, url):
            self.browser.quit()
            return []

        total_target = pages * 30
        prev_count = 0
        no_new_rounds = 0

        while len(jobs) < total_target:
            card_count_js = tab.run_js("""function __countCards() {
                return document.querySelectorAll('.job-card-box').length;
            }
            return __countCards();""")
            current_count = int(card_count_js) if card_count_js else 0

            if current_count <= prev_count:
                no_new_rounds += 1
                if no_new_rounds >= 5:
                    print(f"滚动后没有新数据加载，停止爬取 (共{current_count}个卡片)")
                    break
            else:
                no_new_rounds = 0

            print(f"页面 {current_count} 个卡片，已采集 {len(jobs)} 条岗位")

            page_jobs = self._parse_job_list(tab, seen_urls)
            new_jobs = len(page_jobs)
            jobs.extend(page_jobs)
            print(f"本轮新增 {new_jobs} 条岗位")

            if new_jobs == 0 and current_count > 0:
                print("所有卡片已处理，停止爬取")
                break

            if len(jobs) >= total_target:
                break

            prev_count = current_count
            print("滚动加载更多...")
            tab.run_js("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(random.uniform(3, 5))

            if not self._check_security(tab, url):
                break

            self._random_delay(1, 3)

        print(f"共获取 {len(jobs)} 条岗位")
        self.browser.quit()
        return jobs

    def _parse_job_list(self, tab, seen_urls: set) -> List[Dict]:
        jobs = []
        cards_data = tab.run_js("""function __parseCards() {
            var cards = document.querySelectorAll('.job-card-box');
            var result = [];
            for (var i = 0; i < cards.length; i++) {
                var card = cards[i];
                var a = card.querySelector('a.job-name');
                if (!a) continue;
                var title = a.textContent.trim();
                var href = a.href || a.getAttribute('href');
                var companyEl = card.querySelector('span.boss-name');
                var areaEl = card.querySelector('span.company-location');
                var tagEls = card.querySelectorAll('ul.tag-list li');
                var tags = [];
                for (var j = 0; j < tagEls.length; j++) {
                    tags.push(tagEls[j].textContent.trim());
                }
                result.push({
                    title: title,
                    href: href,
                    company: companyEl ? companyEl.textContent.trim() : '',
                    area: areaEl ? areaEl.textContent.trim() : '',
                    tags: tags,
                });
            }
            return JSON.stringify(result);
        }
        return __parseCards();""")

        if not cards_data:
            return jobs

        cards = json.loads(cards_data)
        for card in cards:
            try:
                href = card.get("href", "")
                if not href:
                    continue
                job_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                if job_url in seen_urls:
                    continue
                seen_urls.add(job_url)

                job_id = ""
                match = re.search(r"/job_detail/(\w+)\.html", href)
                if match:
                    job_id = match.group(1)

                title = card.get("title", "")
                company = card.get("company", "")
                area = card.get("area", "")
                tags = card.get("tags", [])

                detail = self._scrape_detail(job_url)

                detail["platform"] = "boss"
                detail["job_id"] = job_id
                detail["title"] = title
                detail["company"] = company
                detail["area"] = detail.get("area", "") or area
                detail["tags"] = ", ".join(tags) if tags else detail.get("tags", "")
                detail["url"] = job_url

                sal = parse_salary(detail["salary"])
                detail["salary_min"] = sal["salary_min"]
                detail["salary_max"] = sal["salary_max"]
                detail["salary_unit"] = sal["salary_unit"]
                detail["salary_remark"] = sal["salary_remark"]

                if not detail.get("experience") or not detail.get("education"):
                    exp_from_tags, edu_from_tags = parse_tags_from_text(detail["tags"])
                    if not detail.get("experience"):
                        detail["experience"] = exp_from_tags
                    if not detail.get("education"):
                        detail["education"] = edu_from_tags

                if detail["title"] and detail["company"]:
                    jobs.append(detail)

            except Exception as e:
                print(f"解析岗位卡片失败: {e}")
                continue

        return jobs

    def _scrape_detail(self, job_url: str) -> dict:
        detail = {
            "salary": "",
            "experience": "",
            "education": "",
            "hr_name": "",
            "hr_title": "",
            "hr_active": "",
            "description": "",
            "company_introduce": "",
            "company_industry": "",
            "company_scale": "",
            "company_stage": "",
            "business_info": "",
            "address": "",
            "skills": "",
            "welfare": "",
        }
        new_tab = None
        try:
            new_tab = self.browser.new_tab(job_url)
            time.sleep(random.uniform(3, 5))

            try:
                new_tab.wait.ele(".info-primary", timeout=10)
            except Exception:
                time.sleep(3)

            info = new_tab.run_js("""function __parseDetail() {
                function cleanEl(el) {
                    if (!el) return '';
                    var c = el.cloneNode(true);
                    var styles = c.querySelectorAll('style, script, svg, img');
                    for (var i = 0; i < styles.length; i++) { styles[i].remove(); }
                    var t = c.textContent.replace(/\\s+/g, ' ').trim();
                    return t;
                };
                function cleanSkillLi(li) {
                    var spans = li.querySelectorAll('span');
                    for (var i = 0; i < spans.length; i++) { spans[i].remove(); }
                    return li.textContent.trim();
                };
                var result = {};

                var nameDiv = document.querySelector('.info-primary .name');
                if (nameDiv) {
                    var h1 = nameDiv.querySelector('h1');
                    result.title = h1 ? h1.textContent.trim() : '';
                    var salSpan = nameDiv.querySelector('.salary');
                    result.salary = salSpan ? salSpan.textContent.trim() : '';
                }

                var descSpans = document.querySelectorAll('.info-primary .text-desc');
                for (var i = 0; i < descSpans.length; i++) {
                    var cls = descSpans[i].className || '';
                    if (cls.indexOf('experiece') > -1) result.experience = descSpans[i].textContent.trim();
                    if (cls.indexOf('degree') > -1) result.education = descSpans[i].textContent.trim();
                    if (cls.indexOf('city') > -1) result.city = descSpans[i].textContent.trim();
                }

                var skillEls = document.querySelectorAll('.job-keyword-list li');
                result.skills = [];
                for (var i = 0; i < skillEls.length; i++) {
                    result.skills.push(cleanSkillLi(skillEls[i]));
                }

                var descEl = document.querySelector('.job-sec-text');
                if (descEl) result.description = cleanEl(descEl);

                var welfareSeen = {};
                var welfareEls = document.querySelectorAll('.tag-container-new .job-tags span');
                result.welfare = [];
                for (var i = 0; i < welfareEls.length; i++) {
                    var w = welfareEls[i].textContent.trim();
                    if (w && !welfareSeen[w]) {
                        welfareSeen[w] = true;
                        result.welfare.push(w);
                    }
                }

                var bossH2 = document.querySelector('.job-boss-info h2');
                if (bossH2) {
                    var activeSpan = bossH2.querySelector('.boss-active-time');
                    if (activeSpan) activeSpan.remove();
                    result.hrName = bossH2.textContent.trim().replace(/\\s+/g, ' ');
                }
                var activeEl = document.querySelector('.boss-active-time');
                result.hrActive = activeEl ? activeEl.textContent.trim() : '';
                var bossAttrEl = document.querySelector('.boss-info-attr');
                result.bossAttr = bossAttrEl ? bossAttrEl.textContent.trim() : '';

                var stageEl = document.querySelector('.sider-company .icon-stage');
                if (stageEl) result.companyStage = stageEl.parentElement.textContent.trim();
                var scaleEl = document.querySelector('.sider-company .icon-scale');
                if (scaleEl) result.companyScale = scaleEl.parentElement.textContent.trim();
                var industryEl = document.querySelector('.sider-company .icon-industry');
                if (industryEl) result.companyIndustry = industryEl.parentElement.textContent.trim();

                var addrEl = document.querySelector('.location-address');
                result.address = addrEl ? addrEl.textContent.trim() : '';

                var bizItems = document.querySelectorAll('.business-info-box .level-list li');
                result.bizInfo = {};
                for (var i = 0; i < bizItems.length; i++) {
                    var li = bizItems[i];
                    var spans = li.querySelectorAll('span');
                    if (spans.length >= 2) {
                        result.bizInfo[spans[0].textContent.trim()] = spans[1].textContent.trim();
                    }
                }

                return result;
            }
            return __parseDetail();""")

            if info.get("title"):
                detail["title"] = info["title"]
            if info.get("salary"):
                detail["salary"] = info["salary"]
            if info.get("experience"):
                detail["experience"] = info["experience"]
            if info.get("education"):
                detail["education"] = info["education"]
            if info.get("skills"):
                detail["skills"] = ", ".join(info["skills"])
            if info.get("welfare"):
                detail["welfare"] = ", ".join(info["welfare"])

            hr_name = info.get("hrName", "")
            if hr_name:
                detail["hr_name"] = hr_name
            boss_attr = info.get("bossAttr", "")
            if boss_attr:
                detail["hr_title"] = (
                    boss_attr.replace(hr_name, "").strip().lstrip("·").strip()
                )

            detail["hr_active"] = info.get("hrActive", "")

            desc = info.get("description", "")
            desc = desc.replace("kanzhun", "")
            desc = re.sub(
                r"[^\u4e00-\u9fff\u3000-\u303f\uff00-\uffefa-zA-Z0-9\s\.\,\;\:\!\?\-\+\*\(\)\[\]\{\}\/\@\#\$\%\^\/\d]",
                "",
                desc,
            )
            desc = re.sub(r"\s+", " ", desc).strip()
            detail["description"] = desc

            detail["company_stage"] = info.get("companyStage", "")
            detail["company_scale"] = info.get("companyScale", "")
            detail["company_industry"] = info.get("companyIndustry", "")
            detail["address"] = info.get("address", "")

            biz = info.get("bizInfo", {})
            if biz:
                detail["business_info"] = " | ".join(
                    f"{k}: {v}" for k, v in biz.items()
                )

            time.sleep(random.uniform(1, 3))
            new_tab.close()

        except Exception as e:
            print(f"详情页抓取失败 {job_url}: {e}")
            if new_tab:
                try:
                    new_tab.close()
                except Exception:
                    pass

        return detail
