# Job Filter

招聘信息智能筛选系统。自动爬取 Boss直聘、猎聘，规则引擎 + AI 深度分析，生成 Excel 报告。

## 安装

```bash
uv sync
cp config.yaml.example config.yaml
```

## 使用

```bash
# 爬取
python main.py crawl -p boss -k "算法工程师" -c "成都" -n 5
python main.py crawl -p liepin -k "AI" -c "上海" -n 5

# 批量爬取
python batch_crawl.py test      # 测试模式
python batch_crawl.py full       # 完整模式
python batch_crawl.py merge      # 合并数据

# 筛选
python main.py analyze -i data/raw/all_jobs_merged_xxx.csv
python main.py analyze -i data/raw/all_jobs_merged_xxx.csv --ai
```

## 项目结构

```
spiders/        爬虫 (Boss直聘 / 猎聘，DrissionPage)
analyzer/       规则引擎 + AI 分析 + 报告生成
batch_crawl.py  批量编排
main.py         CLI 入口
config.yaml     配置 (gitignore)
```

## 筛选规则

- 预过滤：薪资/描述/经验/学历为空的记录直接排除
- 基础分 70，福利/规模/薪资/描述等满足条件加分，最高 95
- 扣分：外包(-100)、公司红线(-50)、面议(-50)、加班暗示(-5/条)、低薪(-15) 等
- 推荐 >=95 / 谨慎 >=75 / 不推荐 <75
- AI 分析：仅对推荐岗位批量二次筛选，有风险自动降级
