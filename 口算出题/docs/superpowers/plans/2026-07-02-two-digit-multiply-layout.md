# Two-Digit Multiply Layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为现有口算出题脚本新增 `problem_type=8`，生成两位数乘两位数横式题，并为学生自行列竖式预留大块书写空间。

**Architecture:** 先把 [calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/calq.py>) 里“题目生成”和“文档生成”从顶层脚本拆成可测试函数，再用 TDD 补入 `problem_type=8` 的题目与版式规则。文档渲染仍沿用当前 `row_nums / col_nums / problem_types` 分段流程，只对 `problem_type=8` 分段放大行高，最后把 [config.ini](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/config.ini>) 调整为 `4 × 3` 测试配置并跑一次真实生成验证。

**Tech Stack:** Python 3、`python-docx`、`unittest`、`py_compile`

---

### Task 1: 让脚本可导入并建立题型测试入口

**Files:**
- Modify: [calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/calq.py>)
- Create: [tests/test_calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/tests/test_calq.py>)

- [ ] **Step 1: 写失败测试，约束 `problem_type=8` 的题目格式**

```python
import re
import unittest

from calq import generate_problem


class GenerateProblemTests(unittest.TestCase):
    def test_problem_type_8_generates_two_digit_multiplication(self):
        problem = generate_problem(8)

        match = re.fullmatch(r"(\d{2}) × (\d{2}) = ", problem)

        self.assertIsNotNone(match)
        left = int(match.group(1))
        right = int(match.group(2))
        self.assertGreaterEqual(left, 10)
        self.assertLessEqual(left, 99)
        self.assertGreaterEqual(right, 10)
        self.assertLessEqual(right, 99)
```

- [ ] **Step 2: 运行单测，确认它先因为缺少题型分支而失败**

Run: `python -m unittest tests.test_calq.GenerateProblemTests.test_problem_type_8_generates_two_digit_multiplication -v`

Expected: `FAIL`，因为 `generate_problem(8)` 还没有返回符合正则的内容，或导入时顶层脚本直接执行导致测试不可控。

- [ ] **Step 3: 最小重构 `calq.py`，把顶层执行挪进 `main()`，保留现有行为**

```python
def load_settings(config_path="config.ini"):
    config = configparser.ConfigParser()
    config.read(config_path, encoding="utf-8")
    settings = config["SETTINGS"]
    return {
        "num_pages": int(settings["num_pages"]),
        "problem_type": int(settings["problem_type"]),
        "row_num": int(settings["row_num"]),
        "col_num": int(settings["col_num"]),
        "row_nums": [int(x) for x in settings["row_nums"].split("/")],
        "col_nums": [int(x) for x in settings["col_nums"].split("/")],
        "problem_types": [int(x) for x in settings["problem_types"].split("/")],
    }


def main(config_path="config.ini"):
    settings = load_settings(config_path)
    build_document(settings)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 再次运行同一条单测，确认现在因为题型 8 未实现而失败**

Run: `python -m unittest tests.test_calq.GenerateProblemTests.test_problem_type_8_generates_two_digit_multiplication -v`

Expected: `FAIL`，失败点集中在正则不匹配，而不是导入异常或脚本副作用。

- [ ] **Step 5: 提交这一步的可测试化重构**

```bash
git add calq.py tests/test_calq.py
git commit -m "refactor: make calq importable for tests"
```

### Task 2: 用 TDD 加入 `problem_type=8`

**Files:**
- Modify: [calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/calq.py>)
- Modify: [tests/test_calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/tests/test_calq.py>)

- [ ] **Step 1: 扩展失败测试，锁定普通题型仍可工作**

```python
    def test_problem_type_3_still_generates_add_or_subtract(self):
        problem = generate_problem(3)
        self.assertRegex(problem, r"^\d+ [+-] \d+ = $")
```

- [ ] **Step 2: 运行两条测试，确认 `problem_type=8` 失败、`problem_type=3` 通过**

Run: `python -m unittest tests.test_calq.GenerateProblemTests -v`

Expected: 至少 `problem_type=8` 失败；`problem_type=3` 应继续通过。

- [ ] **Step 3: 最小实现 `problem_type=8` 的题目生成**

```python
    elif problem_type == 8:
        a = randint(10, 99)
        b = randint(10, 99)
        return f"{a} × {b} = "
```

- [ ] **Step 4: 运行测试，确认两条都通过**

Run: `python -m unittest tests.test_calq.GenerateProblemTests -v`

Expected: `OK`

- [ ] **Step 5: 提交新题型生成逻辑**

```bash
git add calq.py tests/test_calq.py
git commit -m "feat: add two-digit multiplication problems"
```

### Task 3: 用测试驱动加入大留白版式

**Files:**
- Modify: [calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/calq.py>)
- Modify: [tests/test_calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/tests/test_calq.py>)

- [ ] **Step 1: 写失败测试，约束 `problem_type=8` 的表格结构与行高**

```python
from docx import Document

