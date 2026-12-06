import os
import webview

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(HERE, "index.html")

if __name__ == "__main__":
    webview.create_window(
        "Conflict: Desert Storm — 2026 3D Remake (Mission 1)",
        url=HTML,
        width=1366,
        height=800,
        maximized=True,
        background_color="#0a0c10",
    )
    webview.start(debug=False)
