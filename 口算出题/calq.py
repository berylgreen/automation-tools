import configparser
from datetime import datetime
from pathlib import Path
from random import choice, randint

from docx import Document
from docx.shared import Inches, Pt


def safe_operation(lower, upper, operation):
    """Helper function to generate safe operations within a given range."""
    while True:
        a = randint(lower, upper)
        b = randint(lower, upper)
        result = a + b if operation == "+" else a - b
        if lower <= result <= upper:
            return a, b, result


def safe_operation2(lower, upper):
    """Helper function to generate safe operations within a given range."""
    while True:
        a = randint(lower, upper)
        b = randint(lower, upper)
        return a, b


def safe_operation3(lower_a, upper_a, lower_b, upper_b, lower_c, upper_c):
    """Helper function to generate safe operations within a given range."""
    exchange = False
    a = randint(lower_a, upper_a)
    b = randint(lower_b, upper_b)
    operation = choice(["+", "-"])
    if operation == "+":
        result = a + b
        if lower_c <= result <= upper_c:
            return a, b, result, operation, exchange

    operation = "-"
    result = a - b
    if lower_c <= result <= upper_c:
        return a, b, result, operation, exchange

    exchange = True
    result = b - a
    if lower_c <= result <= upper_c:
        return a, b, result, operation, exchange
    return 0, 0, 0, operation, exchange


def generate_problem(problem_type):
    if problem_type == 0:
        a, b, result = safe_operation(1, 10, choice(["+", "-"]))
        return f"{a} + {b} = " if result == a + b else f"{a} - {b} = "
    if problem_type == 1:
        a, b, _ = safe_operation(0, 10, choice(["+", "-"]))
        c, _, result = safe_operation(1, 10, choice(["+", "-"]))
        operations = [choice(["+", "-"]) for _ in range(2)]
        return f"{a} {operations[0]} {b} {operations[1]} {c} = "
    if problem_type == 2:
        a, b, result, operation, exchange = safe_operation3(1, 20, 1, 20, 1, 20)
        if exchange:
            return f"{b} {operation} {a} = "
        return f"{a} {operation} {b} = "
    if problem_type == 3:
        a, b, result, operation, exchange = safe_operation3(1, 100, 1, 100, 1, 100)
        if exchange:
            return f"{b} {operation} {a} = "
        return f"{a} {operation} {b} = "
    if problem_type == 4:
        operations = ["", ""]
        exchanges = [False, False]
        a, b, _, operations[0], exchanges[0] = safe_operation3(1, 100, 0, 100, 0, 100)
        c, d, result, operations[1], exchanges[1] = safe_operation3(_, _, 1, 100, 0, 100)
        if exchanges[1]:
            if exchanges[0]:
                return f"{d} {operations[1]} ({b} {operations[0]} {a}) = "
            return f"{d} {operations[1]} ({a} {operations[0]} {b}) = "
        if exchanges[0]:
            return f"{b} {operations[0]} {a} {operations[1]} {d} = "
        return f"{a} {operations[0]} {b} {operations[1]} {d} = "
    if problem_type == 5:
        a, b, _ = safe_operation(0, 200, choice(["+", "-"]))
        c, _, result = safe_operation(0, 200, choice(["+", "-"]))
        operations = [choice(["+", "-"]) for _ in range(2)]
        return f"{a} {operations[0]} {b} {operations[1]} {c} = "
    if problem_type == 6:
        a, b, result = safe_operation(1, 1000, choice(["+", "-"]))
        return f"{a} + {b} = " if result == a + b else f"{a} - {b} = "
    if problem_type == 7:
        a, b = safe_operation2(100, 1000)
        operations = [choice(["+", "-"]) for _ in range(1)]
        return f"{a} {operations[0]} {b} = "
    return None


def load_settings(config_path=None):
    if config_path is None:
        config_path = Path(__file__).with_name("config.ini")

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


def build_document(settings):
    doc = Document()
    for page_number in range(settings["num_pages"]):
        date_time_score = doc.add_paragraph(
            "鏃ユ湡锛?                          璁＄畻鏃堕棿锛?                            鎴愮哗锛?                            "
        )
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
                for cell in row.cells:
                    cell.text = generate_problem(current_problem_type)
                    cell.width = Inches(2.3)
                    cell.paragraphs[0].runs[0].font.size = Pt(14)

        if page_number < settings["num_pages"] - 1:
            doc.add_section()
    return doc


def main():
    settings = load_settings()
    doc = build_document(settings)
    current_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{settings['problem_type']}_{current_time}.docx"
    doc.save(filename)


if __name__ == "__main__":
    main()
