import pandas as pd
from typing import List, Dict
from openai import OpenAI
import json
import time


class AIAnalyzer:
    def __init__(self, config: dict):
        self.config = config
        self.enabled = config.get("enabled", False)
        self.client = None
        self.batch_size = config.get("batch_size", 10)

        if self.enabled and config.get("api_key"):
            self.client = OpenAI(
                api_key=config.get("api_key", ""),
                base_url=config.get("base_url", "https://api.openai.com/v1"),
            )

    def analyze(self, df: pd.DataFrame) -> pd.DataFrame:
        if not self.enabled or not self.client:
            df["ai_analysis"] = ""
            df["ai_score"] = 0
            return df

        recommended = df[df["recommendation"] == "推荐"].copy()
        other = df[df["recommendation"] != "推荐"].copy()

        other["ai_analysis"] = ""
        other["ai_score"] = 0

        if len(recommended) == 0:
            return df

        print(
            f"AI分析: {len(recommended)}条推荐岗位，批量{self.batch_size}条/次",
            flush=True,
        )
        results = []
        total = len(recommended)
        batches = (total + self.batch_size - 1) // self.batch_size

        for batch_idx in range(batches):
            start = batch_idx * self.batch_size
            end = min(start + self.batch_size, total)
            batch_rows = recommended.iloc[start:end]

            print(
                f"  批次 {batch_idx + 1}/{batches} ({start + 1}-{end}/{total})",
                flush=True,
            )
            batch_results = self._analyze_batch(batch_rows)
            results.extend(batch_results)

            if batch_idx < batches - 1:
                time.sleep(1)

        rec_df = pd.DataFrame(results)
        final = pd.concat([rec_df, other], ignore_index=True)
        return final

    def _analyze_batch(self, batch_df: pd.DataFrame) -> List[dict]:
        jobs_text = []
        for idx, row in batch_df.iterrows():
            job_info = (
                f"[{idx}] 公司:{row.get('company', '')} "
                f"岗位:{row.get('title', '')} "
                f"薪资:{row.get('salary', '')} "
                f"经验:{row.get('experience', '')} "
                f"学历:{row.get('education', '')} "
                f"规模:{row.get('company_scale', '')} "
                f"行业:{row.get('company_industry', '')} "
                f"福利:{str(row.get('welfare', ''))[:100]} "
                f"描述:{str(row.get('description', '无'))[:200]}"
            )
            jobs_text.append(job_info)

        jobs_block = "\n".join(jobs_text)

        prompt = f"""你是一位资深的求职顾问。请对以下{len(batch_df)}个推荐岗位进行深度分析，找出可能存在的问题。

{jobs_block}

请严格按以下JSON格式返回，key为岗位编号，不要有任何其他文字：
{{"结果": {{"0": {{"is_good": true, "risk": "", "score": 100}}, "1": {{"is_good": true, "risk": "", "score": 100}}}}}}

评分规则：
- is_good: true=确实优质, false=存在隐患
- risk: 简短描述风险点（如"描述含外包性质""薪资结构可疑"等），无风险则留空
- score: 0-100，100=无任何问题

注意：这些岗位已经过规则筛选，大部分是正常的。请只标记真正有问题的。"""

        json_format_example = {
            "结果": {"0": {"is_good": True, "risk": "", "score": 100}}
        }

        try:
            response = self.client.chat.completions.create(
                model=self.config.get("model", "gpt-4o-mini"),
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1,
                timeout=60,
            )

            content = response.choices[0].message.content
            parsed = json.loads(content)
            ai_results = parsed.get("结果", parsed.get("result", {}))

            results = []
            for idx, row in batch_df.iterrows():
                result = row.to_dict()
                idx_str = str(idx)

                if idx_str in ai_results:
                    ai = ai_results[idx_str]
                    is_good = ai.get("is_good", True)
                    risk = ai.get("risk", "")
                    ai_score = ai.get("score", 100)

                    result["ai_analysis"] = risk if risk else "无明显风险"
                    result["ai_score"] = ai_score

                    if not is_good and result.get("score", 100) >= 60:
                        result["score"] = max(50, int(ai_score * 0.6))
                        result["recommendation"] = "谨慎"
                        result["reasons"] = f"AI风险: {risk}; " + result.get(
                            "reasons", ""
                        )
                else:
                    result["ai_analysis"] = "未分析"
                    result["ai_score"] = 100

                results.append(result)

            return results

        except Exception as e:
            print(f"  AI批次分析失败: {e}")
            results = []
            for idx, row in batch_df.iterrows():
                result = row.to_dict()
                result["ai_analysis"] = f"分析失败: {e}"
                result["ai_score"] = 0
                results.append(result)
            return results
