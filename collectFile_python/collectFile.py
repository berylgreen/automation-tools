import argparse
import configparser
import csv
import ctypes
from decimal import Decimal, InvalidOperation
import os
import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path


ANSI_RED = "\033[91m"
ANSI_RESET = "\033[0m"
SKIP_REMARK_KEYWORDS = ("免修", "缓考", "休学", "退学", "退课", "不考", "不交")


def enable_ansi_colors():
    if os.environ.get("NO_COLOR") is not None or not sys.stdout.isatty():
        return False
    if os.name != "nt":
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            if kernel32.SetConsoleMode(handle, mode.value | 0x0004):
                return True
    except Exception:
        pass
    return bool(os.environ.get("WT_SESSION") or os.environ.get("TERM_PROGRAM") or os.environ.get("ANSICON"))


def resolve_path(value, base_dir):
    path = Path(value).expanduser()
    return path if path.is_absolute() else base_dir / path


def read_text(path):
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"名单文件编码无法识别，请另存为 UTF-8 或 GBK: {path}")


def _col_ref_to_index(cell_ref):
    col = 0
    for ch in cell_ref:
        if ch.isalpha():
            col = col * 26 + (ord(ch.upper()) - ord("A") + 1)
        else:
            break
    return col - 1 if col > 0 else -1


def _format_xlsx_number(raw):
    text = raw.strip()
    if not text:
        return ""
    try:
        dec = Decimal(text)
    except InvalidOperation:
        return text
    if dec == dec.to_integral_value():
        return format(dec.to_integral_value(), "f")
    return format(dec.normalize(), "f")


def _resolve_first_sheet_path(archive):
    names = set(archive.namelist())
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        try:
            wb_root = ET.fromstring(archive.read("xl/workbook.xml"))
            rels_root = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            rel_map = {
                rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
                for rel in rels_root
                if rel.tag.endswith("Relationship")
            }
            for elem in wb_root.iter():
                if elem.tag.endswith("sheet"):
                    rid = next((v for k, v in elem.attrib.items() if k.endswith("}id") or k == "r:id"), "")
                    target = rel_map.get(rid, "").lstrip("/")
                    if target:
                        full = target if target.startswith("xl/") else f"xl/{target}"
                        if full in names:
                            return full
                    break
        except ET.ParseError:
            pass
    for candidate in sorted(names):
        if candidate.startswith("xl/worksheets/sheet") and candidate.endswith(".xml"):
            return candidate
    raise ValueError("XLSX 文件中未找到可用的工作表")


def read_xlsx_rows(path):
    try:
        with zipfile.ZipFile(path) as archive:
            shared_strings = []
            if "xl/sharedStrings.xml" in archive.namelist():
                ss_root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                for si in ss_root:
                    if si.tag.endswith("si"):
                        parts = [t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"]
                        shared_strings.append("".join(parts))

            sheet_path = _resolve_first_sheet_path(archive)
            sheet_root = ET.fromstring(archive.read(sheet_path))
            rows = []
            for row_idx, row_elem in enumerate(sheet_root.iter(), 1):
                if not row_elem.tag.endswith("}row") and row_elem.tag != "row":
                    continue
                row_num = int(row_elem.attrib.get("r", row_idx))
                cells = {}
                next_col = 0
                for cell in row_elem:
                    if not cell.tag.endswith("}c") and cell.tag != "c":
                        continue
                    ref = cell.attrib.get("r", "")
                    col_idx = _col_ref_to_index(ref) if ref else next_col
                    if col_idx < 0:
                        col_idx = next_col
                    next_col = col_idx + 1
                    cell_type = cell.attrib.get("t", "")
                    value = ""
                    if cell_type == "inlineStr":
                        parts = [t.text or "" for t in cell.iter() if t.tag.endswith("}t") or t.tag == "t"]
                        value = "".join(parts)
                    else:
                        v_elem = next((c for c in cell if c.tag.endswith("}v") or c.tag == "v"), None)
                        raw = v_elem.text if (v_elem is not None and v_elem.text is not None) else ""
                        if cell_type == "s":
                            try:
                                value = shared_strings[int(raw)]
                            except (ValueError, IndexError):
                                value = raw
                        elif cell_type in ("str", "b", "e"):
                            value = raw
                        else:
                            value = _format_xlsx_number(raw)
                    cells[col_idx] = value.strip()
                if cells:
                    max_col = max(cells)
                    rows.append((row_num, [cells.get(i, "") for i in range(max_col + 1)]))
            return rows
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError) as exc:
        raise ValueError(f"无法读取 XLSX 名单文件: {path} ({exc})") from exc


