SuperTweaker for macOS — if the app does not start
=================================================

English
-------
If macOS says SuperTweaker is damaged or cannot be opened, the download was
quarantined. The app is ad-hoc signed, not notarized with an Apple Developer ID.

1. Move SuperTweaker.app to Applications (or any folder you trust).
2. In Terminal, run:

     xattr -dr com.apple.quarantine /Applications/SuperTweaker.app

   If the app is not in Applications, use the real path instead.

3. Right-click SuperTweaker.app and choose Open, then confirm Open.
4. If it is still blocked: System Settings → Privacy & Security → Open Anyway.

Do not disable Gatekeeper or SIP. You only need to clear the quarantine flag
on this one app.

Русский
-------
Если macOS пишет, что SuperTweaker повреждён или его нельзя открыть, архив
получил карантин. Приложение подписано ad-hoc, без нотаризации Apple Developer ID.

1. Переместите SuperTweaker.app в «Программы» или другую свою папку.
2. В Терминале выполните:

     xattr -dr com.apple.quarantine /Applications/SuperTweaker.app

   Если приложение лежит в другом месте, подставьте настоящий путь.

3. Нажмите правой кнопкой по SuperTweaker.app → «Открыть» и подтвердите.
4. Если блокировка осталась: Системные настройки → Конфиденциальность и
   безопасность → «Всё равно открыть».

Не отключайте Gatekeeper и SIP. Достаточно снять карантин с этого приложения.
