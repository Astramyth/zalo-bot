"""Workbook settings shared by the Windows and web interfaces."""
import json

from zalo_bot.paths import SCRIPT_PATH
from zalo_bot.sheet_webhook import source_tabs


# Only presentation uses abbreviated IDs. Authorization and routing always use full IDs.
PROJECTS = {
    "1IvObV…iN5c": ("Hải Vân Bay", {"648542232": "Độc quyền GH HVB", "2114237994": "GHC"}),
    "1QYleZ…zWFg": ("VHGP", {"1813487535": "GHC_07.11.26_CĐT", "1470131364": "Shop_10.11.26_CĐT",
                             "806700383": "Shop_10.11.26_ĐQ"}),
}


def project(file_id):
    short = file_id if len(file_id) <= 12 else file_id[:6] + "…" + file_id[-4:]
    return PROJECTS.get(short, (f"Nguồn {short}", {}))


def write_settings(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def saved_urls(directory, app_dir):
    for path in (directory / "webhook-tabs.txt", app_dir / "webhook-tabs.txt",
                 directory / "webhook-source.txt", app_dir / "webhook-source.txt"):
        if path.is_file():
            return path.read_text(encoding="utf-8-sig").strip()
    return ""


def workbook_urls(files):
    return "\n".join(f"https://docs.google.com/spreadsheets/d/{file_id}/edit?gid={gid}"
                     for file_id, gids in files.items() for gid in gids)


def configured_script(urls):
    tabs = source_tabs(urls)
    sheet, gid = tabs[0]
    script = SCRIPT_PATH.read_text(encoding="utf-8")
    script = script.replace("YOUR_SPREADSHEET_ID", sheet).replace("YOUR_GID", gid)
    return script.replace("const OTHER_TABS = [];", f"const OTHER_TABS = {json.dumps(tabs[1:])};")