def read_table_rows(path):
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return read_xlsx_rows(path)
    if suffix == ".xls":
        raise ValueError(f"暂不支持旧版 .xls 格式，请在 Excel 中另存为 .xlsx 或 .csv/.txt: {path}")
    text = read_text(path)
    if suffix == ".csv":
        rows = []
        for line_num, row in enumerate(csv.reader(text.splitlines()), 1):
            if row and row[0].lstrip().startswith("#"):
                continue
            rows.append((line_num, [cell.strip() for cell in row]))
        return rows
    rows = []
    for line_num, raw_line in enumerate(text.splitlines(), 1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "\t" in raw_line:
            cells = [cell.strip() for cell in raw_line.split("\t")]
        else:
            cells = [cell.strip() for cell in re.split(r"[,，;；\s]+", stripped) if cell.strip()]
        rows.append((line_num, cells))
    return rows


def load_roster(path, prefix):
    if not path.is_file():
        raise FileNotFoundError(f"找不到学号名单文件: {path}")
    pattern = re.compile(rf"(?<!\d){re.escape(prefix)}\d+(?!\d)")
    rows = read_table_rows(path)
    name_col = None
    remark_col = None
    students = {}
    skipped = []

    for row_num, cells in rows:
        if not any(cells):
            continue
        if name_col is None and not any(pattern.search(c) for c in cells):
            for idx, cell in enumerate(cells):
                header = cell.replace(" ", "")
                if header in ("姓名", "学生姓名", "名字"):
                    name_col = idx
                elif header in ("备注", "状态", "考核状态", "考试状态"):
                    remark_col = idx
            continue

        sid = ""
        sid_col = -1
        for idx, cell in enumerate(cells):
            match = pattern.search(cell)
            if match:
                sid = match.group(0)
                sid_col = idx
                break
        if not sid:
            continue

        name = ""
        name_used_col = -1
        if name_col is not None and name_col < len(cells):
            name = cells[name_col].strip()
            name_used_col = name_col
        if not name:
            for idx in range(sid_col + 1, len(cells)):
                if cells[idx]:
                    name = cells[idx].strip()
                    name_used_col = idx
                    break
        if not name:
            remainder = cells[sid_col].replace(sid, "", 1).strip(" \t,，;；")
            if remainder:
                name = re.split(r"[\s,，;；]+", remainder, maxsplit=1)[0].strip()

        if remark_col is not None and remark_col < len(cells):
            remark = cells[remark_col].strip()
        elif remark_col is None:
            extra_cells = [
                c.strip()
                for idx, c in enumerate(cells)
                if idx not in (sid_col, name_used_col) and c.strip()
            ]
            remark = " ".join(extra_cells)
        else:
            remark = ""
        if remark and any(kw in remark for kw in SKIP_REMARK_KEYWORDS):
            skipped.append((sid, name, remark))
            continue

        if sid in students:
            raise ValueError(f"名单中学号重复: {sid}（第 {row_num} 行）")
        students[sid] = name

    if not students:
        raise ValueError(f"名单中没有找到以 {prefix} 开头的学号: {path}")
    return students, skipped


def extract_numbers_after(filename, start_string):
    if not start_string:
        return filename
    index_start = filename.find(start_string)
    if index_start != -1:
        return start_string + filename[index_start + len(start_string):]
    return filename


def inspect_zip(path, required_extensions):
    try:
        with zipfile.ZipFile(path) as archive:
            files = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
            extensions = {Path(name.replace("\\", "/")).suffix.lower() for name in files}
            missing = [ext for ext in required_extensions if ext not in extensions]
            if not missing:
                return "OK", "合格", "; ".join(files)
            level = "ERROR" if len(missing) == len(required_extensions) else "WARN"
            return level, "缺少 " + "、".join(missing), "; ".join(files)
    except (OSError, zipfile.BadZipFile, EOFError, RuntimeError) as exc:
        return "ERROR", f"无法读取 ZIP: {exc}", ""


def normalize_extensions(raw_value):
    result = []
    for item in raw_value.split("/"):
        ext = item.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = "." + ext
        if ext not in result:
            result.append(ext)
    return tuple(result)


def load_config(config_path):
    config_path = Path(config_path)
    if not config_path.is_file():
        raise FileNotFoundError(f"找不到配置文件: {config_path}")
    config = configparser.ConfigParser()
    config.read(config_path, encoding="utf-8-sig")
    return {
        "source_dir": config.get("Task", "source_dir", fallback="").strip(),
        "student_id_list_file": config.get("Task", "student_id_list_file", fallback="").strip(),
        "output_dir_name": config.get("Task", "output_dir_name", fallback="output").strip() or "output",
        "refresh_interval": max(0, config.getint("Task", "refresh_interval", fallback=0)),
        "student_id_prefix": config.get("Rules", "student_id_prefix", fallback="").strip(),
        "target_extensions": config.get("Rules", "target_extensions", fallback=".zip").strip(),
        "required_extensions": config.get("Rules", "required_extensions", fallback="").strip(),
    }


def save_config(config_path, data):
    config_path = Path(config_path)
    section_fields = {
        "Task": {
            "source_dir": str(data.get("source_dir", "")).strip(),
            "student_id_list_file": str(data.get("student_id_list_file", "")).strip(),
            "output_dir_name": str(data.get("output_dir_name", "output")).strip() or "output",
            "refresh_interval": str(max(0, int(data.get("refresh_interval", 0) or 0))),
        },
        "Rules": {
            "student_id_prefix": str(data.get("student_id_prefix", "")).strip(),
            "target_extensions": str(data.get("target_extensions", ".zip")).strip(),
            "required_extensions": str(data.get("required_extensions", "")).strip(),
        },
    }
    if not config_path.is_file():
        lines = []
        for sec, fields in section_fields.items():
            lines.append(f"[{sec}]")
            for key, val in fields.items():
                lines.append(f"{key} = {val}")
            lines.append("")
        config_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        return load_config(config_path)

    raw_lines = read_text(config_path).splitlines()
    updated_lines = []
    current_section = None
    written_keys = defaultdict(set)

    def flush_missing(section):
        if section not in section_fields:
            return
        for key, val in section_fields[section].items():
            if key not in written_keys[section]:
                updated_lines.append(f"{key} = {val}")
                written_keys[section].add(key)

    for line in raw_lines:
        stripped = line.strip()
        sec_match = re.match(r"^\[([^\]]+)\]$", stripped)
        if sec_match:
            flush_missing(current_section)
            current_section = sec_match.group(1).strip()
            updated_lines.append(line)
            continue
        if current_section in section_fields and stripped and not stripped.startswith(("#", ";")) and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in section_fields[current_section]:
                updated_lines.append(f"{key} = {section_fields[current_section][key]}")
                written_keys[current_section].add(key)
                continue
        updated_lines.append(line)

    flush_missing(current_section)
    for sec, fields in section_fields.items():
        if sec not in written_keys:
            if updated_lines and updated_lines[-1].strip():
                updated_lines.append("")
            updated_lines.append(f"[{sec}]")
            for key, val in fields.items():
                updated_lines.append(f"{key} = {val}")

    config_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    return load_config(config_path)


def prepare_context(config_data, base_dir, source_override=None, roster_override=None, output_dir_override=None):
    base_dir = Path(base_dir)
    source_raw = source_override if source_override else config_data.get("source_dir", "")
    roster_raw = roster_override if roster_override else config_data.get("student_id_list_file", "")
    if not source_raw:
        raise ValueError("收件目录 source_dir 不能为空")
    if not roster_raw:
        raise ValueError("学号名单 student_id_list_file 不能为空")

    source_dir = Path(source_raw).expanduser() if source_override else resolve_path(source_raw, base_dir)
    roster_path = Path(roster_raw).expanduser() if roster_override else resolve_path(roster_raw, base_dir)
    output_name = config_data.get("output_dir_name") or "output"
    prefix = config_data.get("student_id_prefix", "")
    extensions = normalize_extensions(config_data.get("target_extensions", ".zip"))
    if not extensions:
        raise ValueError("config.ini 中的 [Rules] target_extensions 不能为空")
    required = normalize_extensions(config_data.get("required_extensions", ".max/.fbx"))

    if not source_dir.is_dir():
        raise NotADirectoryError(f"收件目录不存在或不是文件夹: {source_dir}")
    source_dir = source_dir.resolve()
    roster_path = roster_path.resolve()

    students, skipped_students = load_roster(roster_path, prefix)
    id_lengths = {len(student_id) - len(prefix) for student_id in students}
    if len(id_lengths) != 1:
        raise ValueError("名单中的学号长度不一致，无法安全识别提交文件名")
    id_pattern = re.compile(rf"(?<!\d){re.escape(prefix)}\d{{{id_lengths.pop()}}}(?!\d)")

    output_suffix = Path(output_name).name or "output"
    output_dir = Path(output_dir_override).expanduser() if output_dir_override else source_dir.parent / f"{source_dir.name}_{output_suffix}"
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    return {
        "source_dir": source_dir,
        "roster_path": roster_path,
        "output_dir": output_dir,
        "prefix": prefix,
        "extensions": extensions,
        "required": required,
        "students": students,
        "skipped_students": skipped_students,
        "id_pattern": id_pattern,
    }


def execute_scan(context):
    source_dir = context["source_dir"]
    output_dir = context["output_dir"]
    prefix = context["prefix"]
    extensions = context["extensions"]
    required = context["required"]
    students = context["students"]
    skipped_students = context["skipped_students"]
    id_pattern = context["id_pattern"]

    records = []
    zip_levels = {}
    submissions = defaultdict(list)
    latest_record_by_sid = {}
    latest_record_by_folder_sid = {}
    subfolder_roster_sids = defaultdict(set)
    target_files = []
    other_files = []

    for path in sorted(source_dir.rglob("*")):
        if not path.is_file() or output_dir == path or output_dir in path.parents:
            continue
        if path.name.startswith("~$"):
            continue
        if path.suffix.lower() in extensions:
            target_files.append(path)
        else:
            other_files.append(path)

    for source in dict.fromkeys(target_files):
        match = id_pattern.search(source.name)
        student_id = match.group(0) if match else ""
        if source.suffix.lower() == ".zip":
            zip_level, status, members = inspect_zip(source, required)
        else:
            zip_level, status, members = "OK", "无需检查", ""
        try:
            mtime_ns = source.stat().st_mtime_ns
            submit_time = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime_ns / 1_000_000_000))
        except OSError:
            mtime_ns = -1
            submit_time = ""
        if student_id:
            submissions[student_id].append(source)
            if student_id in students and source.parent != source_dir:
                subfolder_roster_sids[source.parent].add(student_id)
        record = {
            "学号": student_id,
            "姓名": students.get(student_id, "") if student_id else "",
            "文件名": source.name,
            "文件修改时间": submit_time,
            "路径": str(source),
            "ZIP检查": status,
            "名单状态": "名单内" if student_id in students else ("未识别学号" if not student_id else "名单外"),
            "重复提交": "待汇总",
            "是否最新": "是",
            "单机多人": "否",
            "异常判定": "正常",
            "包内文件": members,
            "_mtime_ns": mtime_ns,
        }
        records.append(record)
        zip_levels[id(record)] = zip_level
        if student_id:
            sort_key = (mtime_ns, source.name)
            prev = latest_record_by_sid.get(student_id)
            if prev is None or sort_key > prev[0]:
                latest_record_by_sid[student_id] = (sort_key, record)
            folder_sid_key = (source.parent, student_id)
            prev_folder = latest_record_by_folder_sid.get(folder_sid_key)
            if prev_folder is None or sort_key > prev_folder[0]:
                latest_record_by_folder_sid[folder_sid_key] = (sort_key, record)

    multi_student_folders = {
        folder: sorted(sids)
        for folder, sids in subfolder_roster_sids.items()
        if len(sids) > 1
    }

    for record in records:
        sid = record["学号"]
        folder = Path(record["路径"]).parent
        record["重复提交"] = "是" if sid and len(submissions[sid]) > 1 else "否"
        is_multi_student = sid in students and folder in multi_student_folders
        if is_multi_student:
            record["单机多人"] = f"是（{'、'.join(multi_student_folders[folder])}）"
        zip_level = zip_levels[id(record)]
        if sid:
            is_latest = record is latest_record_by_sid[sid][1]
            is_folder_latest = record is latest_record_by_folder_sid[(folder, sid)][1]
            record["是否最新"] = "是" if is_latest else "否"
            if is_multi_student and is_folder_latest:
                record["异常判定"] = "ERROR"
            elif not is_latest:
                record["异常判定"] = "历史提交(已覆盖)"
            elif zip_level == "ERROR":
                record["异常判定"] = "ERROR"
            elif zip_level == "WARN" or record["名单状态"] != "名单内":
                record["异常判定"] = "WARN"
            else:
                record["异常判定"] = "正常"
        else:
            record["是否最新"] = "-"
            record["异常判定"] = "ERROR" if zip_level == "ERROR" else "WARN"

    normal_subfolders = {
        Path(record["路径"]).parent
        for record in records
        if record["学号"] and record["异常判定"] == "正常" and Path(record["路径"]).parent != source_dir
    }
    for record in records:
        if not record["学号"] and Path(record["路径"]).parent in normal_subfolders:
            record["异常判定"] = "同目录有正常提交(已消除)"

    submitted = set(submissions) & set(students)
    missing = sorted(set(students) - submitted)

    copy_count = 0
    skip_count = 0
    removed_count = 0
    copy_errors = []
    output_dir.mkdir(parents=True, exist_ok=True)

    # 同一文件夹下存在多个同一学号文件时，仅保留修改时间最新的一个
    latest_per_folder_sid = {}
    for record in records:
        student_id = record["学号"]
        if not student_id or student_id not in students:
            continue
        source = Path(record["路径"])
        try:
            mtime_ns = source.stat().st_mtime_ns
        except OSError:
            continue
        key = (source.parent, student_id)
        prev = latest_per_folder_sid.get(key)
        if prev is None or (mtime_ns, source.name) > (prev[0], prev[1].name):
            latest_per_folder_sid[key] = (mtime_ns, source)

    # 若不同文件夹映射出相同的目标文件名，同样保留最新时间戳的文件
    selected_by_dest = {}
    for (_, student_id), (mtime_ns, source) in latest_per_folder_sid.items():
        new_file_name = extract_numbers_after(source.name, prefix)
        dest_key = new_file_name.casefold()
        prev = selected_by_dest.get(dest_key)
        if prev is None or (mtime_ns, source.name) > (prev[0], prev[2].name):
            selected_by_dest[dest_key] = (mtime_ns, student_id, source, new_file_name)

    keep_names_by_sid = defaultdict(set)
    for _, student_id, _, new_file_name in selected_by_dest.values():
        keep_names_by_sid[student_id].add(new_file_name.casefold())

    # 清理 output 中同一学号的旧文件（保留最新时间戳对应的目标文件）
    for existing in output_dir.iterdir():
        if not existing.is_file() or existing.suffix.lower() not in extensions:
            continue
        match = id_pattern.search(existing.name)
        if not match:
            continue
        existing_sid = match.group(0)
        if existing_sid in keep_names_by_sid and existing.name.casefold() not in keep_names_by_sid[existing_sid]:
            try:
                existing.unlink()
                removed_count += 1
            except Exception as exc:
                copy_errors.append(f"删除旧输出文件失败: {existing}. 原因: {exc}")

    for _, _, source, new_file_name in selected_by_dest.values():
        destination = output_dir / new_file_name
        try:
            if destination.exists():
                source_stat = source.stat()
                destination_stat = destination.stat()
                if source_stat.st_mtime <= destination_stat.st_mtime and source_stat.st_size == destination_stat.st_size:
                    skip_count += 1
                    continue
            shutil.copy2(source, destination)
            copy_count += 1
        except Exception as exc:
            copy_errors.append(f"文件拷贝失败: {source} -> {destination}. 原因: {exc}")

    report_path = output_dir / "提交检查报告.csv"
    with report_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["学号", "姓名", "文件名", "文件修改时间", "路径", "ZIP检查", "名单状态", "重复提交", "是否最新", "单机多人", "异常判定", "包内文件"],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(records)

    error_records = [record for record in records if record["异常判定"] == "ERROR"]
    warn_records = [record for record in records if record["异常判定"] == "WARN"]

    alerts = []
    for level, group in (("ERROR", error_records), ("WARN", warn_records)):
        for record in group:
            folder = Path(record["路径"]).parent
            reasons = []
            if record["ZIP检查"] not in ("合格", "无需检查"):
                reasons.append(record["ZIP检查"])
            if record["名单状态"] != "名单内":
                reasons.append(record["名单状态"])
            if record["单机多人"] != "否":
                reasons.append(f"单机多人提交({folder.name}: {'、'.join(multi_student_folders[folder])})")
            alerts.append({
                "level": level,
                "filename": record["文件名"],
                "sid": record["学号"],
                "name": record["姓名"],
                "path": record["路径"],
                "folder_name": folder.name,
                "reasons": reasons,
                "zip_status": record["ZIP检查"],
                "roster_status": record["名单状态"],
                "multi_student": record["单机多人"],
                "members": record["包内文件"],
            })

    missing_students = []
    if missing:
        missing_set = set(missing)
        suspect_by_sid = defaultdict(list)
        for other in other_files:
            rel_str = str(other.relative_to(source_dir))
            match = id_pattern.search(rel_str)
            if match:
                matched_sid = match.group(0)
                if matched_sid in missing_set:
                    suspect_by_sid[matched_sid].append(other.name)
                continue
            for sid in missing:
                name = students[sid]
                if len(name) >= 2 and name in rel_str:
                    suspect_by_sid[sid].append(other.name)
        for sid in missing:
            suspects = list(dict.fromkeys(suspect_by_sid.get(sid, ())))
            missing_students.append({
                "sid": sid,
                "name": students[sid],
                "suspects": suspects,
            })

    return {
        "scan_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source_dir": str(source_dir),
        "roster_path": str(context["roster_path"]),
        "output_dir": str(output_dir),
        "report_path": str(report_path),
        "total_students": len(students),
        "submitted_count": len(submitted),
        "missing_count": len(missing),
        "target_file_count": len(records),
        "error_count": len(error_records),
        "warn_count": len(warn_records),
        "copy_count": copy_count,
        "skip_count": skip_count,
        "removed_count": removed_count,
        "copy_errors": copy_errors,
        "skipped_students": [
            {"sid": sid, "name": name, "remark": remark}
            for sid, name, remark in skipped_students
        ],
        "missing_students": missing_students,
        "alerts": alerts,
        "records": records,
    }


