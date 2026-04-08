import re
import pandas as pd
from typing import List, Dict, Tuple, Optional
from collections import Counter


class RuleEngine:
    def __init__(self, rules: dict):
        self.rules = rules
        self.weights = {
            "outsourcer": -100,
            "overtime_each": -5,
            "overtime_cap": -25,
            "salary_red_flag": -50,
            "low_salary": -30,
            "company_red_flag": -50,
            "small_company": -10,
            "frequent_hire": -15,
            "salary_range_too_wide": -10,
            "salary_too_low": -15,
            "description_too_short": -10,
            "no_salary": -30,
            "title_too_generic": -10,
        }

    def analyze(self, df: pd.DataFrame) -> pd.DataFrame:
        essential_cols = ["salary", "description", "experience", "education"]
        for col in essential_cols:
            if col in df.columns:
                df = df[
                    df[col].notna()
                    & (df[col] != "")
                    & (df[col] != "nan")
                    & (df[col].str.lower() != "none")
                ]
        if len(df) == 0:
            return pd.DataFrame()

        results = []
        company_job_counts = Counter()
        for c in df["company"].tolist():
            company_job_counts[str(c).strip().lower()] += 1

        for idx, row in df.iterrows():
            result = self._analyze_single(row, company_job_counts)
            results.append(result)

        return pd.DataFrame(results)

    def _analyze_single(self, row: pd.Series, company_job_counts: Counter) -> dict:
        score = 100
        reasons = []

        company = str(row.get("company", "")).lower().strip()
        title = str(row.get("title", ""))
        area = str(row.get("area", ""))
        salary = str(row.get("salary", ""))
        salary_min_raw = row.get("salary_min")
        salary_max_raw = row.get("salary_max")
        salary_min = self._to_float(salary_min_raw)
        salary_max = self._to_float(salary_max_raw)
        salary_unit = str(row.get("salary_unit", ""))
        salary_remark = str(row.get("salary_remark", ""))
        tags = str(row.get("tags", ""))
        description = str(row.get("description", ""))
        experience = str(row.get("experience", ""))
        education = str(row.get("education", ""))
        company_scale = str(row.get("company_scale", ""))
        company_industry_val = str(row.get("company_industry", ""))
        welfare = str(row.get("welfare", ""))
        platform = str(row.get("platform", ""))

        full_text = f"{company} {title} {tags} {description}".lower()
        welfare_text = welfare.lower()

        bonus = 0
        if welfare and welfare not in ("", "nan", "None"):
            bonus += 5
        if company_scale and company_scale not in ("", "nan", "None"):
            scale_num = self._extract_company_size(company_scale)
            if scale_num and scale_num >= 100:
                bonus += 5
        if company_industry_val and company_industry_val not in ("", "nan", "None"):
            bonus += 3
        if area and area not in ("", "nan", "None"):
            bonus += 2
        if salary_min and salary_min >= 10:
            bonus += 5
        if len(description) >= 200:
            bonus += 5

        score = 70 + bonus

        outsourcer_keywords = self.rules.get("outsourcer_keywords", [])
        for keyword in outsourcer_keywords:
            if keyword.lower() in full_text:
                score += self.weights["outsourcer"]
                reasons.append(f"疑似外包/猎头: {keyword}")
                break

        overtime_keywords = self.rules.get("overtime_keywords", [])
        overtime_count = 0
        for keyword in overtime_keywords:
            kw = keyword.lower()
            if kw in full_text and kw not in welfare_text:
                overtime_count += 1
                if overtime_count <= 3:
                    reasons.append(f"隐晦加班表述: {keyword}")
        if overtime_count > 0:
            penalty = min(
                overtime_count * self.weights["overtime_each"],
                self.weights["overtime_cap"],
            )
            score += penalty

        company_red_flags = self.rules.get("company_red_flags", [])
        for flag in company_red_flags:
            if flag.lower() in full_text:
                score += self.weights["company_red_flag"]
                reasons.append(f"公司红线: {flag}")
                break

        low_salary_keywords = self.rules.get("low_salary_keywords", [])
        salary_text = f"{salary} {salary_remark}".lower()
        for kw in low_salary_keywords:
            if kw.lower() in salary_text:
                score += self.weights["low_salary"]
                reasons.append(f"低薪结构: {kw}")
                break

        if not salary or salary in ("", "nan", "0", "面议"):
            score += self.weights["no_salary"]
            reasons.append("薪资为空或面议")

        salary_flags = self.rules.get("salary_red_flags", [])
        for flag in salary_flags:
            if flag in salary:
                score += self.weights["salary_red_flag"]
                reasons.append("薪资不透明")
                break

        if salary_min and salary_max and salary_min > 0 and salary_max > 0:
            range_ratio = salary_max / salary_min
            max_ratio = self.rules.get("max_salary_range_ratio", 2.0)
            if range_ratio > max_ratio:
                score += self.weights["salary_range_too_wide"]
                reasons.append(
                    f"薪资范围过大: {salary_min}-{salary_max}{salary_unit} (倍数={range_ratio:.1f})"
                )

            min_threshold = self.rules.get("min_salary_threshold", 5)
            if salary_min < min_threshold:
                score += self.weights["salary_too_low"]
                reasons.append(f"薪资偏低: 最低{salary_min}k")

        min_desc_len = self.rules.get("description_min_length", 50)
        if len(description) < min_desc_len:
            score += self.weights["description_too_short"]
            reasons.append(f"描述过短: {len(description)}字")

        if salary_min and salary_max and salary_min > 0 and salary_max > 0:
            range_ratio = salary_max / salary_min
            max_ratio = self.rules.get("max_salary_range_ratio", 2.0)
            if range_ratio > max_ratio:
                score += self.weights["salary_range_too_wide"]
                reasons.append(
                    f"薪资范围过大: {salary_min}-{salary_max}{salary_unit} (倍数={range_ratio:.1f})"
                )

            city_thresholds = self.rules.get("city_salary_thresholds", {})
            min_threshold = self.rules.get("min_salary_threshold", 5)
            for city_name, threshold in city_thresholds.items():
                if city_name in area:
                    min_threshold = threshold
                    break
            if salary_min < min_threshold:
                score += self.weights["salary_too_low"]
                reasons.append(f"薪资偏低: 最低{salary_min}k")

        small_threshold = self.rules.get("small_company_threshold", 50)
        if company_scale and company_scale not in ("", "nan", "None"):
            scale_num = self._extract_company_size(company_scale)
            if scale_num is not None and scale_num < small_threshold:
                score += self.weights["small_company"]
                reasons.append(f"公司规模小: {company_scale}")

        hire_threshold = self.rules.get("frequent_hire_threshold", 5)
        hire_count = company_job_counts.get(company, 0)
        if hire_count >= hire_threshold:
            score += self.weights["frequent_hire"]
            reasons.append(f"频繁招人: {hire_count}个同类岗位")

        generic_titles = self.rules.get(
            "generic_title_keywords", ["工程师", "专员", "助理", "实习生"]
        )
        is_generic = False
        for gt in generic_titles:
            if title == gt:
                is_generic = True
                break
        if is_generic:
            score += self.weights["title_too_generic"]
            reasons.append(f"岗位名称过于笼统: {title}")

        if score >= 95:
            recommendation = "推荐"
        elif score >= 75:
            recommendation = "谨慎"
        else:
            recommendation = "不推荐"

        result = row.to_dict()
        result["score"] = max(0, min(100, score))
        result["reasons"] = "; ".join(reasons) if reasons else "无明显问题"
        result["recommendation"] = recommendation

        return result

    def _to_float(self, val) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    def _extract_company_size(self, scale_str: str) -> Optional[int]:
        m = re.search(r"(\d+)", scale_str)
        if m:
            return int(m.group(1))
        return None

    def _parse_salary_range_from_fields(
        self, salary: str, salary_min: str, salary_max: str
    ) -> Optional[Tuple[float, float]]:
        if salary_min and salary_max:
            try:
                mn = float(salary_min)
                mx = float(salary_max)
                if mn > 0 and mx > 0:
                    return (mn, mx)
            except ValueError:
                pass
        return self._parse_salary_range(salary)

    def _parse_salary_range(self, salary: str) -> Optional[Tuple[float, float]]:
        if not salary or salary == "面议":
            return None

        salary = (
            salary.replace("K", "k")
            .replace("k", "")
            .replace("·", "-")
            .replace("~", "-")
        )
        salary = re.sub(r"[^\d\-]", "", salary)

        patterns = [
            r"(\d+\.?\d*)-(\d+\.?\d*)k?",
            r"(\d+\.?\d*)-(\d+\.?\d*)万",
        ]

        for pattern in patterns:
            match = re.search(pattern, salary)
            if match:
                min_sal = float(match.group(1))
                max_sal = float(match.group(2))
                if "万" in pattern:
                    min_sal *= 10
                    max_sal *= 10
                return (min_sal, max_sal)

        return None