from calq import build_document


class DocumentLayoutTests(unittest.TestCase):
    def test_problem_type_8_uses_three_columns_four_rows_with_tall_rows(self):
        settings = {
            "num_pages": 1,
            "problem_type": 8,
            "row_num": 4,
            "col_num": 3,
            "row_nums": [4],
            "col_nums": [3],
            "problem_types": [8],
        }

        output_path = build_document(settings, output_path="test_problem_type_8.docx")
        document = Document(output_path)
        table = document.tables[0]

        self.assertEqual(len(table.rows), 4)
        self.assertEqual(len(table.columns), 3)
        self.assertRegex(table.rows[0].cells[0].text, r"^\d{2} × \d{2} = $")
        self.assertIsNotNone(table.rows[0]._tr.trPr)
```

- [ ] **Step 2: 运行文档测试，确认它先失败**

Run: `python -m unittest tests.test_calq.DocumentLayoutTests.test_problem_type_8_uses_three_columns_four_rows_with_tall_rows -v`

Expected: `FAIL`，因为 `build_document` 还未暴露、或没有行高规则。

- [ ] **Step 3: 最小实现文档构建函数与题型行高规则**

```python
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.shared import Inches, Pt


def get_row_height_inches(problem_type):
    if problem_type == 8:
        return 2.1
    return None


def build_document(settings, output_path=None):
    doc = Document()
    for page_number in range(settings["num_pages"]):
        date_time_score = doc.add_paragraph("日期：                          计算时间：                            成绩：                            ")
        date_time_score.style = doc.styles["Normal"]
        for run in date_time_score.runs:
            run.font.size = Pt(14)

        for section_idx in range(len(settings["row_nums"])):
            current_row_num = settings["row_nums"][section_idx]
            current_col_num = settings["col_nums"][section_idx]
            current_problem_type = settings["problem_types"][section_idx]
            table = doc.add_table(rows=current_row_num, cols=current_col_num)
            table.autofit = False
            for row in table.rows:
                row_height = get_row_height_inches(current_problem_type)
                if row_height is not None:
                    row.height = Inches(row_height)
                    row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
                for cell in row.cells:
                    cell.text = generate_problem(current_problem_type)
                    cell.width = Inches(2.3)
                    cell.paragraphs[0].runs[0].font.size = Pt(14)
        if page_number < settings["num_pages"] - 1:
            doc.add_section()

    if output_path is None:
        current_time = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f"{settings['problem_type']}_{current_time}.docx"
    doc.save(output_path)
    return output_path
```

- [ ] **Step 4: 运行文档测试，确认通过**

Run: `python -m unittest tests.test_calq.DocumentLayoutTests.test_problem_type_8_uses_three_columns_four_rows_with_tall_rows -v`

Expected: `OK`

- [ ] **Step 5: 提交版式实现**

```bash
git add calq.py tests/test_calq.py
git commit -m "feat: add tall layout for multiplication worksheet"
```

### Task 4: 设置配置并做真实生成验证

**Files:**
- Modify: [config.ini](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/config.ini>)
- Verify: [calq.py](</E:/3陈忱/1协和学院/协和学院教学/教学软件/自动化小工具/口算出题/calq.py>)

- [ ] **Step 1: 修改配置为这次要测试的 `4 × 3` 乘法版式**

```ini
[SETTINGS]
num_pages = 1
problem_type = 8
row_num = 4
col_num = 3
row_nums = 4
col_nums = 3
problem_types = 8
```

- [ ] **Step 2: 运行全量单测，确认回归通过**

Run: `python -m unittest discover -s tests -v`

Expected: `OK`

- [ ] **Step 3: 运行语法校验**

Run: `python -m py_compile calq.py calq2.py`

Expected: 无输出

- [ ] **Step 4: 生成真实文档并检查输出文件名**

Run: `python calq.py`

Expected: 当前目录新增一个以 `8_` 开头的 `.docx`

- [ ] **Step 5: 用 `python-docx` 复核文档结构**

```python
from docx import Document
from pathlib import Path

latest = max(Path(".").glob("8_*.docx"), key=lambda path: path.stat().st_mtime)
doc = Document(latest)
table = doc.tables[0]
print(latest.name)
print(len(table.rows), len(table.columns))
print(table.rows[0].cells[0].text)
```

Expected: 文件名正确、`4 3`、首题为 `两位数 × 两位数 =`

- [ ] **Step 6: 提交配置与验证后的最终变更**

```bash
git add config.ini calq.py tests/test_calq.py
git commit -m "feat: support multiplication worksheet spacing"
```
