"""``tv`` command line interface: a thin layer over :class:`TVController`."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace

from . import __version__, discovery, keys, shortcuts, wol
from .config import TokenStore, TVConfig, config_dir, load_config, save_config
from .controller import PAIR_TIMEOUT, TVController
from .errors import (
    TVConfigError,
    TVError,
    TVPairingError,
    TVUnreachableError,
)
from .models import TVInfo

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_UNREACHABLE = 3
EXIT_PAIRING = 4

ControllerFactory = Callable[..., TVController]


# --------------------------------------------------------------------- helpers
def _is_interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _print_info(info: TVInfo, as_json: bool) -> None:
    if as_json:
        print(json.dumps(info.as_dict(), indent=2))
        return
    labels = [
        ("Host", info.host),
        ("Name", info.name),
        ("Model", info.model),
        ("Model code", info.model_code),
        ("MAC", info.mac),
        ("OS", info.os),
        ("Resolution", info.resolution),
        ("Power", info.power_state),
        ("Token auth", info.token_auth),
        ("Network", info.network_type),
    ]
    for label, value in labels:
        if value is not None:
            print(f"{label:<11} {value}")


def _effective_config(args: argparse.Namespace) -> TVConfig:
    cfg = load_config()
    if args.host:
        cfg = replace(cfg, host=args.host)
    if args.port:
        cfg = replace(cfg, port=args.port)
    if args.timeout:
        cfg = replace(cfg, timeout=args.timeout)
    return cfg


def _controller(args: argparse.Namespace) -> TVController:
    cfg = _effective_config(args)
    if not cfg.host:
        raise TVConfigError(
            "No TV configured. Run `tv discover` to find it, or pass --host <IP>."
        )
    factory: ControllerFactory = args.controller_factory
    return factory(cfg)


def _clean_mac(mac: str | None) -> str | None:
    try:
        return wol.normalize_mac(mac) if mac else None
    except ValueError:
        return None


def _save_as_default(info: TVInfo) -> None:
    cfg = load_config()
    cfg = replace(cfg, host=info.host, mac=_clean_mac(info.mac) or cfg.mac)
    if info.token_auth is False:
        cfg = replace(cfg, port=8001)
    path = save_config(cfg)
    print(f"Saved {info.host} as the default TV in {path}")


# -------------------------------------------------------------------- commands
def cmd_discover(args: argparse.Namespace) -> int:
    print(f"Searching the network for Samsung TVs ({args.wait:g}s)...")
    tvs = discovery.discover(timeout=args.wait)
    if not tvs:
        print("No TV answered. Check that the TV is on and on the same network/subnet.")
        if args.no_input or not _is_interactive():
            print("Tip: pass the IP directly, e.g. `tv --host 192.168.1.50 info`.")
            return EXIT_UNREACHABLE
        host = input("Enter the TV's IP address manually (leave empty to quit): ").strip()
        if not host:
            return EXIT_UNREACHABLE
        info = discovery.probe(host, timeout=args.wait)
        if info is None:
            print(f"{host} did not answer as a Samsung TV (http://{host}:8001/api/v2/).")
            return EXIT_UNREACHABLE
        tvs = [info]

    for i, tv in enumerate(tvs, 1):
        model = tv.model or "unknown model"
        name = tv.name or "unknown name"
        print(f"[{i}] {tv.host:<15}  {model:<14}  {name}  MAC={tv.mac or '?'}")

    if args.save or (not args.no_input and _is_interactive()):
        choice = "1" if len(tvs) == 1 and args.save else None
        if choice is None:
            prompt = (
                "Save this TV as the default? [y/N]: "
                if len(tvs) == 1
                else f"Save one as the default TV? Enter its number [1-{len(tvs)}, empty = no]: "
            )
            choice = input(prompt).strip()
        if choice.lower() in ("y", "yes", "e", "evet") and len(tvs) == 1:
            choice = "1"
        if choice.lower() in ("n", "no", "h", "hayir", "hayır"):
            choice = ""
        if choice:
            try:
                _save_as_default(tvs[int(choice) - 1])
            except (ValueError, IndexError):
                print(f"Invalid choice: {choice}")
                return EXIT_USAGE
    return EXIT_OK


def cmd_pair(args: argparse.Namespace) -> int:
    cfg = _effective_config(args)
    if not cfg.host:
        raise TVConfigError("Which TV? Run `tv discover` first or pass --host <IP>.")
    info = discovery.probe(cfg.host, timeout=cfg.timeout)
    if info is None:
        raise TVUnreachableError(
            f"No Samsung TV answered at {cfg.host}. Turn the TV on and check the IP."
        )
    if info.token_auth is False and not args.port:
        cfg = replace(cfg, port=8001)  # pre-2017 models: no token, plain WebSocket
    if args.mac:
        cfg = replace(cfg, mac=wol.normalize_mac(args.mac))
    elif not cfg.mac and _clean_mac(info.mac):
        cfg = replace(cfg, mac=_clean_mac(info.mac))
    if args.name:
        cfg = replace(cfg, name=args.name)

    print(f"Connecting to {info.name or cfg.host} ({info.model or 'unknown model'}) "
          f"on port {cfg.port}...")
    print(f"Accept the permission prompt on the TV screen within {args.wait:g} seconds.")
    tv = args.controller_factory(cfg)
    try:
        token = tv.pair(timeout=args.wait)
    finally:
        tv.close()
    save_config(cfg)
    if token:
        print(f"Paired. Token saved to {tv.token_store.path if tv.token_store else '?'} "
              "(never commit this file).")
    else:
        print("Connected. This TV did not issue a token (normal on port 8001 / older models).")
    if cfg.mac:
        print(f"MAC address {cfg.mac} saved for Wake-on-LAN.")
    return EXIT_OK


def cmd_unpair(args: argparse.Namespace) -> int:
    cfg = _effective_config(args)
    if not cfg.host:
        raise TVConfigError("No TV configured.")
    removed = TokenStore().delete(cfg.host)
    print("Token removed." if removed else f"No token stored for {cfg.host}.")
    return EXIT_OK


def cmd_key(args: argparse.Namespace) -> int:
    codes = [keys.normalize_key(k) for k in args.keys]  # validate before connecting
    with _controller(args) as tv:
        for code in codes:
            if args.hold:
                tv.hold_key(code, args.hold)
            else:
                tv.send_key(code, times=args.times)
    return EXIT_OK


def cmd_power(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        if args.state == "on":
            changed = tv.power_on(wait=args.wait)
            print("Turning on..." if changed else "TV is already on.")
        elif args.state == "off":
            changed = tv.power_off()
            print("Turning off..." if changed else "TV is already off or unreachable.")
        else:
            tv.power_toggle()
    return EXIT_OK


def cmd_wake(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        tv.wake()
        print(f"Wake-on-LAN packet sent to {tv.mac}.")
    return EXIT_OK


def cmd_volume(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        if args.action == "up":
            tv.volume_up(args.steps)
        elif args.action == "down":
            tv.volume_down(args.steps)
        else:
            tv.mute()
    return EXIT_OK


def cmd_channel(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        if args.target == "up":
            tv.channel_up()
        elif args.target == "down":
            tv.channel_down()
        elif args.target.isdigit():
            tv.channel(args.target)
        else:
            print("Channel must be 'up', 'down' or a number.", file=sys.stderr)
            return EXIT_USAGE
    return EXIT_OK


def cmd_source(args: argparse.Namespace) -> int:
    code = keys.resolve_source(args.name)  # validate before connecting
    with _controller(args) as tv:
        tv.send_key(code)
    return EXIT_OK


def cmd_app(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        app_id = tv.launch_app(args.name, via_rest=args.rest)
        print(f"Launched {app_id}")
    return EXIT_OK


def cmd_apps(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        apps = tv.app_list()
    if args.json:
        print(json.dumps([{"app_id": a.app_id, "name": a.name} for a in apps], indent=2))
    else:
        for app in sorted(apps, key=lambda a: a.name.lower()):
            print(f"{app.app_id:<24} {app.name}")
        print("\nKnown aliases: " + ", ".join(sorted(keys.APPS)))
    return EXIT_OK


def cmd_browser(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        tv.open_browser(args.url)
    return EXIT_OK


def cmd_info(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        _print_info(tv.info(), args.json)
    return EXIT_OK


def cmd_status(args: argparse.Namespace) -> int:
    with _controller(args) as tv:
        on = tv.is_on()
    print("on" if on else "off")
    return EXIT_OK if on else EXIT_UNREACHABLE


def cmd_config(args: argparse.Namespace) -> int:
    cfg = load_config()
    if args.action == "show":
        print(f"# {config_dir()}")
        print(json.dumps(cfg.to_dict(), indent=2))
        return EXIT_OK
    if args.action == "path":
        print(config_dir())
        return EXIT_OK
    field, value = args.field, args.value
    if args.action == "unset":
        defaults = TVConfig()
        cfg = replace(cfg, **{field: getattr(defaults, field)})
    else:
        if value is None:
            print("`tv config set` needs a value.", file=sys.stderr)
            return EXIT_USAGE
        parsed: object = value
        if field == "port":
            parsed = int(value)
        elif field == "timeout":
            parsed = float(value)
        elif field == "mac":
            parsed = wol.normalize_mac(value)
        cfg = replace(cfg, **{field: parsed})
    path = save_config(cfg)
    print(f"Updated {path}")
    return EXIT_OK


def cmd_shortcut(args: argparse.Namespace) -> int:
    cfg = load_config()
    items = cfg.get_shortcuts()
    action = args.action

    if action == "list":
        if not items:
            print("No shortcuts. Add one with `tv shortcut add NAME --app netflix`.")
        for i, sc in enumerate(items, 1):
            kind = "app" if sc.kind == shortcuts.KIND_APP else "key"
            print(f"[{i}] {sc.label:<16} {kind:<4} {sc.value}")
        return EXIT_OK

    if action == "run":
        sc = shortcuts.find(items, args.name)
        if sc is None:
            raise TVConfigError(f"No shortcut named {args.name!r}. See `tv shortcut list`.")
        with _controller(args) as tv:
            shortcuts.run(tv, sc)
        return EXIT_OK

    if action == "add":
        if args.app:
            new = shortcuts.Shortcut.app(args.name, args.app)
        elif args.input:
            new = shortcuts.Shortcut.input(args.name, args.input)
        elif args.key:
            new = shortcuts.Shortcut.key(args.name, args.key)
        else:
            print("Give one of --app, --input or --key.", file=sys.stderr)
            return EXIT_USAGE
        items = shortcuts.add(items, new)
    elif action == "remove":
        items = shortcuts.remove(items, args.name)
    elif action == "move":
        items = shortcuts.move(items, args.name, -1 if args.direction == "up" else 1)
    elif action == "reset":
        items = list(shortcuts.DEFAULT_SHORTCUTS)
    save_config(cfg.with_shortcuts(items))
    print("Shortcuts: " + ", ".join(sc.label for sc in items))
    return EXIT_OK


# ---------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tv", description="Control a Samsung TV over the local network."
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--host", help="TV IP address (overrides the configured one)")
    p.add_argument("--port", type=int, choices=(8001, 8002), help="WebSocket port")
    p.add_argument("--timeout", type=float, help="network timeout in seconds")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    s = sub.add_parser("discover", help="find TVs on the network")
    s.add_argument("--wait", type=float, default=3.0, help="search time in seconds")
    s.add_argument("--save", action="store_true", help="save the TV found as default")
    s.add_argument("--no-input", action="store_true", help="never prompt")
    s.set_defaults(func=cmd_discover)

    s = sub.add_parser("pair", help="pair with the TV and store the token")
    s.add_argument("--mac", help="MAC address for Wake-on-LAN (auto-detected if omitted)")
    s.add_argument("--name", help="client name shown on the TV")
    s.add_argument("--wait", type=float, default=PAIR_TIMEOUT,
                   help="seconds to wait for the prompt to be accepted")
    s.set_defaults(func=cmd_pair)

    s = sub.add_parser("unpair", help="delete the stored token")
    s.set_defaults(func=cmd_unpair)

    s = sub.add_parser("key", help="send remote keys, e.g. `tv key VOLUP` or `tv key up up enter`")
    s.add_argument("keys", nargs="+", metavar="KEY")
    s.add_argument("-n", "--times", type=int, default=1, help="repeat each key N times")
    s.add_argument("--hold", type=float, metavar="SECONDS", help="hold the key down")
    s.set_defaults(func=cmd_key)

    s = sub.add_parser("power", help="power on/off/toggle")
    s.add_argument("state", nargs="?", choices=("on", "off", "toggle"), default="toggle")
    s.add_argument("--wait", type=float, default=0.0,
                   help="with `on`: wait up to N seconds for the TV to come up")
    s.set_defaults(func=cmd_power)

    s = sub.add_parser("wake", help="send a Wake-on-LAN packet")
    s.set_defaults(func=cmd_wake)

    s = sub.add_parser("vol", aliases=["volume"], help="volume up/down/mute")
    s.add_argument("action", choices=("up", "down", "mute"))
    s.add_argument("steps", type=int, nargs="?", default=1)
    s.set_defaults(func=cmd_volume)

    s = sub.add_parser("ch", aliases=["channel"], help="channel up/down/<number>")
    s.add_argument("target")
    s.set_defaults(func=cmd_channel)

    s = sub.add_parser("source", help="switch input: " + ", ".join(keys.SOURCES))
    s.add_argument("name")
    s.set_defaults(func=cmd_source)

    s = sub.add_parser("app", help="launch an app: " + ", ".join(sorted(keys.APPS)) + " or an app ID")
    s.add_argument("name")
    s.add_argument("--rest", action="store_true", help="launch over the REST API")
    s.set_defaults(func=cmd_app)

    s = sub.add_parser("apps", help="list installed apps (not supported on every model)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_apps)

    s = sub.add_parser("browser", help="open a URL in the TV's browser")
    s.add_argument("url")
    s.set_defaults(func=cmd_browser)

    s = sub.add_parser("info", help="show TV model, MAC, power state...")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_info)

    s = sub.add_parser("status", help="print on/off (exit code 0 = on, 3 = off)")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("shortcut", aliases=["sc"], help="manage shortcut buttons (apps, inputs, keys)")
    sc_sub = s.add_subparsers(dest="action", required=True, metavar="ACTION")
    sc_sub.add_parser("list", help="show shortcuts")
    a = sc_sub.add_parser("add", help="add: `tv shortcut add Xbox --input hdmi2`")
    a.add_argument("name")
    group = a.add_mutually_exclusive_group(required=True)
    group.add_argument("--app", help="app alias or Tizen app ID")
    group.add_argument("--input", help="hdmi1..hdmi4, hdmi, tv")
    group.add_argument("--key", help="any remote key, e.g. KEY_GUIDE")
    a = sc_sub.add_parser("remove", help="delete a shortcut")
    a.add_argument("name")
    a = sc_sub.add_parser("move", help="move a shortcut up/down in the list")
    a.add_argument("name")
    a.add_argument("direction", choices=("up", "down"))
    a = sc_sub.add_parser("run", help="press a shortcut: `tv shortcut run Xbox`")
    a.add_argument("name")
    sc_sub.add_parser("reset", help="restore the default shortcuts")
    s.set_defaults(func=cmd_shortcut)

    s = sub.add_parser("config", help="show or change settings")
    s.add_argument("action", choices=("show", "path", "set", "unset"))
    s.add_argument("field", nargs="?",
                   choices=("host", "port", "mac", "name", "timeout", "wol_broadcast"))
    s.add_argument("value", nargs="?")
    s.set_defaults(func=cmd_config)
    return p


def _default_factory(cfg: TVConfig) -> TVController:
    return TVController.from_config(cfg)


def main(
    argv: Sequence[str] | None = None,
    controller_factory: ControllerFactory = _default_factory,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "config" and args.action in ("set", "unset") and not args.field:
        parser.error(f"`tv config {args.action}` needs a field name")
    args.controller_factory = controller_factory

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    # samsungtvws logs pairing tokens at INFO/DEBUG; keep them out of the output.
    logging.getLogger("samsungtvws").setLevel(logging.WARNING)

    try:
        return int(args.func(args))
    except TVPairingError as exc:
        print(f"Pairing error: {exc}", file=sys.stderr)
        return EXIT_PAIRING
    except TVUnreachableError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_UNREACHABLE
    except TVError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
