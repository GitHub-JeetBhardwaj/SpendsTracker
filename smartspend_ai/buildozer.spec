[app]

# (str) Title of your application
title = SmartSpend AI

# (str) Package name
package.name = smartspendai

# (str) Package domain (needed for android/ios packaging)
package.domain = org.smartspend

# (str) Source code where the main.py live
source.dir = .

# (list) Source files to include (let empty to include all the files)
source.include_exts = py,png,jpg,kv,atlas,ttf,json

# (list) Source files to exclude
source.exclude_dirs = tests, bin, .buildozer, .venv, .kivy_home, __pycache__, exports, data

# (str) Application versioning (method 1)
version = 1.0.0

# (list) Application requirements
# Note: sqlite3 is included in Python standard library / p4a recipe.
# Pandas & Matplotlib require numpy + pillow + python-dateutil + pytz.
requirements = python3,kivy,kivymd==1.2.0,plyer==2.1.0,pyjnius,android,sqlite3,setuptools,numpy,pandas==v2.3.3,matplotlib,pillow,python-dateutil,pytz,tzdata,cycler,kiwisolver,pyparsing,fonttools,packaging

# (str) Supported orientation (one of landscape, sensorLandscape, portrait, all)
orientation = portrait

# (bool) Indicate if the application should be fullscreen or not
fullscreen = 0

# (list) Permissions
# Note: Intentionally omits READ_SMS / RECEIVE_SMS in v1 for privacy-first compliance.
android.permissions = POST_NOTIFICATIONS,WAKE_LOCK,RECEIVE_BOOT_COMPLETED,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE

# (int) Target Android API, should be as high as possible.
android.api = 34

# (int) Minimum API your APK / AAB will support.
android.minapi = 24

# (str) Android NDK version to use
android.ndk = 28c

# (str) Android architectures to build for
android.archs = arm64-v8a

# (bool) Enable AndroidX support (recommended for modern Kivy/KivyMD & notifications)
android.enable_androidx = True

# (list) Background service for periodic budget checks & evening summaries
services = monitor:service/main.py:sticky

# (str) Presplash / Icon (uncomment when custom PNG assets are placed in assets/)
# icon.filename = %(source.dir)s/assets/icon.png
# presplash.filename = %(source.dir)s/assets/presplash.png

# (bool) Copy library instead of making a libpymodules.so
android.copy_libs = 1

# (bool) Accept SDK license automatically during CI builds
android.accept_sdk_license = True

[buildozer]

# (int) Log level (0 = error only, 1 = info, 2 = debug (with command output))
log_level = 2

# (int) Display warning if buildozer is run as root (0 = False, 1 = True)
warn_on_root = 1
