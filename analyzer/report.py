import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.utils import get_column_letter
from pathlib import Path


class ReportGenerator:
    def __init__(self):
        self.green_fill = PatternFill(
            start_color="90EE90", end_color="90EE90", fill_type="solid"
        )
        self.yellow_fill = PatternFill(
            start_color="FFFF00", end_color="FFFF00", fill_type="solid"
        )
        self.red_fill = PatternFill(
            start_color="FF6B6B", end_color="FF6B6B", fill_type="solid"
        )

    def generate(self, df: pd.DataFrame, output_path):
        output_path = Path(output_path)
        wb = Workbook()
        ws = wb.active
        ws.title = "岗位分析报告"

        columns = [
            "recommendation",
            "score",
            "company",
            "title",
            "salary_min",
            "salary_max",
            "salary_unit",
            "salary_remark",
            "experience",
            "education",
            "area",
            "skills",
            "welfare",
            "hr_name",
            "hr_title",
            "hr_active",
            "company_industry",
            "company_scale",
            "company_stage",
            "reasons",
            "ai_analysis",
            "url",
        ]

        available_cols = [col for col in columns if col in df.columns]
        other_cols = [col for col in df.columns if col not in columns]
        final_cols = available_cols + other_cols

        df_filtered = (
            df[df["recommendation"] != "不推荐"].copy()
            if "recommendation" in df.columns
            else df.copy()
        )
        df_display = df_filtered[final_cols].copy()

        for r_idx, row in enumerate(
            dataframe_to_rows(df_display, index=False, header=True)
        ):
            for c_idx, value in enumerate(row, 1):
                cell = ws.cell(row=r_idx + 1, column=c_idx, value=value)

                if r_idx == 0:
                    cell.font = Font(bold=True)
                    cell.alignment = Alignment(horizontal="center")

        for col_idx, col_name in enumerate(final_cols, 1):
            ws.column_dimensions[
                get_column_letter(col_idx)
            ].width = self._get_column_width(col_name)

        for row_idx in range(2, len(df_display) + 2):
            recommendation = ws.cell(row=row_idx, column=1).value
            if recommendation == "推荐":
                for col_idx in range(1, len(final_cols) + 1):
                    ws.cell(row=row_idx, column=col_idx).fill = self.green_fill
            elif recommendation == "谨慎":
                for col_idx in range(1, len(final_cols) + 1):
                    ws.cell(row=row_idx, column=col_idx).fill = self.yellow_fill
            elif recommendation == "不推荐":
                for col_idx in range(1, len(final_cols) + 1):
                    ws.cell(row=row_idx, column=col_idx).fill = self.red_fill

        ws_summary = wb.create_sheet("统计摘要")
        self._add_summary(ws_summary, df_display)

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        print(f"报告已保存到: {output_path}")

    def _get_column_width(self, col_name: str) -> int:
        widths = {
            "recommendation": 10,
            "score": 8,
            "company": 25,
            "title": 30,
            "salary_min": 10,
            "salary_max": 10,
            "salary_unit": 8,
            "salary_remark": 10,
            "experience": 10,
            "education": 10,
            "area": 20,
            "skills": 30,
            "welfare": 30,
            "hr_name": 12,
            "hr_title": 20,
            "hr_active": 12,
            "company_industry": 15,
            "company_scale": 12,
            "company_stage": 12,
            "reasons": 40,
            "ai_analysis": 40,
            "url": 50,
        }
        return widths.get(col_name, 15)

    def _add_summary(self, ws, df: pd.DataFrame):
        ws["A1"] = "统计摘要"
        ws["A1"].font = Font(bold=True, size=14)

        ws["A3"] = "总岗位数:"
        ws["B3"] = len(df)

        ws["A4"] = "推荐:"
        ws["B4"] = (
            len(df[df["recommendation"] == "推荐"])
            if "recommendation" in df.columns
            else 0
        )

        ws["A5"] = "谨慎:"
        ws["B5"] = (
            len(df[df["recommendation"] == "谨慎"])
            if "recommendation" in df.columns
            else 0
        )

        ws["A6"] = "不推荐:"
        ws["B6"] = (
            len(df[df["recommendation"] == "不推荐"])
            if "recommendation" in df.columns
            else 0
        )

        ws["A8"] = "平均评分:"
        ws["B8"] = df["score"].mean() if "score" in df.columns else "N/A"
