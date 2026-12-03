[app]
title = JPG to PDF Maker
package.name = jpgtopdfmaker
package.domain = it.maxapps
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,txt
version = 1.0.0
requirements = python3,kivy,pillow,pyjnius
orientation = portrait
fullscreen = 0

# Android usa il selettore documenti di sistema: non servono permessi generali
# di accesso allo spazio di archiviazione.
android.permissions = INTERNET
android.api = 35
android.minapi = 23
android.ndk = 25b
android.accept_sdk_license = True
android.archs = arm64-v8a, armeabi-v7a
android.private_storage = True

[buildozer]
log_level = 2
warn_on_root = 1
