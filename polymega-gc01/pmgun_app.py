"""One entry point for the packaged app (and a shortcut when run from source).

    pmgun_app.py                 the launcher window
    pmgun_app.py demo [options]  the demo            (same options as demo.py)
    pmgun_app.py driver [options] the driver         (same options as gundriver.py)
"""
import sys


def main():
    for stream in (sys.stdout, sys.stderr):          # show progress at once when output is piped
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(line_buffering=True)
    args = sys.argv[1:]
    if args and args[0] in ("demo", "driver"):
        sys.argv = [args[0]] + args[1:]
        if args[0] == "demo":
            import demo
            return demo.main()
        import gundriver
        return gundriver.main()
    from pmgun import launcher
    return launcher.main()


if __name__ == "__main__":
    sys.exit(main())
