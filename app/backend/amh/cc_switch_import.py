"""从 CC Switch 一致快照读取技能目录和来源。"""

import shutil
import sqlite3
import stat
import tempfile
from contextlib import closing
from pathlib import Path

from fastapi import HTTPException

from .discovery import is_link


def file_stamp(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_size > 256 * 1024 * 1024:
        raise HTTPException(422, "CC Switch 数据库或日志文件不符合读取条件。")
    return info.st_size, info.st_mtime_ns, info.st_ino


def read_catalog(runtime):
    source = Path.home() / ".cc-switch" / "cc-switch.db"
    sources = (source, source.with_suffix(".db-wal"))
    try:
        if any(is_link(folder.lstat()) for folder in source.parents) or file_stamp(source) is None:
            raise HTTPException(404, "没有找到普通目录中的 CC Switch 数据库。")
        runtime.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=runtime, prefix="cc-switch-") as temporary:
            for _ in range(3):
                before = [file_stamp(path) for path in sources]
                for path, stamp in zip(sources, before):
                    dest = Path(temporary) / path.name
                    if stamp:
                        shutil.copyfile(path, dest)
                    else:
                        dest.unlink(missing_ok=True)
                if before == [file_stamp(path) for path in sources]:
                    break
            else:
                raise HTTPException(409, "CC Switch 正在写入，请稍后重新预览。")
            return read_snapshot(Path(temporary) / source.name)
    except FileNotFoundError as exc:
        raise HTTPException(404, "没有找到 CC Switch 数据库。") from exc
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(422, "无法读取 CC Switch 数据库快照，请检查数据库版本和访问权限。") from exc


def read_snapshot(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        columns = {row[1] for row in connection.execute("PRAGMA table_info(skills)")}
        required = {"id", "name", "directory", "repo_owner", "repo_name", "repo_branch", "readme_url"}
        if not required <= columns:
            raise HTTPException(422, "CC Switch 技能表格式不受支持。")
        selected = sorted(required | {name for name in columns if name.startswith("enabled_") and name.isidentifier()} |
                          (columns & {"repo_host"}))
        projection = ", ".join('"' + name + '"' for name in selected)
        return [dict(row) for row in connection.execute(f"SELECT {projection} FROM skills ORDER BY id LIMIT 10000")]