def run_scan(config_data, base_dir, source_override=None, roster_override=None, output_dir_override=None):
    context = prepare_context(
        config_data,
        base_dir,
        source_override=source_override,
        roster_override=roster_override,
        output_dir_override=output_dir_override,
    )
    return execute_scan(context)


def main():
    parser = argparse.ArgumentParser(description="收集学生提交文件（支持任意扩展名，ZIP 自动检查包内文件）")
    parser.add_argument("--source", help="临时覆盖配置中的收件目录")
    parser.add_argument("--roster", help="临时覆盖配置中的学号名单")
    parser.add_argument("--output-dir", help="临时覆盖输出目录")
    args = parser.parse_args()
    base_dir = Path(__file__).resolve().parent
    config_path = base_dir / "config.ini"
    config_data = load_config(config_path)
    refresh_interval = config_data["refresh_interval"]
    use_color = enable_ansi_colors()
    context = prepare_context(
        config_data,
        base_dir,
        source_override=args.source,
        roster_override=args.roster,
        output_dir_override=args.output_dir,
    )
    skipped_students = context["skipped_students"]
    if skipped_students:
        skipped_preview = "、".join(f"{sid} {name}({remark})" for sid, name, remark in skipped_students)
        print(f"按备注跳过 {len(skipped_students)} 人: {skipped_preview}")

    while True:
        result = execute_scan(context)
        for err in result["copy_errors"]:
            print(err)
        print(f"\n扫描时间: {result['scan_time']}")
        print(
            f"名单人数: {result['total_students']}，已提交: {result['submitted_count']}，"
            f"未提交: {result['missing_count']}，目标文件数: {result['target_file_count']}，"
            f"ERROR: {result['error_count']}，WARN: {result['warn_count']}"
        )
        removed_tip = f"，清理旧文件 {result['removed_count']} 个" if result["removed_count"] else ""
        print(
            f"文件处理完成！本次新提取/更新 {result['copy_count']} 个文件，"
            f"跳过 {result['skip_count']} 个未更改文件{removed_tip}。输出目录: {result['output_dir']}"
        )
        print(f"检查报告: {result['report_path']}")
        for alert in result["alerts"]:
            line = f"[{alert['level']}] {alert['filename']} | {' | '.join(alert['reasons'])}"
            if alert["level"] == "ERROR" and use_color:
                print(f"{ANSI_RED}{line}{ANSI_RESET}")
            else:
                print(line)
        if result["missing_students"]:
            print(f"{ANSI_RED}未提交:{ANSI_RESET}" if use_color else "未提交:")
            for item in result["missing_students"]:
                missing_line = f"  {item['sid']} {item['name']}"
                suspects = item["suspects"]
                if suspects:
                    preview = "、".join(suspects[:3])
                    if len(suspects) > 3:
                        preview += f" 等 {len(suspects)} 个非目标格式文件"
                    missing_line += f" | 疑似错格式: {preview}"
                print(f"{ANSI_RED}{missing_line}{ANSI_RESET}" if use_color else missing_line)
        if refresh_interval <= 0 or result["missing_count"] == 0:
            break
        print(f"\n{refresh_interval} 秒后刷新，按 Ctrl+C 退出。")
        time.sleep(refresh_interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已停止监控。")
    except Exception as exc:
        print(f"运行失败: {exc}")
        raise SystemExit(1)
