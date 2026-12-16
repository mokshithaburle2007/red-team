"""Start the Gauntlet web app:  python run.py [--port 8000] [--open]"""
import argparse
import threading
import webbrowser

from gauntlet.app import create_app


def main():
    ap = argparse.ArgumentParser(description="Gauntlet red-team dashboard")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--open", action="store_true", help="open the browser")
    a = ap.parse_args()
    app = create_app()
    url = f"http://{a.host}:{a.port}"
    print(f"Gauntlet running at {url}  (Ctrl+C to stop)")
    if a.open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host=a.host, port=a.port, threaded=True)


if __name__ == "__main__":
    main()
