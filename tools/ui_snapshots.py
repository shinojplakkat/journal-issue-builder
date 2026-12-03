"""Development aid: open every screen off-screen and save screenshots (PNG).

    QT_QPA_PLATFORM=offscreen python tools/ui_snapshots.py out_folder
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "samples"))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QTabWidget  # noqa: E402


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    for name in ("information", "warning", "critical"):
        setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    QDialog.exec = lambda self: 0

    work = out.parent / "ui_work"
    QSettings("JournalIssueBuilder", "JournalIssueBuilder").setValue("journal_folder", str(work / "Journal"))
    import make_samples
    from issuebuilder.gui import app as gui
    from issuebuilder.importers.convert import import_files

    window = gui.MainWindow()
    from issuebuilder.gui import login
    from issuebuilder.auth import Accounts
    accounts = Accounts.load()
    dialog = login.LoginDialog(accounts)
    dialog.show(); app.processEvents(); dialog.grab().save(str(out / "98_login.png")); dialog.close()
    users = login.UsersDialog(accounts)
    users.show(); app.processEvents(); users.grab().save(str(out / "98_users.png")); users.close()
    window.resize(1366, 768)
    window.show()
    window.start()
    issue = window.state.issue
    try:
        samples = make_samples.main(work / "samples")
        import_files(issue, issue.load(), samples[:3])
    except Exception as error:  # screenshots still useful without articles
        print("samples skipped:", error)
    window.state.data_changed.emit()
    app.processEvents()

    count = 0
    for index, (title, screen) in enumerate(window.screens):
        window.tabs.setCurrentIndex(index)
        app.processEvents()
        tabs = screen.findChildren(QTabWidget)
        targets = [(None, None)] + [(t, i) for t in tabs for i in range(t.count())]
        for tab, i in targets:
            if tab is not None:
                tab.setCurrentIndex(i)
                app.processEvents()
                name = f"{index:02d}_{title}_{tab.tabText(i)}"
            else:
                name = f"{index:02d}_{title}"
            safe = "".join(c if c.isalnum() else "_" for c in name)
            window.grab().save(str(out / f"{safe}.png"))
            count += 1
    # The Design screen with a real preview
    design = window.screens[3][1]
    window.tabs.setCurrentIndex(3)
    design.load()
    from issuebuilder.preview import build_preview
    for key in ("classic", "contemporary", "research"):
        design.radios[key].setChecked(True)
        design.keep_details.setChecked(False)
        design.update_preview = lambda: None
        design.apply()
        images = build_preview(window.state.journal, window.state.issue, out.parent / f"preview_{key}")
        design.preview_ready(images)
        for page in ("front_cover", "article_first"):
            design.show_page(page)
            app.processEvents()
            window.grab().save(str(out / f"50_design_{key}_{page}.png"))
            (out / f"60_{key}_{page}.png").write_bytes(images.get(page, b""))
        (out / f"60_{key}_back_cover.png").write_bytes(images.get("back_cover", b""))
    # The article details dialog
    from issuebuilder.gui.screens.issue import ArticleDialog
    articles = issue.load_articles()
    if articles:
        dialog = ArticleDialog(window, articles[0])
        dialog.resize(900, 760)
        dialog.show()
        app.processEvents()
        dialog.grab().save(str(out / "99_article_dialog.png"))
        count += 1
    print(count, "screenshots")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "ui_snapshots"))
