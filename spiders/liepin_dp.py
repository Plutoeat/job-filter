import time
import re
import random
import json
from pathlib import Path
from typing import List, Dict
from .base import parse_salary, parse_tags_from_text


class LiepinSpiderDP:
    BASE_URL = "https://www.liepin.com"
    SEARCH_URL = "https://www.liepin.com/zhaopin"

    CITY_CODES = {
        "北京": "010",
        "上海": "020",
        "广州": "050020",
        "深圳": "050090",
        "杭州": "070020",
        "成都": "280020",
        "南京": "060020",
        "武汉": "170020",
        "西安": "270020",
        "重庆": "040",
        "苏州": "060080",
        "天津": "030",
    }

    def __init__(self, config: dict):
        self.config = config
        self.platform = "liepin"
        self.cookie_dir = Path(__file__).parent.parent / "data" / "cookies"
        self.cookie_dir.mkdir(parents=True, exist_ok=True)
        self.browser_path = config.get("crawl", {}).get("browser_path", "")

    def _get_city_code(self, city: str) -> str:
        return self.CITY_CODES.get(city, "")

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
                / "liepin_dp"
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
        login_check = tab.ele("#header-quick-menu-user-info", timeout=5)
        if login_check:
            return True
        print("未检测到登录状态，请在浏览器中扫码登录...")
        try:
            login_btn = tab.ele("#header-quick-menu-login", timeout=5)
            if login_btn:
                login_btn.click()
                time.sleep(2)
        except Exception:
            pass
        for _ in range(60):
            time.sleep(5)
            try:
                if tab.ele("#header-quick-menu-user-info", timeout=2):
                    print("登录成功!")
                    return True
            except Exception:
                continue
        print("登录超时")
        return False

    def crawl(self, keyword: str, city: str, pages: int = 5) -> List[Dict]:
        self.browser = self._create_browser()
        tab = self.browser.latest_tab
        tab.get(self.BASE_URL)
        time.sleep(5)

        if not self._wait_for_login(tab):
            self.browser.quit()
            return []

        time.sleep(2)

        print("在首页模拟浏览行为...")
        self._simulate_browse(tab)
        time.sleep(2)

        all_jobs = []
        city_code = self._get_city_code(city)
        seen_ids = set()

        for page_idx in range(pages):
            url = f"{self.SEARCH_URL}?key={keyword}"
            if city_code:
                url += f"&city={city_code}&dq={city_code}"
            url += f"&currentPage={page_idx}"
            print(f"正在爬取第 {page_idx + 1} 页: {url}")

            tab.get(url)
            try:
                tab.wait.ele(".job-card-pc-container", timeout=15)
            except Exception:
                pass
            time.sleep(random.uniform(3, 5))

            if self._check_blocked(tab, f"搜索页-{page_idx + 1}"):
                print("触发反爬拦截，停止爬取")
                break

            page_jobs = self._parse_job_list(tab, seen_ids)
            print(f"第 {page_idx + 1} 页获取 {len(page_jobs)} 条岗位")

            if len(page_jobs) == 0:
                empty_pages = 0
                for _ in range(3):
                    page_idx += 1
                    if page_idx >= pages:
                        break
                    next_url = f"{self.SEARCH_URL}?key={keyword}"
                    if city_code:
                        next_url += f"&city={city_code}&dq={city_code}"
                    next_url += f"&currentPage={page_idx}"
                    tab.get(next_url)
                    time.sleep(random.uniform(3, 5))
                    if self._check_blocked(tab, f"空页检查-{page_idx + 1}"):
                        break
                    check_jobs = self._parse_job_list(tab, seen_ids)
                    if check_jobs:
                        page_jobs = check_jobs
                        print(f"  第 {page_idx + 1} 页有 {len(page_jobs)} 条岗位")
                        break
                    empty_pages += 1
                    print(f"  第 {page_idx + 1} 页为空")
                    time.sleep(random.uniform(5, 10))

                if not page_jobs:
                    print("连续空页，停止爬取")
                    break

            if page_jobs:
                print(f"开始抓取第 {page_idx + 1} 页的 {len(page_jobs)} 条详情...")
                self._fetch_details(tab, page_jobs, url)
                all_jobs.extend(page_jobs)
                print(f"第 {page_idx + 1} 页完成，累计 {len(all_jobs)} 条")

            if page_idx < pages - 1:
                self._random_delay(8, 15)

        print(f"共获取 {len(all_jobs)} 条岗位（含详情）")
        self.browser.quit()
        return all_jobs

    def _simulate_browse(self, tab):
        try:
            tab.run_js("window.scrollTo(0, 300)")
            time.sleep(random.uniform(1, 2))
            tab.run_js("window.scrollTo(0, 600)")
            time.sleep(random.uniform(1, 2))
            tab.run_js("window.scrollTo(0, 300)")
            time.sleep(random.uniform(0.5, 1))
        except Exception:
            pass

    def _parse_job_list(self, tab, seen_ids: set) -> List[Dict]:
        cards_data = tab.run_js("""function __parseCards() {
            var cards = document.querySelectorAll('.job-card-pc-container');
            var result = [];
            for (var i = 0; i < cards.length; i++) {
                var card = cards[i];
                var jobLink = card.querySelector('a[data-nick="job-detail-job-info"]');
                if (!jobLink) continue;
                var titleEl = jobLink.querySelector('.ellipsis-1[title]');
                var title = titleEl ? titleEl.textContent.trim() : '';
                var href = jobLink.href || jobLink.getAttribute('href');
                var companyDiv = card.querySelector('[data-nick="job-detail-company-info"]');
                var company = '';
                var industry = '';
                var compScale = '';
                if (companyDiv) {
                    var compSpan = companyDiv.querySelector('.ellipsis-1');
                    company = compSpan ? compSpan.textContent.trim() : '';
                    var metaDivs = companyDiv.querySelectorAll('div');
                    for (var j = 0; j < metaDivs.length; j++) {
                        var spans = metaDivs[j].querySelectorAll('span');
                        if (spans.length >= 2) {
                            var label = spans[0].textContent.trim();
                            var val = spans[1].textContent.trim();
                            if (label.indexOf('行业') > -1) industry = val;
                            if (label.indexOf('规模') > -1 || label.indexOf('人数') > -1) compScale = val;
                        }
                    }
                }
                var infoSpans = jobLink.querySelectorAll(':scope > div:nth-child(2) span');
                var experience = infoSpans.length > 0 ? infoSpans[0].textContent.trim() : '';
                var education = infoSpans.length > 1 ? infoSpans[1].textContent.trim() : '';
                var hrBox = card.querySelector('.recruiter-info-box');
                var hrName = '';
                var hrActive = '';
                if (hrBox) {
                    var hrDivs = hrBox.querySelectorAll('div');
                    if (hrDivs.length >= 2) hrName = hrDivs[1].textContent.trim();
                    if (hrDivs.length >= 3) hrActive = hrDivs[2].textContent.trim();
                }
                var extAttr = card.getAttribute('data-tlg-ext');
                var jobId = '';
                if (extAttr) {
                    try {
                        var ext = JSON.parse(decodeURIComponent(extAttr));
                        jobId = ext.jobId || '';
                    } catch(e) {}
                }
                result.push({
                    title: title,
                    href: href,
                    company: company,
                    industry: industry,
                    compScale: compScale,
                    experience: experience,
                    education: education,
                    hrName: hrName,
                    hrActive: hrActive,
                    jobId: jobId
                });
            }
            return JSON.stringify(result);
        }
        return __parseCards();""")

        if not cards_data:
            return []

        jobs = []
        cards = json.loads(cards_data)
        for card in cards:
            job_id = card.get("jobId", "")
            if not job_id or job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            href = card.get("href", "")
            job_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"

            detail = {
                "platform": "liepin",
                "job_id": job_id,
                "title": card.get("title", ""),
                "company": card.get("company", ""),
                "salary": "",
                "area": "",
                "experience": card.get("experience", ""),
                "education": card.get("education", ""),
                "hr_name": card.get("hrName", ""),
                "hr_title": "",
                "hr_active": card.get("hrActive", ""),
                "description": "",
                "company_introduce": "",
                "company_industry": card.get("industry", ""),
                "company_scale": card.get("compScale", ""),
                "company_stage": "",
                "business_info": "",
                "address": "",
                "skills": "",
                "welfare": "",
                "tags": "",
                "url": job_url,
            }

            sal = parse_salary(detail["salary"])
            detail["salary_min"] = sal["salary_min"]
            detail["salary_max"] = sal["salary_max"]
            detail["salary_unit"] = sal["salary_unit"]
            detail["salary_remark"] = sal["salary_remark"]

            if card.get("experience") or card.get("education"):
                detail["tags"] = ", ".join(
                    filter(
                        None, [card.get("experience", ""), card.get("education", "")]
                    )
                )

            if detail["title"] and detail["company"]:
                jobs.append(detail)

        return jobs

    def _check_blocked(self, tab, step):
        url = tab.url
        if "safe.liepin.com" in url or "verifysms" in url or "intercept" in url:
            print(f"[反爬拦截] {step}: {url[:120]}")
            return True
        return False

    def _remove_target_blank(self, tab):
        tab.run_js("""function f(){
            var links = document.querySelectorAll('a[data-nick="job-detail-job-info"]');
            for(var i=0; i<links.length; i++) links[i].removeAttribute('target');
            return links.length;
        }return f();""")

    def _open_detail_same_tab(self, tab, job_url):
        tab.run_js(f"""function f(){{
            var links = document.querySelectorAll('a[data-nick="job-detail-job-info"]');
            for(var i=0; i<links.length; i++){{
                if(links[i].href.indexOf('{job_url.split("?")[0]}') > -1){{
                    links[i].removeAttribute('target');
                    links[i].click();
                    return true;
                }}
            }}
            return false;
        }}return f();""")
        time.sleep(random.uniform(3, 5))

    def _fetch_details(self, tab, jobs: List[Dict], list_url: str = ""):
        need_detail = [j for j in jobs if j.get("url")]
        total = len(need_detail)
        if not list_url:
            list_url = tab.url

        for i, job in enumerate(need_detail):
            print(f"抓取详情 {i + 1}/{total}: {job['title']}")
            try:
                self._remove_target_blank(tab)

                link = tab.ele('css:a[data-nick="job-detail-job-info"]', timeout=5)
                if link:
                    link.click()
                else:
                    tab.get(job["url"])
                time.sleep(random.uniform(4, 7))

                if self._check_blocked(tab, f"详情-{i + 1}"):
                    time.sleep(random.uniform(60, 90))
                    tab.get(list_url)
                    time.sleep(3)
                    continue

                is_detail = tab.run_js("""function f(){
                    var el = document.querySelector('.job-apply-content');
                    if(!el) return false;
                    var title = document.querySelector('.job-apply-content .name-box .name .job-title');
                    return title ? title.textContent.trim().length > 0 : false;
                }return f();""")

                if not is_detail:
                    print(f"  被重定向回列表页，跳过")
                    tab.get(list_url)
                    time.sleep(3)
                    continue

                info = tab.run_js("""function __parseDetail() {
                    var result = {};
                    var nameBox = document.querySelector('.job-apply-content .name-box');
                    result.title = '';
                    result.salary = '';
                    if(nameBox){
                        var titleEl = nameBox.querySelector('.name .job-title');
                        result.title = titleEl ? titleEl.textContent.trim() : '';
                        var salaryEl = nameBox.querySelector('.salary');
                        result.salary = salaryEl ? salaryEl.textContent.trim() : '';
                    }
                    var propsSpans = document.querySelectorAll('.job-properties > span:not(.split):not(.recruit-cnt):not(.update-time)');
                    result.expEdu = [];
                    for (var i = 0; i < propsSpans.length; i++) {
                        var t = propsSpans[i].textContent.trim();
                        if (t) result.expEdu.push(t);
                    }
                    var descEl = document.querySelector('dd[data-selector="job-intro-content"]');
                    if(!descEl){
                        descEl = document.querySelector('.job-description-box');
                    }
                    result.description = descEl ? descEl.textContent.trim() : '';
                    var welfareEls = document.querySelectorAll('.job-apply-content-desc .labels > span');
                    result.welfare = [];
                    for (var i = 0; i < welfareEls.length; i++) {
                        var w = welfareEls[i].textContent.trim();
                        if (w) result.welfare.push(w);
                    }
                    var hrName = document.querySelector('.recruiter-container .content .name-box .name');
                    result.hrName = hrName ? hrName.textContent.trim() : '';
                    var hrTitleEl = document.querySelector('.recruiter-container .content .title-box');
                    if (hrTitleEl) {
                        var spans = hrTitleEl.querySelectorAll('span');
                        result.hrTitle = spans.length > 0 ? spans[0].textContent.trim() : '';
                    }
                    var compName = document.querySelector('.company-info-container .company-card .content .name');
                    result.companyName = compName ? compName.textContent.trim() : '';
                    var labelBoxes = document.querySelectorAll('.company-info-container .company-other .label-box, .company-info-container .register-info .label-box');
                    result.companyMeta = {};
                    for (var i = 0; i < labelBoxes.length; i++) {
                        var label = labelBoxes[i].querySelector('.label');
                        var text = labelBoxes[i].querySelector('.text');
                        if (label && text) {
                            result.companyMeta[label.textContent.trim().replace('：', '')] = text.textContent.trim();
                        }
                    }
                    var compIntro = document.querySelector('.company-intro-container .paragraph-box .inner');
                    result.companyIntro = compIntro ? compIntro.textContent.trim() : '';
                    var ldScripts = document.querySelectorAll('script[type="application/ld+json"]');
                    for (var i = 0; i < ldScripts.length; i++) {
                        try {
                            var ld = JSON.parse(ldScripts[i].textContent);
                            if (ld['@type'] === 'JobPosting') {
                                result.ldJson = ld;
                                break;
                            }
                        } catch(e) {}
                    }
                    return JSON.stringify(result);
                }
                return __parseDetail();""")

                if isinstance(info, str):
                    try:
                        info = json.loads(info)
                    except Exception:
                        info = None

                if info and isinstance(info, dict):
                    if info.get("salary"):
                        job["salary"] = info["salary"]
                        sal = parse_salary(info["salary"])
                        job["salary_min"] = sal["salary_min"]
                        job["salary_max"] = sal["salary_max"]
                        job["salary_unit"] = sal["salary_unit"]
                        job["salary_remark"] = sal["salary_remark"]

                    exp_edu = info.get("expEdu", [])
                    for text in exp_edu:
                        if re.match(r"\d+[-~]\d+年", text):
                            job["experience"] = text
                        elif any(
                            k in text
                            for k in [
                                "本科",
                                "硕士",
                                "博士",
                                "大专",
                                "中专",
                                "高中",
                                "不限",
                            ]
                        ):
                            job["education"] = text

                    if info.get("description"):
                        job["description"] = info["description"]

                    if info.get("welfare"):
                        job["welfare"] = ", ".join(info["welfare"])

                    if info.get("hrName"):
                        job["hr_name"] = info["hrName"]
                    if info.get("hrTitle"):
                        job["hr_title"] = info["hrTitle"]

                    if info.get("companyName"):
                        job["company"] = info["companyName"]

                    meta = info.get("companyMeta", {})
                    if "企业行业" in meta:
                        job["company_industry"] = meta["企业行业"]
                    if "人数规模" in meta:
                        job["company_scale"] = meta["人数规模"]
                    if "职位地址" in meta:
                        job["address"] = meta["职位地址"]
                    if "注册资本" in meta or "经营范围" in meta:
                        parts = []
                        if "注册资本" in meta:
                            parts.append(f"注册资本: {meta['注册资本']}")
                        if "经营范围" in meta:
                            parts.append(f"经营范围: {meta['经营范围']}")
                        job["business_info"] = " | ".join(parts)

                    if info.get("companyIntro"):
                        job["company_introduce"] = info["companyIntro"]

                    if info.get("ldJson"):
                        ld = info["ldJson"]
                        if ld.get("description") and not job.get("description"):
                            job["description"] = ld["description"]
                        if ld.get("industry") and not job.get("company_industry"):
                            job["company_industry"] = ld["industry"]
                        if ld.get("experienceRequirements") and not job.get(
                            "experience"
                        ):
                            job["experience"] = ld["experienceRequirements"]
                        if ld.get("educationRequirements") and not job.get("education"):
                            job["education"] = ld["educationRequirements"]
                        if ld.get("jobLocation", {}).get("address", {}).get(
                            "streetAddress"
                        ) and not job.get("address"):
                            job["address"] = ld["jobLocation"]["address"][
                                "streetAddress"
                            ]

                tab.get(list_url)
                time.sleep(random.uniform(3, 5))

                if self._check_blocked(tab, f"回列表-{i + 1}"):
                    time.sleep(random.uniform(60, 90))
                    tab.get(list_url)
                    time.sleep(3)

                tab.run_js("window.scrollTo(0, " + str(random.randint(50, 300)) + ")")

                if (i + 1) % 5 == 0 and i < total - 1:
                    print(f"已抓取 {i + 1} 个详情，休息一下...")
                    time.sleep(random.uniform(10, 20))

                if i < total - 1:
                    self._random_delay(10, 20)

            except Exception as e:
                print(f"详情抓取失败: {job['title']}: {e}")
                try:
                    tab.get(list_url)
                    time.sleep(3)
                except Exception:
                    pass
                continue
