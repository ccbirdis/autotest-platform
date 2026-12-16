"""用例文件存储：一个用例一个 .py 文件，环境信息写成文件头注释。"""
import os
import re

CASES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cases")
os.makedirs(CASES_DIR, exist_ok=True)

ENV_LINE = "# 适用环境："


def slug(name):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (name or "case")).strip(" ._")
    return (s or "case")[:60]


def filename_for(case_id, name):
    return f"{int(case_id):05d}_{slug(name)}.py"


def path_for(filename):
    return os.path.join(CASES_DIR, filename)


def env_comment(env_names, env_ids):
    if not env_ids:
        return f"{ENV_LINE}全部环境"
    names = env_names or []
    return f"{ENV_LINE}{'、'.join(names) if names else '（环境已删除）'}"


def with_env_header(code, env_names, env_ids):
    body = "\n".join(line for line in (code or "").splitlines() if not line.startswith(ENV_LINE))
    return f"{env_comment(env_names, env_ids)}\n\n{body.lstrip()}"


def write_case(case, env_names):
    filename = case.get("file") or filename_for(case["id"], case["name"])
    content = with_env_header(case.get("code", ""), env_names, case.get("envIds"))
    with open(path_for(filename), "w", encoding="utf-8", newline="\n") as f:
        f.write(content if content.endswith("\n") else content + "\n")
    return filename


def read_case(filename):
    try:
        with open(path_for(filename), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def delete_case_file(filename):
    if not filename:
        return
    try:
        os.remove(path_for(filename))
    except OSError:
        pass


def copy_case_file(src, new_id, new_name):
    content = read_case(src)
    if content is None:
        return None
    filename = filename_for(new_id, new_name)
    with open(path_for(filename), "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    return filename
