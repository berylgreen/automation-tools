import configparser
import argparse
import csv
import re
import shutil
import time
import zipfile
from collections import defaultdict
from pathlib import Path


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


def load_roster(path, prefix):
    if not path.is_file():
        raise FileNotFoundError(f"找不到学号名单文件: {path}")
    pattern = re.compile(rf"(?<!\d){re.escape(prefix)}\d+(?!\d)")
    students = {}
    for line_number, line in enumerate(read_text(path).splitlines(), 1):
        match = pattern.search(line)
        if not match:
            continue
        student_id = match.group(0)
        name = line.replace(student_id, "", 1).strip(" \t,，;；")
        if student_id in students:
            raise ValueError(f"名单中学号重复: {student_id}（第 {line_number} 行）")
        students[student_id] = name
    if not students:
        raise ValueError(f"名单中没有找到以 {prefix} 开头的学号: {path}")
    return students


def load_optional_names(roster_path, students, prefix):
    companion = roster_path.with_name(roster_path.stem.replace("_学号", "") + roster_path.suffix)
    if companion == roster_path or not companion.is_file():
        return
    pattern = re.compile(rf"(?<!\d){re.escape(prefix)}\d+(?!\d)")
    try:
        lines = read_text(companion).splitlines()
    except (OSError, ValueError):
        return
    for line in lines:
        match = pattern.search(line)
        if match and match.group(0) in students:
            remainder = line[match.end():].strip(" \t,，;；")
            name = remainder.split("\t", 1)[0].strip()
            if name:
                students[match.group(0)] = name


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
            return "合格" if not missing else "缺少 " + "、".join(missing), "; ".join(files)
    except (OSError, zipfile.BadZipFile, EOFError, RuntimeError) as exc:
        return f"无法读取 ZIP: {exc}", ""


