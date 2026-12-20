"""Test the tray menu on a private D-Bus session."""

import asyncio
import os
import sys
import shutil
import subprocess
import unittest
import tempfile
from pathlib import Path

from dbus_next import Message, Variant
from dbus_next.aio import MessageBus
from dbus_next.constants import RequestNameReply


async def check_menu(command):
    bus = await MessageBus().connect()
    watcher = "org.kde.StatusNotifierWatcher"
    if await bus.request_name(watcher) != RequestNameReply.PRIMARY_OWNER:
        raise RuntimeError("Run this test in a separate D-Bus session")
    registered = asyncio.Queue()

    def register(message):
        if message.interface == watcher and message.member == "RegisterStatusNotifierItem":
            registered.put_nowait((message.sender, message.body[0]))
            return Message.new_method_return(message)

    bus.add_message_handler(register)
    with tempfile.TemporaryDirectory() as root:
        env = dict(os.environ, XDG_CONFIG_HOME=root, XDG_DATA_HOME=root, XDG_CACHE_HOME=root,
                   QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
        env.pop("FLATPAK_ID", None)
        config = Path(root) / "Prasa/Prasa.conf"
        config.parent.mkdir()
        config.write_text("[reader]\nbackground=true\nstartup=false\n")
        # A restart should register the icon again without changing the settings.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from i18n import translate
        quit_label = translate("Quit")
        for _ in range(2):
            process = await asyncio.create_subprocess_exec(*command, env=env)
            try:
                address, path = await asyncio.wait_for(registered.get(), 12)
                item = await bus.introspect(address, path)
                obj = bus.get_proxy_object(address, path, item)
                tray = obj.get_interface("org.kde.StatusNotifierItem")
                assert await tray.get_icon_name() == "rss-symbolic"
                menu_path = await tray.get_menu()
                menu = bus.get_proxy_object(address, menu_path, await bus.introspect(address, menu_path))
                actions = menu.get_interface("com.canonical.dbusmenu")
                await actions.call_about_to_show(0)
                _, layout = await actions.call_get_layout(0, -1, [])
                entries = {node.value[1]["label"].value: node.value[0]
                           for node in layout[2] if "label" in node.value[1]}
                assert quit_label in entries, entries
                await actions.call_event(entries[quit_label], "clicked", Variant("i", 0), 0)
                result = await asyncio.wait_for(process.wait(), 6)
                assert result == 0, result
                assert "background=true" in config.read_text()
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
    bus.disconnect()


class TrayTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("dbus-run-session"), "dbus-run-session is missing")
    def test_quit_from_tray(self):
        subprocess.run(["dbus-run-session", "--", sys.executable, __file__, "--watcher"],
                       timeout=35, check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--watcher"]:
        asyncio.run(check_menu([sys.executable, __file__, "--hidden"]))
    elif sys.argv[1:] == ["--hidden"]:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import prasa

        attach = prasa.Session.attach

        def hide(session, reader, window):
            attach(session, reader, window)
            window.close()
            assert not window.isVisible() and session.can_hide()

        prasa.Session.attach = hide
        sys.exit(prasa.main())
    else:
        unittest.main()