def main():
    parser = argparse.ArgumentParser(description="收集现场考察 ZIP 并检查包内文件")
    parser.add_argument("--source", help="临时覆盖配置中的收件目录")
    parser.add_argument("--roster", help="临时覆盖配置中的学号名单")
    parser.add_argument("--output-dir", help="临时覆盖输出目录")
    args = parser.parse_args()
    base_dir = Path(__file__).resolve().parent
    config_path = base_dir / "config.ini"
    if not config_path.is_file():
        raise FileNotFoundError(f"找不到配置文件: {config_path}")

    config = configparser.ConfigParser()
    config.read(config_path, encoding="utf-8-sig")
    source_dir = Path(args.source).expanduser() if args.source else resolve_path(config.get("Directory", "source_dir"), base_dir)
    roster_path = Path(args.roster).expanduser() if args.roster else resolve_path(config.get("Directory", "student_id_list_file"), base_dir)
    output_name = config.get("Directory", "output_dir_name", fallback="output")
    prefix = config.get("FileRules", "student_id_prefix", fallback="")
    extensions = tuple(
        item.strip().lower()
        for item in config.get("FileRules", "target_extensions", fallback=".zip").split("/")
        if item.strip()
    )
    if ".zip" not in extensions:
        raise ValueError("现场考察收件模式要求 target_extensions 包含 .zip")
    required = tuple(
        item.strip().lower()
        for item in config.get("ZipRules", "required_extensions", fallback=".max/.fbx").split("/")
        if item.strip()
    )
    refresh_interval = config.getint("Tasks", "refresh_interval", fallback=0)
    if not source_dir.is_dir():
        raise NotADirectoryError(f"收件目录不存在或不是文件夹: {source_dir}")
    source_dir = source_dir.resolve()
    students = load_roster(roster_path, prefix)
    load_optional_names(roster_path, students, prefix)
    id_lengths = {len(student_id) - len(prefix) for student_id in students}
    if len(id_lengths) != 1:
        raise ValueError("名单中的学号长度不一致，无法安全识别提交文件名")
    id_pattern = re.compile(rf"(?<!\d){re.escape(prefix)}\d{{{id_lengths.pop()}}}(?!\d)")
    output_suffix = Path(output_name).name or "output"
    output_dir = Path(args.output_dir).expanduser() if args.output_dir else source_dir.parent / f"{source_dir.name}_{output_suffix}"
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    while True:
        records = []
        submissions = defaultdict(list)
        latest_record_by_sid = {}
        latest_record_by_folder_sid = {}
        subfolder_roster_sids = defaultdict(set)
        zip_files = sorted(path for path in source_dir.rglob("*") if path.is_file() and path.suffix.lower() == ".zip")
        for source in dict.fromkeys(zip_files):
            if output_dir == source or output_dir in source.parents:
                continue
            match = id_pattern.search(source.name)
            student_id = match.group(0) if match else ""
            status, members = inspect_zip(source, required)
            try:
                mtime_ns = source.stat().st_mtime_ns
            except OSError:
                mtime_ns = -1
            if student_id:
                submissions[student_id].append(source)
                if student_id in students and source.parent != source_dir:
                    subfolder_roster_sids[source.parent].add(student_id)
            record = {
                "学号": student_id,
                "姓名": students.get(student_id, "") if student_id else "",
                "压缩包": source.name,
                "路径": str(source),
                "ZIP检查": status,
                "名单状态": "名单内" if student_id in students else ("未识别学号" if not student_id else "名单外"),
                "重复提交": "待汇总",
                "是否最新": "是",
                "单机多人": "否",
                "异常判定": "正常",
                "包内文件": members,
            }
            records.append(record)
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
            if sid:
                is_latest = record is latest_record_by_sid[sid][1]
                is_folder_latest = record is latest_record_by_folder_sid[(folder, sid)][1]
                record["是否最新"] = "是" if is_latest else "否"
                if is_multi_student and is_folder_latest:
                    record["异常判定"] = "ERROR"
                elif not is_latest:
                    record["异常判定"] = "历史提交(已覆盖)"
                elif record["ZIP检查"] != "合格":
                    record["异常判定"] = "ERROR"
                elif record["名单状态"] != "名单内":
                    record["异常判定"] = "WARN"
                else:
                    record["异常判定"] = "正常"
            else:
                record["是否最新"] = "-"
                record["异常判定"] = "ERROR" if record["ZIP检查"] != "合格" else "WARN"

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
                    print(f"删除旧输出文件失败: {existing}. 原因: {exc}")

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
                print(f"文件拷贝失败: {source} -> {destination}. 原因: {exc}")

        report_path = output_dir / "提交检查报告.csv"
        with report_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["学号", "姓名", "压缩包", "路径", "ZIP检查", "名单状态", "重复提交", "是否最新", "单机多人", "异常判定", "包内文件"],
            )
            writer.writeheader()
            writer.writerows(records)

        error_records = [record for record in records if record["异常判定"] == "ERROR"]
        warn_records = [record for record in records if record["异常判定"] == "WARN"]
        print(f"\n扫描时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"名单人数: {len(students)}，已提交: {len(submitted)}，未提交: {len(missing)}，ZIP 数: {len(records)}，ERROR: {len(error_records)}，WARN: {len(warn_records)}")
        removed_tip = f"，清理旧文件 {removed_count} 个" if removed_count else ""
        print(f"文件处理完成！本次新提取/更新 {copy_count} 个文件，跳过 {skip_count} 个未更改文件{removed_tip}。输出目录: {output_dir}")
        print(f"检查报告: {report_path}")
        for level, group in (("ERROR", error_records), ("WARN", warn_records)):
            for record in group:
                folder = Path(record["路径"]).parent
                multi_tip = f" | 单机多人提交({folder.name}: {'、'.join(multi_student_folders[folder])})" if record["单机多人"] != "否" else ""
                print(f"[{level}] {record['学号'] or '无学号'} {record['压缩包']} | {record['ZIP检查']} | {record['名单状态']}{multi_tip}")
        if missing:
            print("未提交:")
            for sid in missing:
                print(f"  {sid} {students[sid]}")
        if refresh_interval <= 0 or not missing:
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
